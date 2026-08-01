import csv
import hashlib
from datetime import timezone
from io import BytesIO, StringIO
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response
from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models import AttemptEvaluation, AttemptIdempotencyKey, AttemptStatus, EvaluationStatus, Exam, ExamAttempt, ExamVersion, ResultExportJob, ResultPublication, ResultRank, StudentProfile, User
from app.schemas.results import EvaluationRequest, PublicationRequest, ReEvaluationRequest, WithholdRequest
from app.services.audit import add_audit
from app.services.evaluation import evaluation_detail, evaluate_attempt, exam_dashboard, generate_ranks, utcnow

router=APIRouter(tags=["evaluation and results"])
def env(request,message,data=None):return{"success":True,"message":message,"data":data,"error":None,"request_id":request.state.request_id}
ADMIN_RESULTS=("super_admin","exam_admin","report_viewer")
MUTATE_RESULTS=("super_admin","exam_admin")

async def version_by_public(db,public_id):
    item=await db.scalar(select(ExamVersion).where(ExamVersion.public_id==public_id))
    if not item:raise HTTPException(404,"Exam version not found")
    return item
async def attempt_by_public(db,public_id):
    item=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==public_id))
    if not item:raise HTTPException(404,"Attempt not found")
    return item
async def latest_evaluation(db,attempt_id):
    return await db.scalar(select(AttemptEvaluation).where(AttemptEvaluation.attempt_id==attempt_id).order_by(AttemptEvaluation.evaluation_version.desc()))
async def activate_scheduled(db):
    due=(await db.scalars(select(ResultPublication).where(ResultPublication.publication_mode=="scheduled",ResultPublication.is_active.is_(False),ResultPublication.published_at<=utcnow()))).all()
    for publication in due:
        active=(await db.scalars(select(ResultPublication).where(ResultPublication.exam_version_id==publication.exam_version_id,ResultPublication.is_active.is_(True)))).all()
        for item in active:item.is_active=False
        publication.is_active=True
        attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.exam_version_id==publication.exam_version_id))).all()
        for attempt in attempts:
            evaluation=await latest_evaluation(db,attempt.id)
            if evaluation and evaluation.status==EvaluationStatus.EVALUATED:evaluation.status=EvaluationStatus.PUBLISHED
        add_audit(db,"result_published","exam_version",str(publication.exam_version_id),new_values={"mode":"scheduled","publication":publication.public_id})
    if due:await db.commit()

@router.get("/admin/results/exams")
async def result_exams(request:Request,user:User=Depends(require_roles(*ADMIN_RESULTS)),db:AsyncSession=Depends(get_db)):
    await activate_scheduled(db);versions=(await db.scalars(select(ExamVersion).order_by(ExamVersion.created_at.desc()))).all();items=[]
    for version in versions:
        exam=await db.get(Exam,version.exam_id);dashboard=await exam_dashboard(db,version);items.append({"exam_version_public_id":version.public_id,"title":exam.title,"code":exam.code,"version":version.version_number,**dashboard})
    return env(request,"Result examinations retrieved",{"items":items})

@router.get("/admin/results/exams/{version_public_id}")
async def result_dashboard(version_public_id:str,request:Request,user:User=Depends(require_roles(*ADMIN_RESULTS)),db:AsyncSession=Depends(get_db)):
    version=await version_by_public(db,version_public_id);exam=await db.get(Exam,version.exam_id);return env(request,"Exam result dashboard retrieved",{"exam":{"title":exam.title,"code":exam.code,"version":version.version_number},"rules":{"pass_percentage":str(version.pass_percentage),"multiple_correct_mode":version.multiple_correct_mode,"ranking_enabled":version.ranking_enabled,"ranking_rule":version.ranking_rule or []},**await exam_dashboard(db,version)})

