import hashlib, hmac, secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import AttemptAnswer, AttemptEvent, AttemptIdempotencyKey, AttemptQuestion, AttemptQuestionOption, AttemptStatus, Exam, ExamAssignment, ExamAttempt, ExamSection, ExamVersion, ExamVersionQuestion, ExamVersionStatus, QuestionVersion, User
from app.schemas.attempts import AnswerSaveRequest, AttemptStartRequest

ACTIVE={AttemptStatus.STARTING,AttemptStatus.IN_PROGRESS,AttemptStatus.PAUSED_BY_SYSTEM}
FINAL={AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED,AttemptStatus.EXPIRED,AttemptStatus.CANCELLED,AttemptStatus.INVALIDATED}
def utcnow():return datetime.now(timezone.utc).replace(tzinfo=None)
def token_hash(value:str):return hashlib.sha256(value.encode()).hexdigest()
def receipt_number(attempt:ExamAttempt):return attempt.receipt_number or f"EX-{utcnow():%Y%m%d}-{attempt.public_id.split('-')[0].upper()}"

def request_meta(request):
    return request.client.host if request.client else "unknown",request.headers.get("user-agent","unknown")

async def add_event(db:AsyncSession,attempt:ExamAttempt,event_type:str,request=None,metadata:dict|None=None):
    ip,agent=request_meta(request) if request else (attempt.latest_ip_address,attempt.user_agent)
    db.add(AttemptEvent(attempt_id=attempt.id,event_type=event_type,event_time=utcnow(),event_metadata=metadata,ip_address=ip,user_agent=agent))

async def load_attempt(db:AsyncSession,public_id:str,user:User,session_token:str|None,device_id:str|None,lock=False):
    query=select(ExamAttempt).where(ExamAttempt.public_id==public_id)
    if lock:query=query.with_for_update()
    attempt=await db.scalar(query)
    if not attempt:raise HTTPException(404,"Attempt not found")
    if attempt.student_user_id!=user.id:raise HTTPException(403,"Attempt access is not permitted")
    if not session_token or not attempt.session_token_hash or not hmac.compare_digest(token_hash(session_token),attempt.session_token_hash):raise HTTPException(401,"Attempt session is invalid")
    version=await db.get(ExamVersion,attempt.exam_version_id)
    if version and version.single_device_only and (not device_id or device_id!=attempt.device_id):raise HTTPException(409,"This attempt is bound to another device")
    return attempt,version

async def auto_submit(db:AsyncSession,attempt:ExamAttempt,reason="server_timer_expired"):
    if attempt.status not in ACTIVE:return False
    now=utcnow()
    if not attempt.server_end_at or now<attempt.server_end_at:return False
    attempt.status=AttemptStatus.AUTO_SUBMITTED;attempt.auto_submitted_at=now;attempt.submitted_at=now;attempt.submission_reason=reason;attempt.receipt_number=receipt_number(attempt);attempt.last_activity_at=now
    await add_event(db,attempt,"attempt_submitted",metadata={"submission_type":"automatic","reason":reason});await db.flush()
    from app.services.evaluation import evaluate_attempt
    await evaluate_attempt(db,attempt,"automatic_submission")
    return True

async def process_overdue(db:AsyncSession):
    rows=(await db.scalars(select(ExamAttempt).where(ExamAttempt.status.in_(list(ACTIVE)),ExamAttempt.server_end_at<=utcnow()).with_for_update())).all();count=0
    for attempt in rows:
        if await auto_submit(db,attempt):count+=1
    if count:await db.commit()
    return count

async def timing(db:AsyncSession,attempt:ExamAttempt):
    if await auto_submit(db,attempt):await db.commit()
    now=utcnow();remaining=max(0,int(((attempt.server_end_at or now)-now).total_seconds()))
    return {"server_time":now,"attempt_end_at":attempt.server_end_at,"remaining_seconds":remaining,"attempt_status":attempt.status.value}

