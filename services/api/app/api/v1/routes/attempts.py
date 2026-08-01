from datetime import timedelta
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models import AttemptAnswer, AttemptEvent, AttemptIdempotencyKey, AttemptQuestion, AttemptStatus, Exam, ExamAssignment, ExamAttempt, ExamSection, ExamVersion, ExamVersionStatus, User
from app.schemas.attempts import AnswerSaveRequest, AttemptEventRequest, AttemptStartRequest, AttemptSubmitRequest, NavigationRequest
from app.services.attempts import ACTIVE, add_event, attempt_payload, auto_submit, load_attempt, process_overdue, question_payload, request_meta, save_answer, start_attempt, submission_receipt, timing, utcnow

router=APIRouter(tags=["student examination attempts"])
def env(request,message,data=None):return{"success":True,"message":message,"data":data,"error":None,"request_id":request.state.request_id}

@router.get("/student/exams")
async def assigned_exams(request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    await process_overdue(db);assignments=(await db.scalars(select(ExamAssignment).where(ExamAssignment.student_user_id==user.id).order_by(ExamAssignment.created_at.desc()))).all();now=utcnow();items=[]
    for assignment in assignments:
        version=await db.get(ExamVersion,assignment.exam_version_id);exam=await db.get(Exam,version.exam_id);active=await db.scalar(select(ExamAttempt).where(ExamAttempt.assignment_id==assignment.id,ExamAttempt.status.in_(list(ACTIVE))).order_by(ExamAttempt.attempt_number.desc()));completed=await db.scalar(select(func.count(ExamAttempt.id)).where(ExamAttempt.assignment_id==assignment.id,ExamAttempt.status.in_([AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED]))) or 0;start=assignment.available_from or version.available_from;end=assignment.available_until or version.available_until;maximum=assignment.max_attempts or version.max_attempts
        availability="revoked" if assignment.revoked_at else "in_progress" if active else "upcoming" if now<start else "closed" if now>end or version.status in {ExamVersionStatus.CLOSED,ExamVersionStatus.CANCELLED} else "available" if completed<maximum else "completed"
        items.append({"assignment_public_id":assignment.public_id,"exam":{"public_id":exam.public_id,"title":exam.title,"code":exam.code,"description":exam.description},"duration_minutes":version.duration_minutes+assignment.extra_time_minutes,"available_from":start,"available_until":end,"max_attempts":maximum,"attempts_used":completed,"availability":availability,"active_attempt_public_id":active.public_id if active else None,"policies":{"identity_confirmation_required":version.identity_confirmation_required,"full_screen_required":version.full_screen_required,"single_device_only":version.single_device_only}})
    return env(request,"Assigned examinations retrieved",{"server_time":now,"items":items})

@router.get("/student/exams/{assignment_public_id}/preflight")
async def preflight(assignment_public_id:str,request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    assignment=await db.scalar(select(ExamAssignment).where(ExamAssignment.public_id==assignment_public_id,ExamAssignment.student_user_id==user.id))
    if not assignment:raise HTTPException(404,"Exam assignment not found")
    version=await db.get(ExamVersion,assignment.exam_version_id);exam=await db.get(Exam,version.exam_id);now=utcnow();start=assignment.available_from or version.available_from;end=assignment.available_until or version.available_until;active=await db.scalar(select(ExamAttempt).where(ExamAttempt.assignment_id==assignment.id,ExamAttempt.status.in_(list(ACTIVE))))
    return env(request,"Pre-exam details retrieved",{"server_time":now,"assignment_public_id":assignment.public_id,"exam":{"title":exam.title,"code":exam.code,"description":exam.description,"instructions":version.instructions or exam.instructions},"duration_minutes":version.duration_minutes+assignment.extra_time_minutes,"available_from":start,"available_until":end,"can_start":not assignment.revoked_at and version.status in {ExamVersionStatus.PUBLISHED,ExamVersionStatus.ACTIVE} and start<=now<=end,"active_attempt_public_id":active.public_id if active else None,"policies":{"identity_confirmation_required":version.identity_confirmation_required,"full_screen_required":version.full_screen_required,"single_device_only":version.single_device_only,"previous_navigation_allowed":version.previous_navigation_allowed,"clear_answer_allowed":version.clear_answer_allowed,"review_marking_allowed":version.review_marking_allowed}})

@router.post("/student/exams/{assignment_public_id}/start")
async def start(assignment_public_id:str,payload:AttemptStartRequest,request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,version,token,resumed=await start_attempt(db,assignment_public_id,payload,user,request);data=await attempt_payload(db,attempt,version);data["attempt_session_token"]=token;data["resumed"]=resumed
    return env(request,"Existing attempt resumed" if resumed else "Exam attempt started",data)

@router.get("/student/attempts/{attempt_public_id}")
async def resume(attempt_public_id:str,request:Request,x_attempt_token:str|None=Header(None),x_device_id:str|None=Header(None),user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,version=await load_attempt(db,attempt_public_id,user,x_attempt_token,x_device_id);attempt.last_activity_at=utcnow();attempt.latest_ip_address=request_meta(request)[0];await db.commit();return env(request,"Attempt restored",await attempt_payload(db,attempt,version))

@router.post("/student/attempts/{attempt_public_id}/navigate")
async def navigate(attempt_public_id:str,payload:NavigationRequest,request:Request,x_attempt_token:str|None=Header(None),x_device_id:str|None=Header(None),user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,version=await load_attempt(db,attempt_public_id,user,x_attempt_token,x_device_id,lock=True)
    if await auto_submit(db,attempt):await db.commit();raise HTTPException(409,"Attempt time has expired")
    if attempt.status!=AttemptStatus.IN_PROGRESS:raise HTTPException(409,"Attempt navigation is locked")
    target=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.public_id==payload.attempt_question_public_id,AttemptQuestion.attempt_id==attempt.id));current=await db.get(AttemptQuestion,attempt.current_question_id) if attempt.current_question_id else None
    if not target:raise HTTPException(400,"Question does not belong to this attempt")
    if current and not version.previous_navigation_allowed and target.sequence_number<current.sequence_number:raise HTTPException(409,"Previous navigation is not permitted")
    if current and version.section_navigation_locked and target.section_id!=current.section_id:
        section_answers=(await db.scalars(select(AttemptAnswer).join(AttemptQuestion,AttemptQuestion.id==AttemptAnswer.attempt_question_id).where(AttemptAnswer.attempt_id==attempt.id,AttemptQuestion.section_id==current.section_id))).all();current_section_answers=sum(bool(item.selected_option_ids) for item in section_answers)
        current_section_total=await db.scalar(select(func.count(AttemptQuestion.id)).where(AttemptQuestion.attempt_id==attempt.id,AttemptQuestion.section_id==current.section_id)) or 0
        current_section=await db.get(ExamSection,current.section_id) if current.section_id else None;target_section=await db.get(ExamSection,target.section_id) if target.section_id else None
        if not current_section or not target_section or target_section.sequence_number<current_section.sequence_number or current_section_answers<current_section_total:raise HTTPException(409,"The current section must be completed before moving forward")
    target.visited_at=target.visited_at or utcnow();attempt.current_question_id=target.id;attempt.last_activity_at=utcnow();attempt.latest_ip_address=request_meta(request)[0];await db.commit();answer=await db.scalar(select(AttemptAnswer).where(AttemptAnswer.attempt_question_id==target.id));return env(request,"Question opened",{"question":await question_payload(db,target,answer),"timer":await timing(db,attempt)})

@router.put("/student/attempts/{attempt_public_id}/questions/{question_public_id}/answer")
async def answer(attempt_public_id:str,question_public_id:str,payload:AnswerSaveRequest,request:Request,x_attempt_token:str|None=Header(None),x_device_id:str|None=Header(None),user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,version=await load_attempt(db,attempt_public_id,user,x_attempt_token,x_device_id,lock=True);saved=await save_answer(db,attempt,version,question_public_id,payload,request);return env(request,"Answer saved",{"acknowledgement":saved,"timer":await timing(db,attempt)})

@router.post("/student/attempts/{attempt_public_id}/events")
async def event(attempt_public_id:str,payload:AttemptEventRequest,request:Request,x_attempt_token:str|None=Header(None),x_device_id:str|None=Header(None),user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,_=await load_attempt(db,attempt_public_id,user,x_attempt_token,x_device_id);recent=await db.scalar(select(func.count(AttemptEvent.id)).where(AttemptEvent.attempt_id==attempt.id,AttemptEvent.event_time>=utcnow()-timedelta(minutes=1))) or 0
    if recent>=180:raise HTTPException(429,"Attempt event rate limit exceeded")
    await add_event(db,attempt,payload.event_type,request,payload.metadata);attempt.last_activity_at=utcnow();attempt.latest_ip_address=request_meta(request)[0];await db.commit();return env(request,"Attempt event recorded",{"event_type":payload.event_type,"timer":await timing(db,attempt)})

@router.post("/student/attempts/{attempt_public_id}/submit")
async def submit(attempt_public_id:str,payload:AttemptSubmitRequest,request:Request,x_attempt_token:str|None=Header(None),x_device_id:str|None=Header(None),user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,_=await load_attempt(db,attempt_public_id,user,x_attempt_token,x_device_id,lock=True)
    if attempt.status in {AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED}:return env(request,"Attempt was already submitted",await submission_receipt(db,attempt))
    if await auto_submit(db,attempt):await db.commit();return env(request,"Attempt auto-submitted at the deadline",await submission_receipt(db,attempt,"automatic"))
    if attempt.status!=AttemptStatus.IN_PROGRESS:raise HTTPException(409,"Attempt cannot be submitted")
    if not payload.confirmed:raise HTTPException(400,"Submission confirmation is required")
    previous=await db.scalar(select(AttemptIdempotencyKey).where(AttemptIdempotencyKey.attempt_id==attempt.id,AttemptIdempotencyKey.request_type=="submission",AttemptIdempotencyKey.idempotency_key==payload.request_id))
    if previous:return env(request,"Attempt already submitted",previous.response_payload)
    now=utcnow();attempt.status=AttemptStatus.SUBMITTED;attempt.submitted_at=now;attempt.submission_reason="student_confirmed_submission";attempt.receipt_number=f"EX-{now:%Y%m%d}-{attempt.public_id.split('-')[0].upper()}";attempt.last_activity_at=now;await add_event(db,attempt,"attempt_submitted",request,{"submission_type":"manual","request_id":payload.request_id});await db.flush()
    from app.services.evaluation import evaluate_attempt
    await evaluate_attempt(db,attempt,"manual_submission");receipt=await submission_receipt(db,attempt,"manual");stored={**receipt,"submitted_at":now.isoformat()};db.add(AttemptIdempotencyKey(attempt_id=attempt.id,idempotency_key=payload.request_id,request_type="submission",response_payload=stored));await db.commit();return env(request,"Attempt submitted successfully",receipt)

@router.get("/student/attempts/{attempt_public_id}/receipt")
async def receipt(attempt_public_id:str,request:Request,x_attempt_token:str|None=Header(None),x_device_id:str|None=Header(None),user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    attempt,_=await load_attempt(db,attempt_public_id,user,x_attempt_token,x_device_id)
    if attempt.status not in {AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED}:raise HTTPException(409,"Submission receipt is not available")
    return env(request,"Submission receipt retrieved",await submission_receipt(db,attempt))