@router.get("/admin/results/exams/{version_public_id}/candidates")
async def candidates(version_public_id:str,request:Request,pass_status:str|None=None,result_status:str|None=None,min_score:float|None=None,max_score:float|None=None,user:User=Depends(require_roles(*ADMIN_RESULTS)),db:AsyncSession=Depends(get_db)):
    version=await version_by_public(db,version_public_id);attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.exam_version_id==version.id).order_by(ExamAttempt.submitted_at.desc()))).all();items=[]
    for attempt in attempts:
        evaluation=await latest_evaluation(db,attempt.id);student=await db.get(User,attempt.student_user_id);profile=await db.scalar(select(StudentProfile).where(StudentProfile.user_id==student.id));rank=await db.scalar(select(ResultRank).where(ResultRank.evaluation_id==evaluation.id)) if evaluation else None
        row={"attempt_public_id":attempt.public_id,"student":f"{student.first_name} {student.last_name}","student_code":profile.student_code if profile else None,"attempt_number":attempt.attempt_number,"attempt_status":attempt.status.value,"started_at":attempt.started_at,"submitted_at":attempt.submitted_at,"completion_seconds":max(0,int(((attempt.submitted_at or attempt.server_end_at)-(attempt.started_at or attempt.submitted_at)).total_seconds())) if attempt.started_at else None,"evaluation_public_id":evaluation.public_id if evaluation else None,"result_status":evaluation.status.value if evaluation else "pending_evaluation","score":float(evaluation.marks_obtained) if evaluation else None,"total_marks":float(evaluation.total_marks) if evaluation else None,"percentage":float(evaluation.percentage) if evaluation else None,"pass_status":evaluation.pass_status if evaluation else None,"rank":rank.rank if rank else None}
        if pass_status and row["pass_status"]!=pass_status:continue
        if result_status and row["result_status"]!=result_status:continue
        if min_score is not None and (row["score"] is None or row["score"]<min_score):continue
        if max_score is not None and (row["score"] is None or row["score"]>max_score):continue
        items.append(row)
    return env(request,"Candidate results retrieved",{"items":items})

@router.get("/admin/results/attempts/{attempt_public_id}")
async def candidate_detail(attempt_public_id:str,request:Request,user:User=Depends(require_roles(*ADMIN_RESULTS)),db:AsyncSession=Depends(get_db)):
    attempt=await attempt_by_public(db,attempt_public_id);evaluation=await latest_evaluation(db,attempt.id)
    if not evaluation:raise HTTPException(409,"Attempt has not been evaluated")
    detail=await evaluation_detail(db,evaluation,True);from app.models import AttemptEvent
    events=(await db.scalars(select(AttemptEvent).where(AttemptEvent.attempt_id==attempt.id).order_by(AttemptEvent.event_time))).all();detail["timeline"]=[{"type":e.event_type,"time":e.event_time,"metadata":e.event_metadata} for e in events];detail["device"]={"device_id":attempt.device_id,"initial_ip":attempt.initial_ip_address,"latest_ip":attempt.latest_ip_address,"user_agent":attempt.user_agent};history=(await db.scalars(select(AttemptEvaluation).where(AttemptEvaluation.attempt_id==attempt.id).order_by(AttemptEvaluation.evaluation_version))).all();detail["evaluation_history"]=[{"version":e.evaluation_version,"status":e.status.value,"score":str(e.marks_obtained),"evaluated_at":e.evaluated_at,"reason":e.reason,"checksum":e.checksum} for e in history];return env(request,"Candidate result detail retrieved",detail)

@router.post("/admin/results/attempts/{attempt_public_id}/evaluate")
async def evaluate(attempt_public_id:str,payload:EvaluationRequest,request:Request,user:User=Depends(require_roles(*MUTATE_RESULTS)),db:AsyncSession=Depends(get_db)):
    attempt=await attempt_by_public(db,attempt_public_id);prior=await db.scalar(select(AttemptIdempotencyKey).where(AttemptIdempotencyKey.attempt_id==attempt.id,AttemptIdempotencyKey.request_type=="evaluation",AttemptIdempotencyKey.idempotency_key==payload.request_id))
    if prior:return env(request,"Attempt evaluation already completed",prior.response_payload)
    evaluation=await evaluate_attempt(db,attempt,"admin_manual",user);detail=await evaluation_detail(db,evaluation,False);db.add(AttemptIdempotencyKey(attempt_id=attempt.id,idempotency_key=payload.request_id,request_type="evaluation",response_payload=jsonable_encoder(detail)));await db.commit();return env(request,"Attempt evaluated",detail)