async def question_payload(db:AsyncSession,aq:AttemptQuestion,answer:AttemptAnswer|None):
    version=await db.get(QuestionVersion,aq.question_version_id);snapshot=version.question_snapshot;stored_options=(await db.scalars(select(AttemptQuestionOption).where(AttemptQuestionOption.attempt_question_id==aq.id).order_by(AttemptQuestionOption.displayed_sequence))).all();source={x["public_id"]:x for x in version.options_snapshot}
    options=[{"public_id":o.public_id,"option_text":source.get(o.question_option_version_id,{}).get("option_text",""),"option_image_url":source.get(o.question_option_version_id,{}).get("option_image_url"),"displayed_sequence":o.displayed_sequence} for o in stored_options]
    section=await db.get(ExamSection,aq.section_id) if aq.section_id else None
    return {"public_id":aq.public_id,"display_sequence":aq.sequence_number,"question_type":snapshot["question_type"],"question_text":snapshot["question_text"],"formatted_content":snapshot.get("formatted_content"),"image_url":snapshot.get("image_url"),"marks":str(aq.marks),"section":{"public_id":section.public_id,"title":section.title,"sequence_number":section.sequence_number} if section else None,"options":options,"selected_option_ids":answer.selected_option_ids if answer else [],"is_marked_for_review":answer.is_marked_for_review if answer else False,"save_version":answer.save_version if answer else 0}

async def attempt_payload(db:AsyncSession,attempt:ExamAttempt,version:ExamVersion|None=None):
    version=version or await db.get(ExamVersion,attempt.exam_version_id);exam=await db.get(Exam,version.exam_id);questions=(await db.scalars(select(AttemptQuestion).where(AttemptQuestion.attempt_id==attempt.id).order_by(AttemptQuestion.sequence_number))).all();answers=(await db.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id==attempt.id))).all();answer_map={a.attempt_question_id:a for a in answers};announcements=(await db.scalars(select(AttemptEvent).where(AttemptEvent.attempt_id==attempt.id,AttemptEvent.event_type=="admin_announcement").order_by(AttemptEvent.event_time.desc()).limit(5))).all()
    current=next((q for q in questions if q.id==attempt.current_question_id),questions[0] if questions else None)
    palette=[];answered=marked=visited=0
    for q in questions:
        answer=answer_map.get(q.id);has_answer=bool(answer and answer.selected_option_ids);is_marked=bool(answer and answer.is_marked_for_review);is_visited=bool(q.visited_at)
        answered+=has_answer;marked+=is_marked;visited+=is_visited;palette.append({"public_id":q.public_id,"sequence_number":q.sequence_number,"section_public_id":(await db.get(ExamSection,q.section_id)).public_id if q.section_id else None,"visited":is_visited,"answered":has_answer,"marked_for_review":is_marked,"current":q.id==attempt.current_question_id})
    clock=await timing(db,attempt)
    return {"attempt":{"public_id":attempt.public_id,"attempt_number":attempt.attempt_number,"exam":{"public_id":exam.public_id,"title":exam.title,"code":exam.code},"status":attempt.status.value,"started_at":attempt.started_at,"last_saved_at":attempt.last_saved_at},"timer":clock,"policies":{"previous_navigation_allowed":version.previous_navigation_allowed,"section_navigation_locked":version.section_navigation_locked,"clear_answer_allowed":version.clear_answer_allowed,"review_marking_allowed":version.review_marking_allowed,"full_screen_required":version.full_screen_required,"single_device_only":version.single_device_only,"one_question_per_page":version.one_question_per_page},"announcements":[{"message":item.event_metadata.get("message"),"sent_at":item.event_time} for item in announcements],"current_question":await question_payload(db,current,answer_map.get(current.id)) if current else None,"palette":palette,"summary":{"total":len(questions),"answered":answered,"unanswered":len(questions)-answered,"not_visited":len(questions)-visited,"marked_for_review":marked}}

