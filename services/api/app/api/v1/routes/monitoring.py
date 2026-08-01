from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models import AttemptAnswer, AttemptEvent, AttemptQuestion, AttemptStatus, Exam, ExamAssignment, ExamAttempt, ExamIncident, ExamSection, ExamVersion, IncidentStatus, User
from app.schemas.attempts import DeviceOverrideRequest
from app.schemas.results import AnnouncementRequest, IncidentCreateRequest, IncidentNoteRequest, IncidentResolveRequest
from app.services.attempts import ACTIVE, add_event, process_overdue, utcnow
from app.services.audit import add_audit

router=APIRouter(prefix="/admin",tags=["live attempt monitoring"])
def env(request,message,data=None):return{"success":True,"message":message,"data":data,"error":None,"request_id":request.state.request_id}
def meta(request):return(request.client.host if request.client else "unknown",request.headers.get("user-agent","unknown"),request.state.request_id)

@router.get("/live-attempts")
async def live_attempts(request:Request,status:str|None=None,user:User=Depends(require_roles("invigilator","exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    await process_overdue(db);query=select(ExamAttempt).order_by(ExamAttempt.started_at.desc())
    if status:query=query.where(ExamAttempt.status==status)
    else:query=query.where(ExamAttempt.status.in_(list(ACTIVE)))
    attempts=(await db.scalars(query.limit(500))).all();now=utcnow();items=[]
    warning_types=["full_screen_exited","tab_hidden","invalid_answer_request","network_disconnected"]
    for attempt in attempts:
        student=await db.get(User,attempt.student_user_id);version=await db.get(ExamVersion,attempt.exam_version_id);exam=await db.get(Exam,version.exam_id);total=await db.scalar(select(func.count(AttemptQuestion.id)).where(AttemptQuestion.attempt_id==attempt.id)) or 0;answers=(await db.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id==attempt.id))).all();warnings=await db.scalar(select(func.count(AttemptEvent.id)).where(AttemptEvent.attempt_id==attempt.id,AttemptEvent.event_type.in_(warning_types))) or 0;remaining=max(0,int(((attempt.server_end_at or now)-now).total_seconds()));last=attempt.last_activity_at or attempt.started_at;connected=bool(last and (now-last).total_seconds()<=60);current=await db.get(AttemptQuestion,attempt.current_question_id) if attempt.current_question_id else None;section=await db.get(ExamSection,current.section_id) if current and current.section_id else None;incidents=await db.scalar(select(func.count(ExamIncident.id)).where(ExamIncident.attempt_id==attempt.id,ExamIncident.status.in_([IncidentStatus.OPEN,IncidentStatus.UNDER_REVIEW]))) or 0
        items.append({"attempt_public_id":attempt.public_id,"student":{"public_id":student.public_id,"name":f"{student.first_name} {student.last_name}"},"exam":{"public_id":exam.public_id,"title":exam.title},"status":attempt.status.value,"started_at":attempt.started_at,"attempt_end_at":attempt.server_end_at,"remaining_seconds":remaining,"near_expiry":remaining<=300,"last_activity_at":attempt.last_activity_at,"connection_status":"online" if connected else "disconnected","answered_count":sum(bool(a.selected_option_ids) for a in answers),"total_questions":total,"current_section":section.title if section else "General","warning_event_count":warnings,"open_incident_count":incidents,"device_id":attempt.device_id,"latest_ip_address":attempt.latest_ip_address})
    assigned=await db.scalar(select(func.count(ExamAssignment.id))) or 0;all_attempts=(await db.scalars(select(ExamAttempt))).all();summary={"assigned":assigned,"not_started":max(0,assigned-len({a.assignment_id for a in all_attempts})),"in_progress":sum(a.status in ACTIVE for a in all_attempts),"submitted":sum(a.status in {AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED} for a in all_attempts),"disconnected":sum(item["connection_status"]=="disconnected" for item in items),"near_expiry":sum(item["near_expiry"] for item in items),"warnings":sum(item["warning_event_count"] for item in items)}
    return env(request,"Live attempts retrieved",{"server_time":now,"summary":summary,"items":items})

@router.post("/attempts/process-expired")
async def expire_attempts(request:Request,user:User=Depends(require_roles("exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    count=await process_overdue(db);return env(request,"Overdue attempts processed",{"auto_submitted":count})

@router.post("/attempts/{attempt_public_id}/device-override")
async def device_override(attempt_public_id:str,payload:DeviceOverrideRequest,request:Request,user:User=Depends(require_roles("exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id).with_for_update())
    if not attempt:raise HTTPException(404,"Attempt not found")
    if attempt.status not in ACTIVE:raise HTTPException(409,"Only active attempts can receive a device override")
    old_device=attempt.device_id;attempt.device_id=None;attempt.session_token_hash=None;add_audit(db,"attempt_device_override","exam_attempt",attempt.public_id,user,old_values={"device_id":old_device},new_values={"device_id":None,"reason":payload.reason},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Device binding cleared",{"attempt_public_id":attempt.public_id,"student_must_resume":True})

@router.post("/attempts/{attempt_public_id}/finalize")
async def finalize_paused(attempt_public_id:str,payload:IncidentNoteRequest,request:Request,user:User=Depends(require_roles("exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id).with_for_update())
    if not attempt:raise HTTPException(404,"Attempt not found")
    if attempt.status!=AttemptStatus.PAUSED_BY_SYSTEM:raise HTTPException(409,"Only a system-paused attempt can be finalized")
    attempt.status=AttemptStatus.SUBMITTED;attempt.submitted_at=utcnow();attempt.submission_reason=payload.note;attempt.receipt_number=attempt.receipt_number or f"EX-{utcnow():%Y%m%d}-{attempt.public_id.split('-')[0].upper()}";await add_event(db,attempt,"attempt_submitted",request,{"submission_type":"admin_finalized","reason":payload.note});await db.flush()
    from app.services.evaluation import evaluate_attempt
    evaluation=await evaluate_attempt(db,attempt,"admin_finalized_paused_attempt",user,payload.note);return env(request,"Paused attempt finalized and evaluated",{"attempt_public_id":attempt.public_id,"evaluation_public_id":evaluation.public_id})

@router.get("/attempts/{attempt_public_id}/events")
async def attempt_events(attempt_public_id:str,request:Request,user:User=Depends(require_roles("invigilator","exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id))
    if not attempt:raise HTTPException(404,"Attempt not found")
    events=(await db.scalars(select(AttemptEvent).where(AttemptEvent.attempt_id==attempt.id).order_by(AttemptEvent.event_time.desc()).limit(500))).all();incidents=(await db.scalars(select(ExamIncident).where(ExamIncident.attempt_id==attempt.id).order_by(ExamIncident.created_at.desc()))).all()
    return env(request,"Attempt monitoring history retrieved",{"events":[{"type":e.event_type,"time":e.event_time,"metadata":e.event_metadata,"ip_address":e.ip_address} for e in events],"incidents":[{"public_id":i.public_id,"type":i.incident_type,"severity":i.severity,"description":i.description,"status":i.status.value,"resolution":i.resolution,"created_at":i.created_at} for i in incidents]})

@router.post("/attempts/{attempt_public_id}/incidents")
async def create_incident(attempt_public_id:str,payload:IncidentCreateRequest,request:Request,user:User=Depends(require_roles("invigilator","exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id))
    if not attempt:raise HTTPException(404,"Attempt not found")
    incident=ExamIncident(attempt_id=attempt.id,incident_type=payload.incident_type,severity=payload.severity,description=payload.description,evidence_metadata=payload.evidence_metadata,reported_by=user.id,status=IncidentStatus.OPEN);db.add(incident);await add_event(db,attempt,"incident_created",request,{"incident":incident.public_id,"type":payload.incident_type,"severity":payload.severity});add_audit(db,"incident_created","exam_incident",incident.public_id,user,new_values=payload.model_dump(),ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Incident created",{"incident_public_id":incident.public_id,"status":"open"})

@router.post("/incidents/{incident_public_id}/resolve")
async def resolve_incident(incident_public_id:str,payload:IncidentResolveRequest,request:Request,user:User=Depends(require_roles("exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    incident=await db.scalar(select(ExamIncident).where(ExamIncident.public_id==incident_public_id).with_for_update())
    if not incident:raise HTTPException(404,"Incident not found")
    incident.status=IncidentStatus(payload.status);incident.resolution=payload.resolution;incident.resolved_by=user.id;incident.resolved_at=utcnow();add_audit(db,"incident_resolved","exam_incident",incident.public_id,user,new_values={"status":payload.status,"resolution":payload.resolution},ip_address=meta(request)[0],user_agent=meta(request)[1],request_id=meta(request)[2]);await db.commit();return env(request,"Incident resolved",{"incident_public_id":incident.public_id,"status":incident.status.value})

@router.post("/attempts/{attempt_public_id}/notes")
async def incident_note(attempt_public_id:str,payload:IncidentNoteRequest,request:Request,user:User=Depends(require_roles("invigilator","exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id))
    if not attempt:raise HTTPException(404,"Attempt not found")
    await add_event(db,attempt,"invigilator_note",request,{"note":payload.note,"author":user.public_id});await db.commit();return env(request,"Monitoring note added")

@router.post("/attempts/{attempt_public_id}/flag")
async def flag_attempt(attempt_public_id:str,payload:IncidentNoteRequest,request:Request,user:User=Depends(require_roles("invigilator","exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id))
    if not attempt:raise HTTPException(404,"Attempt not found")
    await add_event(db,attempt,"admin_review_requested",request,{"reason":payload.note,"author":user.public_id});add_audit(db,"attempt_flagged","exam_attempt",attempt.public_id,user,new_values={"reason":payload.note});await db.commit();return env(request,"Attempt flagged for Admin review")

@router.post("/attempts/{attempt_public_id}/announcement")
async def announce(attempt_public_id:str,payload:AnnouncementRequest,request:Request,user:User=Depends(require_roles("invigilator","exam_admin","super_admin")),db:AsyncSession=Depends(get_db)):
    attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id))
    if not attempt:raise HTTPException(404,"Attempt not found")
    await add_event(db,attempt,"admin_announcement",request,{"message":payload.message,"author":user.public_id});await db.commit();return env(request,"Announcement sent")
