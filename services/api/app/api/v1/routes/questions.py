import csv, io
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import get_current_user, require_roles
from app.database.session import get_db
from app.models import Question, QuestionOption, QuestionReviewAction, QuestionStatus, QuestionTag, QuestionTagMapping, QuestionType, QuestionVersion, ReviewAction, Role, Subject, Topic, User
from app.schemas.questions import BulkQuestionAction, QuestionCreate, QuestionUpdate, ReviewRequest, StudentQuestionResponse
from app.services.audit import add_audit
from app.services.questions import QuestionPermissionError, QuestionReferenceError, QuestionService, QuestionStateError, role_codes, utcnow

router=APIRouter(tags=["question bank"]);ADMIN_ROLES=("super_admin","exam_admin","question_setter","question_reviewer")
def env(r,m,d=None):return{"success":True,"message":m,"data":d,"error":None,"request_id":r.state.request_id}
def meta(r):return(r.client.host if r.client else "unknown",r.headers.get("user-agent","unknown"),r.state.request_id)
def fail(exc):
    if isinstance(exc,QuestionPermissionError):return HTTPException(403,str(exc))
    if isinstance(exc,QuestionStateError):return HTTPException(409,str(exc))
    return HTTPException(400,str(exc))

async def options_for(db,qid):return (await db.scalars(select(QuestionOption).where(QuestionOption.question_id==qid).order_by(QuestionOption.internal_sequence))).all()
async def tags_for(db,qid):return (await db.scalars(select(QuestionTag).join(QuestionTagMapping).where(QuestionTagMapping.question_id==qid).order_by(QuestionTag.name))).all()
async def user_name(db,uid):
    if not uid:return None
    u=await db.get(User,uid);return {"public_id":u.public_id,"name":f"{u.first_name} {u.last_name}"} if u else None
async def can_view(q,user):
    roles=role_codes(user)
    return "super_admin" in roles or ("question_setter" in roles and q.created_by==user.id) or ("question_reviewer" in roles and q.status in {QuestionStatus.SUBMITTED_FOR_REVIEW,QuestionStatus.APPROVED,QuestionStatus.REJECTED,QuestionStatus.CHANGES_REQUESTED}) or ("exam_admin" in roles and q.status==QuestionStatus.APPROVED)
async def serialize(db,q,include_answers=True,include_history=False):
    opts=await options_for(db,q.id);tags=await tags_for(db,q.id);subject=await db.get(Subject,q.subject_id);topic=await db.get(Topic,q.topic_id) if q.topic_id else None;subtopic=await db.get(Topic,q.subtopic_id) if q.subtopic_id else None
    data={"public_id":q.public_id,"question_type":q.question_type.value,"question_text":q.question_text,"formatted_content":q.formatted_content,"image_url":q.image_url,"subject":{"public_id":subject.public_id,"name":subject.name,"code":subject.code},"topic":{"public_id":topic.public_id,"name":topic.name} if topic else None,"subtopic":{"public_id":subtopic.public_id,"name":subtopic.name} if subtopic else None,"difficulty_level":q.difficulty_level.value,"marks":str(q.default_marks),"negative_marks":str(q.default_negative_marks),"allow_partial_marks":q.allow_partial_marks,"explanation":q.explanation,"tags":[t.name for t in tags],"source_reference":q.source_reference,"internal_notes":q.internal_notes,"language":q.language,"status":q.status.value,"version_number":q.version_number,"created_by":await user_name(db,q.created_by),"reviewed_by":await user_name(db,q.reviewed_by),"approved_by":await user_name(db,q.approved_by),"created_at":q.created_at,"updated_at":q.updated_at,"archived_at":q.archived_at,"options":[{"public_id":o.public_id,"option_text":o.option_text,"option_image_url":o.option_image_url,"internal_sequence":o.internal_sequence,**({"is_correct":o.is_correct} if include_answers else {})} for o in opts]}
    if include_history:
        versions=(await db.scalars(select(QuestionVersion).where(QuestionVersion.question_id==q.id).order_by(QuestionVersion.version_number.desc()))).all();reviews=(await db.scalars(select(QuestionReviewAction).where(QuestionReviewAction.question_id==q.id).order_by(QuestionReviewAction.created_at.desc()))).all();data["versions"]=[{"public_id":v.public_id,"version_number":v.version_number,"question_snapshot":v.question_snapshot,"options_snapshot":v.options_snapshot,"correct_answer_snapshot":v.correct_answer_snapshot,"marks_snapshot":v.marks_snapshot,"change_reason":v.change_reason,"changed_by":await user_name(db,v.changed_by),"created_at":v.created_at} for v in versions];data["review_actions"]=[{"public_id":a.public_id,"action":a.action.value,"comments":a.comments,"reviewer":await user_name(db,a.reviewer_id),"created_at":a.created_at} for a in reviews]
    return data