async def start_attempt(db:AsyncSession,assignment_public_id:str,payload:AttemptStartRequest,user:User,request):
    assignment=await db.scalar(select(ExamAssignment).where(ExamAssignment.public_id==assignment_public_id).with_for_update())
    if not assignment or assignment.student_user_id!=user.id:raise HTTPException(404,"Exam assignment not found")
    if assignment.revoked_at:raise HTTPException(403,"Exam assignment has been revoked")
    version=await db.get(ExamVersion,assignment.exam_version_id);exam=await db.get(Exam,version.exam_id) if version else None;now=utcnow()
    if not version or version.status not in {ExamVersionStatus.PUBLISHED,ExamVersionStatus.ACTIVE}:raise HTTPException(409,"Exam version is not available")
    window_start=assignment.available_from or version.available_from;window_end=assignment.available_until or version.available_until
    if now<window_start:raise HTTPException(409,"Exam window has not started")
    if now>window_end:raise HTTPException(409,"Exam window has ended")
    if version.identity_confirmation_required and not payload.identity_confirmed:raise HTTPException(400,"Identity confirmation is required")
    existing=await db.scalar(select(ExamAttempt).where(ExamAttempt.assignment_id==assignment.id,ExamAttempt.status.in_(list(ACTIVE))).with_for_update())
    conflicting=await db.scalar(select(ExamAttempt).where(ExamAttempt.student_user_id==user.id,ExamAttempt.assignment_id!=assignment.id,ExamAttempt.status.in_(list(ACTIVE))).with_for_update())
    if conflicting:raise HTTPException(409,"Another examination attempt is already active")
    raw_token=secrets.token_urlsafe(32)
    if existing:
        if version.single_device_only and existing.device_id and existing.device_id!=payload.device_id:raise HTTPException(409,"An active attempt already exists on another device")
        existing.device_id=payload.device_id;existing.session_token_hash=token_hash(raw_token);existing.latest_ip_address=request_meta(request)[0];existing.last_activity_at=now;await db.commit()
        return existing,version,raw_token,True
    used=await db.scalar(select(func.count(ExamAttempt.id)).where(ExamAttempt.assignment_id==assignment.id,ExamAttempt.status.notin_([AttemptStatus.CANCELLED,AttemptStatus.INVALIDATED]))) or 0;maximum=assignment.max_attempts or version.max_attempts
    if used>=maximum:raise HTTPException(409,"Maximum attempts have been exhausted")
    if version.identity_confirmation_required:assignment.identity_confirmed_at=now
    end_at=min(now+timedelta(minutes=version.duration_minutes+assignment.extra_time_minutes),window_end)
    attempt=ExamAttempt(exam_version_id=version.id,student_user_id=user.id,assignment_id=assignment.id,attempt_number=used+1,status=AttemptStatus.STARTING,started_at=now,server_end_at=end_at,last_activity_at=now,device_id=payload.device_id,session_token_hash=token_hash(raw_token),initial_ip_address=request_meta(request)[0],latest_ip_address=request_meta(request)[0],user_agent=request_meta(request)[1],extra_time_minutes=assignment.extra_time_minutes)
    db.add(attempt);await db.flush();configured=(await db.scalars(select(ExamVersionQuestion).where(ExamVersionQuestion.exam_version_id==version.id).order_by(ExamVersionQuestion.sequence_number))).all()
    if not configured:raise HTTPException(409,"Exam version has no allocated questions")
    configured=list(configured);fixed=[item for item in configured if not item.selection_pool];pools={}
    for item in configured:
        if item.selection_pool:pools.setdefault(item.selection_pool,[]).append(item)
    configured=fixed
    for pool,items in pools.items():
        count=items[0].selection_count or len(items)
        if count<1 or count>len(items):raise HTTPException(409,f"Question selection pool '{pool}' is invalid")
        configured.extend(secrets.SystemRandom().sample(items,count))
    configured.sort(key=lambda item:item.sequence_number)
    if version.randomize_questions:secrets.SystemRandom().shuffle(configured)
    first=None
    for sequence,item in enumerate(configured,start=1):
        aq=AttemptQuestion(attempt_id=attempt.id,section_id=item.section_id,question_version_id=item.question_version_id,sequence_number=sequence,marks=item.marks,negative_marks=item.negative_marks,visited_at=now if sequence==1 else None);db.add(aq);await db.flush();first=first or aq
        qversion=await db.get(QuestionVersion,item.question_version_id);options=list(qversion.options_snapshot)
        if version.randomize_options:secrets.SystemRandom().shuffle(options)
        for displayed,option in enumerate(options,start=1):db.add(AttemptQuestionOption(attempt_question_id=aq.id,question_option_version_id=option["public_id"],displayed_sequence=displayed))
    attempt.current_question_id=first.id;attempt.status=AttemptStatus.IN_PROGRESS;await add_event(db,attempt,"attempt_started",request,{"exam_version":version.public_id,"question_count":len(configured),"request_id":payload.request_id});await db.commit()
    return attempt,version,raw_token,False