@router.post("/admin/results/attempts/{attempt_public_id}/re-evaluate")
async def reevaluate(attempt_public_id:str,payload:ReEvaluationRequest,request:Request,user:User=Depends(require_roles(*MUTATE_RESULTS)),db:AsyncSession=Depends(get_db)):
    if not payload.approved:raise HTTPException(400,"Approved re-evaluation confirmation is required")
    attempt=await attempt_by_public(db,attempt_public_id);prior=await db.scalar(select(AttemptIdempotencyKey).where(AttemptIdempotencyKey.attempt_id==attempt.id,AttemptIdempotencyKey.request_type=="re_evaluation",AttemptIdempotencyKey.idempotency_key==payload.request_id))
    if prior:return env(request,"Re-evaluation already completed",prior.response_payload)
    add_audit(db,"re_evaluation_requested","exam_attempt",attempt.public_id,user,new_values={"reason":payload.reason,"request_id":payload.request_id});evaluation=await evaluate_attempt(db,attempt,"approved_re_evaluation",user,payload.reason,True);detail=await evaluation_detail(db,evaluation,False);db.add(AttemptIdempotencyKey(attempt_id=attempt.id,idempotency_key=payload.request_id,request_type="re_evaluation",response_payload=jsonable_encoder(detail)));await db.commit();return env(request,"Re-evaluation completed",detail)

@router.post("/admin/results/attempts/{attempt_public_id}/withhold")
async def withhold(attempt_public_id:str,payload:WithholdRequest,request:Request,user:User=Depends(require_roles(*MUTATE_RESULTS)),db:AsyncSession=Depends(get_db)):
    attempt=await attempt_by_public(db,attempt_public_id);evaluation=await latest_evaluation(db,attempt.id)
    if not evaluation:raise HTTPException(409,"Attempt has not been evaluated")
    evaluation.status=EvaluationStatus.WITHHELD;add_audit(db,"result_withheld","attempt_evaluation",evaluation.public_id,user,new_values={"reason":payload.reason});await db.commit();return env(request,"Candidate result withheld",{"evaluation_public_id":evaluation.public_id,"status":"withheld"})

@router.post("/admin/results/exams/{version_public_id}/publish")
async def publish(version_public_id:str,payload:PublicationRequest,request:Request,user:User=Depends(require_roles(*MUTATE_RESULTS)),db:AsyncSession=Depends(get_db)):
    version=await version_by_public(db,version_public_id);attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.exam_version_id==version.id,ExamAttempt.status.in_([AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED])))).all()
    evaluations=[await latest_evaluation(db,item.id) for item in attempts]
    if any(item is None or item.status not in {EvaluationStatus.EVALUATED,EvaluationStatus.WITHHELD,EvaluationStatus.PUBLISHED} for item in evaluations):raise HTTPException(409,"All submitted attempts must be evaluated before publication")
    if version.ranking_enabled:await generate_ranks(db,version,user)
    prior=(await db.scalars(select(ResultPublication).where(ResultPublication.exam_version_id==version.id).order_by(ResultPublication.publication_version.desc()))).first()
    if prior:prior.is_active=False
    scheduled=payload.publication_mode=="scheduled";publish_at=payload.scheduled_at or version.scheduled_publication_at if scheduled else utcnow()
    if publish_at and publish_at.tzinfo:publish_at=publish_at.astimezone(timezone.utc).replace(tzinfo=None)
    if scheduled and (not publish_at or publish_at<=utcnow()):raise HTTPException(400,"A future scheduled publication time is required")
    publication=ResultPublication(exam_version_id=version.id,publication_version=(prior.publication_version+1 if prior else 1),published_by=user.id,published_at=publish_at,publication_mode=payload.publication_mode,remarks=payload.remarks,is_active=not scheduled);db.add(publication)
    if not scheduled:
        for item in evaluations:
            if item.status!=EvaluationStatus.WITHHELD:item.status=EvaluationStatus.PUBLISHED
    add_audit(db,"result_republished" if prior else "result_published","exam_version",version.public_id,user,new_values={"mode":payload.publication_mode,"remarks":payload.remarks,"scheduled_at":publish_at.isoformat()});await db.commit();return env(request,"Results scheduled" if scheduled else "Results published",{"publication_public_id":publication.public_id,"publication_version":publication.publication_version,"published_at":publication.published_at,"status":"scheduled" if scheduled else "published"})

