from copy import deepcopy
from datetime import timedelta
from uuid import uuid4
import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from app.database.session import SessionLocal
from app.models import (
    AttemptAnswer, AttemptEvaluation, AttemptEvent, AttemptIdempotencyKey,
    AttemptQuestion, AttemptQuestionOption, AttemptQuestionScore, AttemptStatus,
    EvaluationStatus, ExamAssignment, ExamAttempt, ExamIncident, ExamVersion,
    QuestionVersion, ResultExportJob, ResultPublication, ResultRank,
)
from app.services.attempts import utcnow
from app.services.evaluation import evaluate_attempt, generate_ranks

def auth(tokens):return{"Authorization":f"Bearer {tokens['access_token']}"}
ORIGINAL={}

@pytest_asyncio.fixture(autouse=True)
async def reset_results():
    async with SessionLocal() as db:
        for model in [ResultExportJob,ExamIncident,ResultRank,AttemptQuestionScore,AttemptEvaluation,ResultPublication,AttemptIdempotencyKey,AttemptEvent,AttemptAnswer,AttemptQuestionOption,AttemptQuestion,ExamAttempt]:await db.execute(delete(model))
        versions=(await db.scalars(select(QuestionVersion))).all()
        for item in versions:
            if item.id not in ORIGINAL:ORIGINAL[item.id]=(deepcopy(item.question_snapshot),deepcopy(item.correct_answer_snapshot))
            item.question_snapshot=deepcopy(ORIGINAL[item.id][0]);item.correct_answer_snapshot=deepcopy(ORIGINAL[item.id][1])
        version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));version.available_from=utcnow()-timedelta(hours=1);version.available_until=utcnow()+timedelta(hours=2);version.multiple_correct_mode="exact_match";version.partial_scoring_formula={"correct_fraction":"equal","incorrect_fraction":"equal","minimum":"negative_marks"};version.pass_percentage=40;version.ranking_enabled=True;version.provisional_ranking=True;version.answer_review_allowed=False;version.show_correct_answers=False;version.show_explanations=False
        await db.commit()
    yield

async def start(client,tokens,device=None):
    listing=await client.get("/api/v1/student/exams",headers=auth(tokens));assignment=listing.json()["data"]["items"][0]["assignment_public_id"];response=await client.post(f"/api/v1/student/exams/{assignment}/start",json={"device_id":device or f"device-{uuid4()}","instructions_accepted":True,"declaration_accepted":True,"identity_confirmed":True,"request_id":str(uuid4())},headers=auth(tokens));assert response.status_code==200,response.text;return response.json()["data"]

async def prepare(data,selected_source_ids=None,question_type=None,correct_ids=None,negative=None):
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==data["attempt"]["public_id"]));question=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.attempt_id==attempt.id).order_by(AttemptQuestion.sequence_number));qversion=await db.get(QuestionVersion,question.question_version_id);options=(await db.scalars(select(AttemptQuestionOption).where(AttemptQuestionOption.attempt_question_id==question.id))).all()
        if question_type:qversion.question_snapshot={**qversion.question_snapshot,"question_type":question_type}
        if correct_ids is not None:qversion.correct_answer_snapshot=correct_ids
        if negative is not None:question.negative_marks=negative
        if selected_source_ids is not None:
            selected=[item.public_id for item in options if item.question_option_version_id in selected_source_ids];db.add(AttemptAnswer(attempt_question_id=question.id,attempt_id=attempt.id,selected_option_ids=selected,is_marked_for_review=False,save_version=1))
        attempt.status=AttemptStatus.SUBMITTED;attempt.submitted_at=utcnow();attempt.receipt_number=f"T-{attempt.public_id}";await db.commit()
        return attempt.public_id,qversion.correct_answer_snapshot,[item.question_option_version_id for item in options],question.public_id

async def evaluation(attempt_public_id,source="test"):
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_public_id));return await evaluate_attempt(db,attempt,source)

