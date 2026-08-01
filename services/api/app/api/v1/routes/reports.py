from collections import defaultdict
from statistics import median, pstdev
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import require_roles
from app.database.session import get_db
from app.models import AttemptEvaluation, AttemptEvent, AttemptQuestion, AttemptQuestionScore, AttemptStatus, Exam, ExamAssignment, ExamAttempt, ExamIncident, ExamVersion, QuestionVersion, StudentGroup, StudentGroupMember, StudentProfile, User

router=APIRouter(prefix="/admin/reports",tags=["advanced reporting"])
def env(request,message,data):return{"success":True,"message":message,"data":data,"error":None,"request_id":request.state.request_id}
ROLES=("super_admin","exam_admin","report_viewer")
async def latest(db,attempt_id):return await db.scalar(select(AttemptEvaluation).where(AttemptEvaluation.attempt_id==attempt_id).order_by(AttemptEvaluation.evaluation_version.desc()))

@router.get("/participation")
async def participation(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    versions=(await db.scalars(select(ExamVersion))).all();items=[]
    for version in versions:
        exam=await db.get(Exam,version.exam_id);assigned=await db.scalar(select(func.count(ExamAssignment.id)).where(ExamAssignment.exam_version_id==version.id)) or 0;attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.exam_version_id==version.id))).all();started=len({a.assignment_id for a in attempts});submitted=sum(a.status in {AttemptStatus.SUBMITTED,AttemptStatus.AUTO_SUBMITTED} for a in attempts)
        items.append({"exam":exam.title,"code":exam.code,"assigned":assigned,"started":started,"not_started":max(0,assigned-started),"submitted":submitted,"auto_submitted":sum(a.status==AttemptStatus.AUTO_SUBMITTED for a in attempts),"absent":max(0,assigned-started),"cancelled":sum(a.status==AttemptStatus.CANCELLED for a in attempts),"completion_percentage":round(submitted/assigned*100,2) if assigned else 0})
    return env(request,"Participation report generated",{"items":items})

@router.get("/students")
async def students(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    profiles=(await db.scalars(select(StudentProfile))).all();items=[]
    for profile in profiles:
        student=await db.get(User,profile.user_id);assigned=await db.scalar(select(func.count(ExamAssignment.id)).where(ExamAssignment.student_user_id==student.id)) or 0;attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.student_user_id==student.id))).all();evaluations=[await latest(db,a.id) for a in attempts];evaluations=[e for e in evaluations if e];scores=[float(e.percentage) for e in evaluations]
        items.append({"student":f"{student.first_name} {student.last_name}","student_code":profile.student_code,"institution":profile.institution_name,"department":profile.department,"exams_assigned":assigned,"exams_attempted":len(attempts),"average_score":round(sum(scores)/len(scores),2) if scores else 0,"highest_score":max(scores) if scores else 0,"lowest_score":min(scores) if scores else 0,"pass_rate":round(sum(e.pass_status=="passed" for e in evaluations)/len(evaluations)*100,2) if evaluations else 0})
    return env(request,"Student performance report generated",{"items":items})