@router.get("/question-bank/meta")
async def metadata(request:Request,user:User=Depends(require_roles(*ADMIN_ROLES)),db:AsyncSession=Depends(get_db)):
    subjects=(await db.scalars(select(Subject).order_by(Subject.name))).all();topics=(await db.scalars(select(Topic).order_by(Topic.name))).all();tags=(await db.scalars(select(QuestionTag).order_by(QuestionTag.name))).all()
    return env(request,"Question metadata retrieved",{"subjects":[{"public_id":s.public_id,"name":s.name,"code":s.code} for s in subjects],"topics":[{"public_id":t.public_id,"subject_id":next((s.public_id for s in subjects if s.id==t.subject_id),None),"parent_topic_id":next((x.public_id for x in topics if x.id==t.parent_topic_id),None),"name":t.name,"code":t.name.lower().replace(" ","_")} for t in topics],"tags":[t.name for t in tags]})

@router.get("/questions")
async def list_questions(request:Request,keyword:str|None=None,subject:str|None=None,topic:str|None=None,difficulty:str|None=None,question_type:str|None=None,status_filter:str|None=Query(None,alias="status"),author:str|None=None,tag:str|None=None,date_from:datetime|None=None,date_to:datetime|None=None,sort:str="updated_desc",page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100),user:User=Depends(require_roles(*ADMIN_ROLES)),db:AsyncSession=Depends(get_db)):
    q=select(Question);roles=role_codes(user);access=[]
    if "super_admin" not in roles:
        if "question_setter" in roles:access.append(Question.created_by==user.id)
        if "question_reviewer" in roles:access.append(Question.status.in_([QuestionStatus.SUBMITTED_FOR_REVIEW,QuestionStatus.APPROVED,QuestionStatus.REJECTED,QuestionStatus.CHANGES_REQUESTED]))
        if "exam_admin" in roles:access.append(Question.status==QuestionStatus.APPROVED)
        q=q.where(or_(*access))
    if keyword:q=q.where(or_(Question.question_text.ilike(f"%{keyword}%"),Question.explanation.ilike(f"%{keyword}%")))
    if subject:q=q.join(Subject,Subject.id==Question.subject_id).where(Subject.public_id==subject)
    if topic:q=q.join(Topic,Topic.id==Question.topic_id).where(Topic.public_id==topic)
    if difficulty:q=q.where(Question.difficulty_level==difficulty)
    if question_type:q=q.where(Question.question_type==question_type)
    if status_filter:q=q.where(Question.status==status_filter)
    if author:q=q.join(User,User.id==Question.created_by).where(User.public_id==author)
    if tag:q=q.join(QuestionTagMapping,QuestionTagMapping.question_id==Question.id).join(QuestionTag).where(QuestionTag.code==tag)
    if date_from:q=q.where(Question.updated_at>=date_from)
    if date_to:q=q.where(Question.updated_at<=date_to)
    total=await db.scalar(select(func.count()).select_from(q.subquery())) or 0;order={"updated_asc":asc(Question.updated_at),"created_desc":desc(Question.created_at),"created_asc":asc(Question.created_at)}.get(sort,desc(Question.updated_at));rows=(await db.scalars(q.order_by(order).offset((page-1)*page_size).limit(page_size))).unique().all();items=[]
    for item in rows:
        data=await serialize(db,item,include_answers=False);data.pop("options");data["question_preview"]=item.question_text[:180];items.append(data)
    return env(request,"Questions retrieved",{"items":items,"pagination":{"page":page,"page_size":page_size,"total":total,"pages":(total+page_size-1)//page_size}})

@router.post("/questions",status_code=201)
async def create_question(payload:QuestionCreate,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    try:q=await QuestionService(db).create(payload,user,meta(request))
    except (QuestionPermissionError,QuestionReferenceError,QuestionStateError) as exc:raise fail(exc)
    return env(request,"Question draft created",await serialize(db,q))

@router.get("/questions/{public_id}")
async def question_detail(public_id:str,request:Request,user:User=Depends(require_roles(*ADMIN_ROLES)),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id))
    if not q:raise HTTPException(404,"Question not found")
    if not await can_view(q,user):raise HTTPException(403,"Question access is not permitted")
    return env(request,"Question retrieved",await serialize(db,q,include_history=True))

@router.put("/questions/{public_id}")
async def update_question(public_id:str,payload:QuestionUpdate,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id))
    if not q:raise HTTPException(404,"Question not found")
    try:await QuestionService(db).update(q,payload,user,meta(request))
    except (QuestionPermissionError,QuestionReferenceError,QuestionStateError) as exc:raise fail(exc)
    return env(request,"Question updated as a draft",await serialize(db,q,include_history=True))

@router.post("/questions/{public_id}/submit")
async def submit_question(public_id:str,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id));roles=role_codes(user)
    if not q:raise HTTPException(404,"Question not found")
    if "super_admin" not in roles and not ("question_setter" in roles and q.created_by==user.id):raise HTTPException(403,"Only the creator may submit this question")
    if q.status not in {QuestionStatus.DRAFT,QuestionStatus.CHANGES_REQUESTED}:raise HTTPException(409,"Only draft or changes-requested questions may be submitted")
    q.status=QuestionStatus.SUBMITTED_FOR_REVIEW;add_audit(db,"question_submitted_for_review","question",q.public_id,user,new_values={"status":q.status.value,"version":q.version_number},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Question submitted for review",{"status":q.status.value})

@router.get("/question-reviews/queue")
async def review_queue(request:Request,user:User=Depends(require_roles("question_reviewer","super_admin")),db:AsyncSession=Depends(get_db)):
    rows=(await db.scalars(select(Question).where(Question.status==QuestionStatus.SUBMITTED_FOR_REVIEW).order_by(Question.updated_at.asc()))).all();return env(request,"Review queue retrieved",[await serialize(db,q,include_history=True) for q in rows])

@router.post("/questions/{public_id}/review")
async def review_question(public_id:str,payload:ReviewRequest,request:Request,user:User=Depends(require_roles("question_reviewer","super_admin")),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id));roles=role_codes(user)
    if not q:raise HTTPException(404,"Question not found")
    if q.status!=QuestionStatus.SUBMITTED_FOR_REVIEW:raise HTTPException(409,"Question is not awaiting review")
    if q.created_by==user.id:
        if "super_admin" not in roles:raise HTTPException(403,"Creators cannot approve or review their own questions")
        if not payload.override_reason:raise HTTPException(400,"A Super Admin override reason is required")
    mapping={"approve":(QuestionStatus.APPROVED,ReviewAction.APPROVED,"question_review_approved"),"request_changes":(QuestionStatus.CHANGES_REQUESTED,ReviewAction.CHANGES_REQUESTED,"question_changes_requested"),"reject":(QuestionStatus.REJECTED,ReviewAction.REJECTED,"question_rejected")};new_status,action,audit_action=mapping[payload.action];q.status=new_status;q.reviewed_by=user.id
    if new_status==QuestionStatus.APPROVED:q.approved_by=user.id
    db.add(QuestionReviewAction(question_id=q.id,action=action,comments=payload.comments,reviewer_id=user.id));add_audit(db,audit_action,"question",q.public_id,user,new_values={"status":q.status.value,"comments":payload.comments,"override_reason":payload.override_reason,"version":q.version_number},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Review action recorded",{"status":q.status.value})

async def payload_from_question(db,q,notes_suffix=""):
    opts=await options_for(db,q.id);tags=await tags_for(db,q.id);subject=await db.get(Subject,q.subject_id);topic=await db.get(Topic,q.topic_id) if q.topic_id else None;subtopic=await db.get(Topic,q.subtopic_id) if q.subtopic_id else None
    true_answer=next((o.option_text=="True" for o in opts if o.is_correct),None) if q.question_type==QuestionType.TRUE_FALSE else None
    return QuestionCreate(question_type=q.question_type,question_text=q.question_text,formatted_content=q.formatted_content,image_url=q.image_url,subject_public_id=subject.public_id,topic_public_id=topic.public_id if topic else None,subtopic_public_id=subtopic.public_id if subtopic else None,difficulty_level=q.difficulty_level,marks=q.default_marks,negative_marks=q.default_negative_marks,allow_partial_marks=q.allow_partial_marks,options=[{"option_text":o.option_text,"option_image_url":o.option_image_url,"internal_sequence":o.internal_sequence,"is_correct":o.is_correct} for o in opts] if q.question_type!=QuestionType.TRUE_FALSE else [],true_false_answer=true_answer,explanation=q.explanation,tags=[t.name for t in tags],source_reference=q.source_reference,internal_notes=f"{q.internal_notes or ''}{notes_suffix}",language=q.language)

@router.post("/questions/{public_id}/duplicate",status_code=201)
async def duplicate(public_id:str,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id))
    if not q:raise HTTPException(404,"Question not found")
    if not await can_view(q,user):raise HTTPException(403,"Question access is not permitted")
    try:copy=await QuestionService(db).create(await payload_from_question(db,q,"\nCopy"),user,meta(request))
    except (QuestionPermissionError,QuestionReferenceError) as exc:raise fail(exc)
    add_audit(db,"question_duplicated","question",copy.public_id,user,new_values={"source_question":q.public_id},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Question duplicated",await serialize(db,copy))

@router.post("/questions/{public_id}/archive")
async def archive(public_id:str,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id));roles=role_codes(user)
    if not q:raise HTTPException(404,"Question not found")
    if "super_admin" not in roles and not ("question_setter" in roles and q.created_by==user.id and q.status!=QuestionStatus.APPROVED):raise HTTPException(403,"Question archival is not permitted")
    q.status=QuestionStatus.ARCHIVED;q.archived_at=utcnow();add_audit(db,"question_archived","question",q.public_id,user,new_values={"status":"archived"},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Question archived",{"status":"archived"})

@router.post("/questions/bulk-action")
async def bulk_action(payload:BulkQuestionAction,request:Request,user:User=Depends(require_roles("question_setter","super_admin")),db:AsyncSession=Depends(get_db)):
    rows=(await db.scalars(select(Question).where(Question.public_id.in_(payload.question_public_ids)))).all();changed=0
    for q in rows:
        roles=role_codes(user)
        if "super_admin" not in roles and not ("question_setter" in roles and q.created_by==user.id):continue
        if payload.action=="archive" and ("super_admin" in roles or q.status!=QuestionStatus.APPROVED):q.status=QuestionStatus.ARCHIVED;q.archived_at=utcnow();changed+=1
        elif q.status in {QuestionStatus.DRAFT,QuestionStatus.CHANGES_REQUESTED}:q.status=QuestionStatus.SUBMITTED_FOR_REVIEW;changed+=1
    add_audit(db,"question_bulk_action","question",None,user,new_values={"action":payload.action,"requested":len(payload.question_public_ids),"changed":changed,"reason":payload.reason},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Bulk action completed",{"changed":changed})

@router.get("/questions-export/metadata")
async def export_metadata(ids:str,request:Request,user:User=Depends(require_roles(*ADMIN_ROLES)),db:AsyncSession=Depends(get_db)):
    rows=(await db.scalars(select(Question).where(Question.public_id.in_([x for x in ids.split(",") if x][:500])))).all();out=io.StringIO();w=csv.writer(out);w.writerow(["public_id","question_preview","type","difficulty","marks","status","version","updated_at"])
    for q in rows:
        if await can_view(q,user):w.writerow([q.public_id,q.question_text[:200],q.question_type.value,q.difficulty_level.value,q.default_marks,q.status.value,q.version_number,q.updated_at])
    return Response(out.getvalue(),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=question-metadata.csv"})

@router.get("/student/questions/{public_id}/preview")
async def student_question(public_id:str,request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    q=await db.scalar(select(Question).where(Question.public_id==public_id,Question.status==QuestionStatus.APPROVED))
    if not q:raise HTTPException(404,"Approved question not found")
    opts=await options_for(db,q.id);data=StudentQuestionResponse(public_id=q.public_id,question_type=q.question_type.value,question_text=q.question_text,formatted_content=q.formatted_content,image_url=q.image_url,language=q.language,options=[{"public_id":o.public_id,"option_text":o.option_text,"option_image_url":o.option_image_url,"internal_sequence":o.internal_sequence} for o in opts]).model_dump();return env(request,"Student question retrieved",data)