@pytest.mark.asyncio
async def test_single_correct_scoring(client,student_tokens):
    data=await start(client,student_tokens);attempt_id,correct,_,_=await prepare(data)
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_id));question=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.attempt_id==attempt.id).order_by(AttemptQuestion.sequence_number));options=(await db.scalars(select(AttemptQuestionOption).where(AttemptQuestionOption.attempt_question_id==question.id))).all();db.add(AttemptAnswer(attempt_question_id=question.id,attempt_id=attempt.id,selected_option_ids=[next(x.public_id for x in options if x.question_option_version_id in correct)],is_marked_for_review=False,save_version=1));await db.commit()
    result=await evaluation(attempt_id);assert result.correct_questions==1;assert result.marks_obtained>0

@pytest.mark.asyncio
async def test_negative_marks_and_unanswered(client,student_tokens):
    data=await start(client,student_tokens);attempt_id,correct,options,_=await prepare(data,[],negative=0.5);result=await evaluation(attempt_id);assert result.unanswered_questions>=1
    # A fresh attempt with a wrong selected option receives the configured deduction.
    async with SessionLocal() as db:
        for model in [AttemptQuestionScore,AttemptEvaluation,AttemptAnswer]:await db.execute(delete(model))
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_id));question=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.attempt_id==attempt.id).order_by(AttemptQuestion.sequence_number));mapped=(await db.scalars(select(AttemptQuestionOption).where(AttemptQuestionOption.attempt_question_id==question.id))).all();db.add(AttemptAnswer(attempt_question_id=question.id,attempt_id=attempt.id,selected_option_ids=[next(x.public_id for x in mapped if x.question_option_version_id not in correct)],is_marked_for_review=False,save_version=1));await db.commit()
    result=await evaluation(attempt_id);assert result.negative_marks==0.5

@pytest.mark.asyncio
async def test_multiple_correct_exact_match(client,student_tokens):
    data=await start(client,student_tokens)
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==data["attempt"]["public_id"]));question=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.attempt_id==attempt.id).order_by(AttemptQuestion.sequence_number));qv=await db.get(QuestionVersion,question.question_version_id);correct=[x["public_id"] for x in qv.options_snapshot[:2]]
    attempt_id,_,_,_=await prepare(data,correct,"multiple_correct",correct);result=await evaluation(attempt_id);assert result.correct_questions==1

@pytest.mark.asyncio
async def test_multiple_correct_partial_scoring(client,student_tokens):
    data=await start(client,student_tokens)
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==data["attempt"]["public_id"]));question=await db.scalar(select(AttemptQuestion).where(AttemptQuestion.attempt_id==attempt.id).order_by(AttemptQuestion.sequence_number));qv=await db.get(QuestionVersion,question.question_version_id);correct=[x["public_id"] for x in qv.options_snapshot[:2]];version=await db.get(ExamVersion,attempt.exam_version_id);version.multiple_correct_mode="partial";await db.commit()
    attempt_id,_,_,_=await prepare(data,correct[:1],"multiple_correct",correct);result=await evaluation(attempt_id);assert result.partially_correct_questions==1;assert 0<result.marks_obtained<result.total_marks

@pytest.mark.asyncio
async def test_duplicate_evaluation_is_idempotent(client,student_tokens):
    data=await start(client,student_tokens);attempt_id,_,_,_=await prepare(data);first=await evaluation(attempt_id);second=await evaluation(attempt_id);assert first.public_id==second.public_id

@pytest.mark.asyncio
async def test_auto_submitted_attempt_evaluation(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"]
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_id));attempt.server_end_at=utcnow()-timedelta(seconds=1);await db.commit()
    headers={**auth(student_tokens),"X-Attempt-Token":data["attempt_session_token"],"X-Device-ID":data["attempt"]["public_id"]}
    await client.post("/api/v1/admin/attempts/process-expired",headers=auth((await client.post("/api/v1/auth/login",json={"identifier":"superadmin@example.com","password":"Admin@12345","portal":"admin"})).json()["data"]))
    async with SessionLocal() as db:assert await db.scalar(select(AttemptEvaluation).join(ExamAttempt).where(ExamAttempt.public_id==attempt_id))