@router.post("/admin/results/exams/{version_public_id}/withhold")
async def withhold_all(version_public_id:str,payload:WithholdRequest,request:Request,user:User=Depends(require_roles(*MUTATE_RESULTS)),db:AsyncSession=Depends(get_db)):
    version=await version_by_public(db,version_public_id);attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.exam_version_id==version.id))).all();count=0
    for attempt in attempts:
        evaluation=await latest_evaluation(db,attempt.id)
        if evaluation and evaluation.status!=EvaluationStatus.CANCELLED:evaluation.status=EvaluationStatus.WITHHELD;count+=1
    publications=(await db.scalars(select(ResultPublication).where(ResultPublication.exam_version_id==version.id,ResultPublication.is_active.is_(True)))).all()
    for item in publications:item.is_active=False
    add_audit(db,"result_withheld","exam_version",version.public_id,user,new_values={"reason":payload.reason,"results":count});await db.commit();return env(request,"All examination results withheld",{"withheld":count})

async def export_rows(db,version,export_type):
    fake=type("R",(),{"state":type("S",(),{"request_id":"export"})()})()
    result=await candidates(version.public_id,fake,user=None,db=db)
    base=result["data"]["items"]
    if export_type=="section_results":
        rows=[]
        for candidate in base:
            attempt=await attempt_by_public(db,candidate["attempt_public_id"]);evaluation=await latest_evaluation(db,attempt.id)
            if evaluation:
                detail=await evaluation_detail(db,evaluation,False)
                for section in detail["sections"]:rows.append({"student":candidate["student"],"student_code":candidate["student_code"],"attempt_number":candidate["attempt_number"],**section})
        return rows
    if export_type=="question_level_results":
        rows=[]
        for candidate in base:
            attempt=await attempt_by_public(db,candidate["attempt_public_id"]);evaluation=await latest_evaluation(db,attempt.id)
            if evaluation:
                detail=await evaluation_detail(db,evaluation,True)
                for number,item in enumerate(detail["questions"],1):rows.append({"student":candidate["student"],"student_code":candidate["student_code"],"attempt_number":candidate["attempt_number"],"question_number":number,**item})
        return rows
    if export_type=="attendance_report":
        return [{key:item.get(key) for key in ["student","student_code","attempt_number","attempt_status","started_at","submitted_at","completion_seconds"]} for item in base]
    if export_type=="attempt_status_report":
        return [{key:item.get(key) for key in ["student","student_code","attempt_number","attempt_status","result_status","started_at","submitted_at"]} for item in base]
    return base

@router.get("/admin/results/exams/{version_public_id}/export")
async def export(version_public_id:str,request:Request,format:str=Query("csv",pattern="^(csv|xlsx)$"),export_type:str=Query("summary_results"),user:User=Depends(require_roles(*ADMIN_RESULTS)),db:AsyncSession=Depends(get_db)):
    allowed={"summary_results","detailed_candidate_scores","section_results","question_level_results","attendance_report","attempt_status_report"}
    if export_type not in allowed:raise HTTPException(400,"Unsupported export type")
    if export_type=="question_level_results" and not {r.code for r in user.roles}.intersection({"super_admin","exam_admin"}):raise HTTPException(403,"Question-level answer export is not permitted")
    version=await version_by_public(db,version_public_id);rows=await export_rows(db,version,export_type);headers=list(dict.fromkeys(key for row in rows for key in row.keys())) if rows else ["student","student_code","attempt_number","status"]
    if format=="csv":
        output=StringIO();writer=csv.DictWriter(output,fieldnames=headers,extrasaction="ignore");writer.writeheader();writer.writerows(rows);content=output.getvalue().encode("utf-8-sig");media="text/csv"
    else:
        book=Workbook();sheet=book.active;sheet.title="Results";sheet.append(headers)
        for row in rows:sheet.append([", ".join(map(str,row.get(key))) if isinstance(row.get(key),list) else row.get(key) for key in headers])
        output=BytesIO();book.save(output);content=output.getvalue();media="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    job=ResultExportJob(exam_version_id=version.id,export_type=export_type,file_format=format,status="completed",requested_by=user.id,row_count=len(rows),checksum=hashlib.sha256(content).hexdigest(),completed_at=utcnow());db.add(job);add_audit(db,"export_generated","result_export",job.public_id,user,new_values={"type":export_type,"format":format,"rows":len(rows)});await db.commit()
    return Response(content=content,media_type=media,headers={"Content-Disposition":f'attachment; filename="results-{version.public_id}.{format}"',"X-Export-Job":job.public_id})

