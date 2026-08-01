from datetime import timedelta
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models import AttemptEvaluation, AttemptStatus, EvaluationStatus, ExamAssignment, ExamAttempt, ExamIncident, ExamVersion, Question, QuestionStatus, ResultPublication, User
from app.services.attempts import utcnow
router=APIRouter(tags=["dashboards"])
def env(r,d):return{"success":True,"message":"Dashboard retrieved","data":d,"error":None,"request_id":r.state.request_id}
@router.get("/admin/dashboard")
async def admin(request:Request,user:User=Depends(require_roles("super_admin","exam_admin","invigilator","report_viewer")),db:AsyncSession=Depends(get_db)):
    now=utcnow();versions=(await db.scalars(select(ExamVersion))).all();attempts=(await db.scalars(select(ExamAttempt))).all()
    return env(request,{"upcoming_exams":sum(v.available_from>now for v in versions),"active_exams":sum(v.available_from<=now<=v.available_until for v in versions),"students_online":sum(a.last_activity_at and now-a.last_activity_at<=timedelta(seconds=60) for a in attempts),"in_progress_attempts":sum(a.status in {AttemptStatus.IN_PROGRESS,AttemptStatus.PAUSED_BY_SYSTEM} for a in attempts),"pending_question_reviews":await db.scalar(select(func.count(Question.id)).where(Question.status==QuestionStatus.SUBMITTED_FOR_REVIEW)) or 0,"pending_result_publications":await db.scalar(select(func.count(AttemptEvaluation.id)).where(AttemptEvaluation.status==EvaluationStatus.EVALUATED)) or 0,"recent_incidents":await db.scalar(select(func.count(ExamIncident.id)).where(ExamIncident.created_at>=now-timedelta(days=7))) or 0,"usage":{"attempts_30d":sum(a.started_at and a.started_at>=now-timedelta(days=30) for a in attempts)}})
@router.get("/student/dashboard")
async def student(request:Request,user:User=Depends(require_roles("student")),db:AsyncSession=Depends(get_db)):
    now=utcnow();assignments=(await db.scalars(select(ExamAssignment).where(ExamAssignment.student_user_id==user.id))).all();items=[]
    for a in assignments:
        v=await db.get(ExamVersion,a.exam_version_id);items.append((a,v))
    attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.student_user_id==user.id))).all();published=await db.scalar(select(func.count(AttemptEvaluation.id)).join(ExamAttempt,ExamAttempt.id==AttemptEvaluation.attempt_id).where(ExamAttempt.student_user_id==user.id,AttemptEvaluation.status==EvaluationStatus.PUBLISHED)) or 0
    upcoming=[(a,v) for a,v in items if v.available_from>now]
    return env(request,{"next_exam_at":min((v.available_from for _,v in upcoming),default=None),"upcoming_exams":len(upcoming),"active_attempt_public_id":next((a.public_id for a in attempts if a.status==AttemptStatus.IN_PROGRESS),None),"completed_attempts":sum(a.status in {AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED} for a in attempts),"published_results":published,"profile_alerts":[],"help_links":[{"label":"Candidate guidance","href":"/help"}]})