async def save_answer(db:AsyncSession,attempt:ExamAttempt,version:ExamVersion,question_public_id:str,payload:AnswerSaveRequest,request):
    if await auto_submit(db,attempt):await db.commit();raise HTTPException(409,"Attempt time has expired")
    if attempt.status!=AttemptStatus.IN_PROGRESS:raise HTTPException(409,"Attempt no longer accepts answers")
    prior=await db.scalar(select(AttemptIdempotencyKey).where(AttemptIdempotencyKey.attempt_id==attempt.id,AttemptIdempotencyKey.request_type=="answer_save",AttemptIdempotencyKey.idempotency_key==payload.request_id))
    if prior:return prior.response_payload
    recent=await db.scalar(select(func.count(AttemptEvent.id)).where(AttemptEvent.attempt_id==attempt.id,AttemptEvent.event_type.in_(["answer_saved","invalid_answer_request"]),AttemptEvent.event_time>=utcnow()-timedelta(minutes=1))) or 0
    if recent>=120:raise HTTPException(429,"Answer-save rate limit exceeded")
    question=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.public_id==question_public_id,AttemptQuestion.attempt_id==attempt.id))
    if not question:await add_event(db,attempt,"invalid_answer_request",request,{"reason":"question_ownership"});await db.commit();raise HTTPException(400,"Question does not belong to this attempt")
    options=(await db.scalars(select(AttemptQuestionOption).where(AttemptQuestionOption.attempt_question_id==question.id))).all();allowed={o.public_id for o in options};selected=list(dict.fromkeys(payload.selected_option_ids))
    if not set(selected).issubset(allowed):await add_event(db,attempt,"invalid_answer_request",request,{"reason":"invalid_option"});await db.commit();raise HTTPException(400,"One or more selected options are invalid")
    qversion=await db.get(QuestionVersion,question.question_version_id)
    if qversion.question_snapshot["question_type"]!="multiple_correct" and len(selected)>1:raise HTTPException(400,"This question accepts only one option")
    answer=await db.scalar(select(AttemptAnswer).where(AttemptAnswer.attempt_question_id==question.id).with_for_update())
    if answer and payload.save_version!=answer.save_version:raise HTTPException(409,{"message":"Stale answer version","current_save_version":answer.save_version,"selected_option_ids":answer.selected_option_ids})
    if not answer and payload.save_version!=0:raise HTTPException(409,"Stale answer version")
    if answer and answer.selected_option_ids and not selected and not version.clear_answer_allowed:raise HTTPException(409,"Clearing an answer is not permitted")
    if payload.is_marked_for_review and not version.review_marking_allowed:raise HTTPException(409,"Marking for review is not permitted")
    now=utcnow()
    if not answer:answer=AttemptAnswer(attempt_question_id=question.id,attempt_id=attempt.id,selected_option_ids=selected,is_marked_for_review=payload.is_marked_for_review,first_answered_at=now if selected else None,last_answered_at=now if selected else None,save_version=1);db.add(answer)
    else:
        answer.selected_option_ids=selected;answer.is_marked_for_review=payload.is_marked_for_review;answer.first_answered_at=answer.first_answered_at or (now if selected else None);answer.last_answered_at=now if selected else answer.last_answered_at;answer.save_version+=1
    attempt.last_saved_at=now;attempt.last_activity_at=now;attempt.latest_ip_address=request_meta(request)[0];await add_event(db,attempt,"answer_saved",request,{"attempt_question":question.public_id,"save_version":answer.save_version});await db.flush();response={"saved":True,"attempt_question_public_id":question.public_id,"selected_option_ids":selected,"is_marked_for_review":answer.is_marked_for_review,"save_version":answer.save_version,"saved_at":now.isoformat()};db.add(AttemptIdempotencyKey(attempt_id=attempt.id,idempotency_key=payload.request_id,request_type="answer_save",response_payload=response));await db.commit();return response

async def submission_receipt(db:AsyncSession,attempt:ExamAttempt,submission_type:str|None=None):
    from app.models import AttemptEvaluation, StudentProfile
    version=await db.get(ExamVersion,attempt.exam_version_id);exam=await db.get(Exam,version.exam_id);student=await db.get(User,attempt.student_user_id);profile=await db.scalar(select(StudentProfile).where(StudentProfile.user_id==student.id));evaluation=await db.scalar(select(AttemptEvaluation).where(AttemptEvaluation.attempt_id==attempt.id).order_by(AttemptEvaluation.evaluation_version.desc()))
    return {"attempt_public_id":attempt.public_id,"attempt_number":attempt.attempt_number,"exam_title":exam.title,"student_name":f"{student.first_name} {student.last_name}","student_code":profile.student_code if profile else None,"submitted_at":attempt.submitted_at,"submission_type":submission_type or ("automatic" if attempt.status==AttemptStatus.AUTO_SUBMITTED else "manual"),"receipt_number":attempt.receipt_number,"result_status":evaluation.status.value if evaluation else "pending_evaluation"}