@router.get("/student/results")
async def student_results(request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    await activate_scheduled(db);attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.student_user_id==user.id,ExamAttempt.status.in_([AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED])).order_by(ExamAttempt.submitted_at.desc()))).all();items=[]
    for attempt in attempts:
        evaluation=await latest_evaluation(db,attempt.id);version=await db.get(ExamVersion,attempt.exam_version_id);exam=await db.get(Exam,version.exam_id)
        if not evaluation or evaluation.status not in {EvaluationStatus.PUBLISHED}:continue
        rank=await db.scalar(select(ResultRank).where(ResultRank.evaluation_id==evaluation.id))
        item={"evaluation_public_id":evaluation.public_id,"exam_title":exam.title,"exam_code":exam.code,"attempt_number":attempt.attempt_number,"submitted_at":attempt.submitted_at,"result_status":"published"}
        if version.show_score:item["score"]=str(evaluation.marks_obtained);item["total_marks"]=str(evaluation.total_marks)
        if version.show_percentage:item["percentage"]=str(evaluation.percentage)
        if version.show_pass_status:item["pass_status"]=evaluation.pass_status
        if version.show_rank:item["rank"]=rank.rank if rank else None
        items.append(item)
    return env(request,"Published results retrieved",{"items":items})

@router.get("/student/results/{evaluation_public_id}")
async def student_result(evaluation_public_id:str,request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    await activate_scheduled(db);evaluation=await db.scalar(select(AttemptEvaluation).where(AttemptEvaluation.public_id==evaluation_public_id));attempt=await db.get(ExamAttempt,evaluation.attempt_id) if evaluation else None
    if not evaluation or not attempt or attempt.student_user_id!=user.id:raise HTTPException(404,"Published result not found")
    if evaluation.status!=EvaluationStatus.PUBLISHED:raise HTTPException(404,"Published result not found")
    version=await db.get(ExamVersion,attempt.exam_version_id);detail=await evaluation_detail(db,evaluation,version.answer_review_allowed)
    visible={"evaluation_public_id":detail["evaluation_public_id"],"result_status":"published","exam":detail["exam"],"attempt":detail["attempt"],"score":{}}
    if version.show_score:visible["score"].update({"marks_obtained":detail["score"]["marks_obtained"],"total_marks":detail["score"]["total_marks"]})
    if version.show_percentage:visible["score"]["percentage"]=detail["score"]["percentage"]
    if version.show_pass_status:visible["score"]["pass_status"]=detail["score"]["pass_status"]
    if version.show_rank:visible["score"]["rank"]=detail["score"]["rank"]
    if version.show_section_performance:visible["sections"]=detail["sections"]
    if version.show_subject_performance:visible["analysis"]=[item for item in detail["analysis"] if item["dimension"]=="subject"]
    if version.answer_review_allowed:
        visible["questions"]=detail["questions"]
        if not version.show_correct_answers:
            for item in visible["questions"]:item.pop("correct_answer",None)
        if not version.show_explanations:
            for item in visible["questions"]:item.pop("explanation",None)
    return env(request,"Published result retrieved",visible)