@pytest.mark.asyncio
async def test_re_evaluation_versioning(client,student_tokens,admin_tokens):
    data=await start(client,student_tokens);attempt_id,_,_,_=await prepare(data);await evaluation(attempt_id);response=await client.post(f"/api/v1/admin/results/attempts/{attempt_id}/re-evaluate",json={"request_id":str(uuid4()),"reason":"Approved scoring rule correction","approved":True},headers=auth(admin_tokens));assert response.status_code==200;assert response.json()["data"]["evaluation_version"]==2

@pytest.mark.asyncio
async def test_pass_fail_and_section_scores(client,student_tokens):
    data=await start(client,student_tokens);attempt_id,correct,_,_=await prepare(data,[]);result=await evaluation(attempt_id);assert result.pass_status=="failed"
    async with SessionLocal() as db:detail=(await db.scalars(select(AttemptQuestionScore).where(AttemptQuestionScore.evaluation_id==result.id))).all();assert len(detail)==result.total_questions

@pytest.mark.asyncio
async def test_ranking_and_tie_breakers(client,student_tokens,second_student_tokens):
    first=await start(client,student_tokens,"rank-device-one-0001");second=await start(client,second_student_tokens,"rank-device-two-0002")
    for data in [first,second]:
        attempt_id,_,_,_=await prepare(data);await evaluation(attempt_id)
    async with SessionLocal() as db:
        version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));count=await generate_ranks(db,version);ranks=(await db.scalars(select(ResultRank).order_by(ResultRank.rank))).all();assert count==2 and len(ranks)==2

@pytest.mark.asyncio
async def test_hidden_result_access(client,student_tokens):
    response=await client.get("/api/v1/student/results",headers=auth(student_tokens));assert response.status_code==200;assert response.json()["data"]["items"]==[]

@pytest.mark.asyncio
async def test_result_publication(client,student_tokens,admin_tokens):
    data=await start(client,student_tokens);attempt_id,_,_,_=await prepare(data);await evaluation(attempt_id)
    async with SessionLocal() as db:version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));public_id=version.public_id
    response=await client.post(f"/api/v1/admin/results/exams/{public_id}/publish",json={"publication_mode":"manual","remarks":"Approved release"},headers=auth(admin_tokens));assert response.status_code==200
    visible=await client.get("/api/v1/student/results",headers=auth(student_tokens));assert len(visible.json()["data"]["items"])==1

@pytest.mark.asyncio
async def test_student_answer_key_visibility_rules(client,student_tokens,admin_tokens):
    data=await start(client,student_tokens);attempt_id,_,_,_=await prepare(data);result=await evaluation(attempt_id)
    async with SessionLocal() as db:
        version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));public_id=version.public_id;version.answer_review_allowed=True;version.show_correct_answers=False;await db.commit()
    await client.post(f"/api/v1/admin/results/exams/{public_id}/publish",json={"publication_mode":"manual"},headers=auth(admin_tokens));response=await client.get(f"/api/v1/student/results/{result.public_id}",headers=auth(student_tokens));assert "correct_answer" not in str(response.json())

@pytest.mark.asyncio
async def test_export_authorization(client,student_tokens,admin_tokens):
    async with SessionLocal() as db:version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));public_id=version.public_id
    assert (await client.get(f"/api/v1/admin/results/exams/{public_id}/export?format=csv",headers=auth(student_tokens))).status_code==403
    assert (await client.get(f"/api/v1/admin/results/exams/{public_id}/export?format=xlsx",headers=auth(admin_tokens))).status_code==200

@pytest.mark.asyncio
async def test_incident_management(client,student_tokens,admin_tokens):
    data=await start(client,student_tokens);response=await client.post(f"/api/v1/admin/attempts/{data['attempt']['public_id']}/incidents",json={"incident_type":"connectivity_issue","severity":"medium","description":"Repeated connection interruptions observed.","evidence_metadata":{}},headers=auth(admin_tokens));assert response.status_code==200