@router.get("/exams")
async def exams(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    versions=(await db.scalars(select(ExamVersion))).all();items=[]
    for version in versions:
        exam=await db.get(Exam,version.exam_id);evaluations=(await db.scalars(select(AttemptEvaluation).join(ExamAttempt,ExamAttempt.id==AttemptEvaluation.attempt_id).where(ExamAttempt.exam_version_id==version.id))).all();latest_map={}
        for e in evaluations:
            if e.attempt_id not in latest_map or e.evaluation_version>latest_map[e.attempt_id].evaluation_version:latest_map[e.attempt_id]=e
        scores=[float(e.percentage) for e in latest_map.values()];times=[]
        for attempt_id in latest_map:
            a=await db.get(ExamAttempt,attempt_id)
            if a.started_at and a.submitted_at:times.append(int((a.submitted_at-a.started_at).total_seconds()))
        items.append({"exam":exam.title,"code":exam.code,"average":round(sum(scores)/len(scores),2) if scores else 0,"median":round(median(scores),2) if scores else 0,"standard_deviation":round(pstdev(scores),2) if len(scores)>1 else 0,"highest":max(scores) if scores else 0,"lowest":min(scores) if scores else 0,"pass_percentage":round(sum(e.pass_status=="passed" for e in latest_map.values())/len(latest_map)*100,2) if latest_map else 0,"score_distribution":[sum(start<=x<start+10 for x in scores) for start in range(0,100,10)],"completion_time_distribution":{"under_15m":sum(x<900 for x in times),"15_to_30m":sum(900<=x<1800 for x in times),"over_30m":sum(x>=1800 for x in times)}})
    return env(request,"Exam performance report generated",{"items":items})

@router.get("/questions")
async def questions(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    versions=(await db.scalars(select(QuestionVersion))).all();items=[]
    for qv in versions:
        questions=(await db.scalars(select(AttemptQuestion).where(AttemptQuestion.question_version_id==qv.id))).all();scores=[]
        for question in questions:scores.extend((await db.scalars(select(AttemptQuestionScore).where(AttemptQuestionScore.attempt_question_id==question.id))).all())
        presented=len(questions);answered=sum(s.answer_status.value!="unanswered" for s in scores);correct=sum(s.answer_status.value=="correct" for s in scores);rate=round(correct/presented*100,2) if presented else 0
        items.append({"question":qv.question_snapshot.get("question_text"),"difficulty":qv.question_snapshot.get("difficulty_level"),"presented":presented,"answered":answered,"correct":correct,"incorrect":sum(s.answer_status.value=="incorrect" for s in scores),"unanswered":presented-answered,"correct_response_percentage":rate,"average_time_seconds":None,"discrimination_indicator":None,"possible_bad_question":presented>=5 and (rate<20 or rate>95)})
    return env(request,"Question analysis report generated",{"items":items,"notice":"Security and quality flags are indicators only; answer keys are never changed automatically."})

@router.get("/security")
async def security(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    kinds=["full_screen_exited","tab_hidden","network_disconnected","invalid_answer_request","admin_review_requested"];counts={kind:await db.scalar(select(func.count(AttemptEvent.id)).where(AttemptEvent.event_type==kind)) or 0 for kind in kinds};counts["incidents"]=await db.scalar(select(func.count(ExamIncident.id))) or 0;return env(request,"Security-event report generated",{"indicators":counts,"notice":"These events are indicators, not conclusive proof of misconduct."})

@router.get("/subjects-topics")
async def subjects_topics(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    buckets=defaultdict(lambda:{"marks":0.0,"maximum":0.0,"correct":0,"attempted":0,"presented":0})
    scores=(await db.scalars(select(AttemptQuestionScore))).all()
    for score in scores:
        question=await db.get(AttemptQuestion,score.attempt_question_id);version=await db.get(QuestionVersion,question.question_version_id);snapshot=version.question_snapshot or {}
        for dimension,key in [("subject",snapshot.get("subject_id")),("topic",snapshot.get("topic_id"))]:
            label=str(key or "unclassified");bucket=buckets[(dimension,label)];bucket["marks"]+=float(score.marks_awarded);bucket["maximum"]+=float(score.maximum_marks);bucket["correct"]+=score.answer_status.value=="correct";bucket["attempted"]+=score.answer_status.value!="unanswered";bucket["presented"]+=1
    items=[{"dimension":dimension,"reference":label,"average_score":round(v["marks"]/v["presented"],2) if v["presented"] else 0,"accuracy":round(v["correct"]/v["attempted"]*100,2) if v["attempted"] else 0,"attempt_rate":round(v["attempted"]/v["presented"]*100,2) if v["presented"] else 0} for (dimension,label),v in buckets.items()]
    return env(request,"Subject and topic report generated",{"items":items})

@router.get("/groups")
async def groups(request:Request,user:User=Depends(require_roles(*ROLES)),db:AsyncSession=Depends(get_db)):
    groups=(await db.scalars(select(StudentGroup))).all();items=[]
    for group in groups:
        members=(await db.scalars(select(StudentGroupMember).where(StudentGroupMember.group_id==group.id))).all();scores=[]
        for member in members:
            attempts=(await db.scalars(select(ExamAttempt).where(ExamAttempt.student_user_id==member.student_user_id))).all()
            for attempt in attempts:
                evaluation=await latest(db,attempt.id)
                if evaluation:scores.append(float(evaluation.percentage))
        items.append({"group":group.name,"code":group.code,"students":len(members),"average_score":round(sum(scores)/len(scores),2) if scores else 0,"evaluated_attempts":len(scores)})
    return env(request,"Group comparison report generated",{"items":items})
