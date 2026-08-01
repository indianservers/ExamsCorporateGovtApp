from datetime import timedelta
import pytest
import pytest_asyncio
from sqlalchemy import delete, select
from app.database.session import SessionLocal
from app.models import AttemptAnswer, AttemptEvent, AttemptIdempotencyKey, AttemptQuestion, AttemptQuestionOption, AttemptStatus, ExamAssignment, ExamAttempt, ExamVersion, User
from app.services.attempts import utcnow

def auth(token):return{"Authorization":f"Bearer {token}"}
def attempt_headers(tokens,attempt_id,session_token,device="test-device-00000001"):return{**auth(tokens["access_token"]),"X-Attempt-Token":session_token,"X-Device-ID":device}

@pytest_asyncio.fixture(autouse=True)
async def reset_attempt_state():
    async with SessionLocal() as db:
        for model in [AttemptIdempotencyKey,AttemptEvent,AttemptAnswer,AttemptQuestionOption,AttemptQuestion,ExamAttempt]:await db.execute(delete(model))
        version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));version.available_from=utcnow()-timedelta(hours=1);version.available_until=utcnow()+timedelta(hours=2);version.max_attempts=3;version.randomize_questions=True;version.randomize_options=True;version.previous_navigation_allowed=True;version.section_navigation_locked=False;version.clear_answer_allowed=True;version.review_marking_allowed=True;version.single_device_only=True;version.identity_confirmation_required=True
        assignments=(await db.scalars(select(ExamAssignment))).all()
        for item in assignments:item.available_from=None;item.available_until=None;item.max_attempts=None;item.revoked_at=None
        await db.commit()
    yield

async def assignment(client,tokens):
    response=await client.get("/api/v1/student/exams",headers=auth(tokens["access_token"]));assert response.status_code==200,response.text;return response.json()["data"]["items"][0]["assignment_public_id"]

async def start(client,tokens,device="test-device-00000001"):
    aid=await assignment(client,tokens);response=await client.post(f"/api/v1/student/exams/{aid}/start",json={"device_id":device,"instructions_accepted":True,"declaration_accepted":True,"identity_confirmed":True,"request_id":"start-request-0001"},headers=auth(tokens["access_token"]));assert response.status_code==200,response.text;return response.json()["data"]

@pytest.mark.asyncio
async def test_start_before_exam_window(client,student_tokens):
    async with SessionLocal() as db:
        user=await db.scalar(select(User).where(User.email=="student@example.com"));item=await db.scalar(select(ExamAssignment).where(ExamAssignment.student_user_id==user.id));item.available_from=utcnow()+timedelta(hours=1);await db.commit()
    aid=await assignment(client,student_tokens);response=await client.post(f"/api/v1/student/exams/{aid}/start",json={"device_id":"test-device-00000001","instructions_accepted":True,"declaration_accepted":True,"identity_confirmed":True,"request_id":"before-window"},headers=auth(student_tokens["access_token"]));assert response.status_code==409

@pytest.mark.asyncio
async def test_start_after_exam_window(client,student_tokens):
    async with SessionLocal() as db:
        user=await db.scalar(select(User).where(User.email=="student@example.com"));item=await db.scalar(select(ExamAssignment).where(ExamAssignment.student_user_id==user.id));item.available_until=utcnow()-timedelta(seconds=1);await db.commit()
    aid=await assignment(client,student_tokens);response=await client.post(f"/api/v1/student/exams/{aid}/start",json={"device_id":"test-device-00000001","instructions_accepted":True,"declaration_accepted":True,"identity_confirmed":True,"request_id":"after-window"},headers=auth(student_tokens["access_token"]));assert response.status_code==409

@pytest.mark.asyncio
async def test_duplicate_start_resumes_same_attempt(client,student_tokens):
    first=await start(client,student_tokens);second=await start(client,student_tokens);assert first["attempt"]["public_id"]==second["attempt"]["public_id"];assert second["resumed"] is True

@pytest.mark.asyncio
async def test_maximum_attempt_enforcement(client,student_tokens):
    async with SessionLocal() as db:
        version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));version.max_attempts=1;await db.commit()
    data=await start(client,student_tokens);headers=attempt_headers(student_tokens,data["attempt"]["public_id"],data["attempt_session_token"]);submitted=await client.post(f"/api/v1/student/attempts/{data['attempt']['public_id']}/submit",json={"confirmed":True,"request_id":"submit-max-attempt"},headers=headers);assert submitted.status_code==200
    aid=await assignment(client,student_tokens);again=await client.post(f"/api/v1/student/exams/{aid}/start",json={"device_id":"test-device-00000001","instructions_accepted":True,"declaration_accepted":True,"identity_confirmed":True,"request_id":"start-again"},headers=auth(student_tokens["access_token"]));assert again.status_code==409

@pytest.mark.asyncio
async def test_question_and_option_randomization_persist_on_resume(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"];headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]);one=await client.get(f"/api/v1/student/attempts/{attempt_id}",headers=headers);two=await client.get(f"/api/v1/student/attempts/{attempt_id}",headers=headers);assert [x["public_id"] for x in one.json()["data"]["palette"]]==[x["public_id"] for x in two.json()["data"]["palette"]];assert [x["public_id"] for x in one.json()["data"]["current_question"]["options"]]==[x["public_id"] for x in two.json()["data"]["current_question"]["options"]]

@pytest.mark.asyncio
async def test_answer_question_ownership_and_invalid_option(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"];headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]);payload={"selected_option_ids":[],"is_marked_for_review":False,"save_version":0,"request_id":"invalid-question-save"}
    bad_question=await client.put(f"/api/v1/student/attempts/{attempt_id}/questions/not-owned/answer",json=payload,headers=headers);assert bad_question.status_code==400
    payload["selected_option_ids"]=["not-an-attempt-option"];payload["request_id"]="invalid-option-save";bad_option=await client.put(f"/api/v1/student/attempts/{attempt_id}/questions/{data['current_question']['public_id']}/answer",json=payload,headers=headers);assert bad_option.status_code==400

@pytest.mark.asyncio
async def test_save_after_expiry_rejected_and_auto_submitted(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"]
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_id));attempt.server_end_at=utcnow()-timedelta(seconds=1);await db.commit()
    question=data["current_question"];payload={"selected_option_ids":[question["options"][0]["public_id"]],"is_marked_for_review":False,"save_version":0,"request_id":"expired-answer-save"};response=await client.put(f"/api/v1/student/attempts/{attempt_id}/questions/{question['public_id']}/answer",json=payload,headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]));assert response.status_code==409
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_id));assert attempt.status==AttemptStatus.AUTO_SUBMITTED

@pytest.mark.asyncio
async def test_answer_autosave_idempotency_and_refresh_recovery(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"];question=data["current_question"];selected=[question["options"][0]["public_id"]];payload={"selected_option_ids":selected,"is_marked_for_review":True,"save_version":0,"request_id":"same-save-request"};headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]);first=await client.put(f"/api/v1/student/attempts/{attempt_id}/questions/{question['public_id']}/answer",json=payload,headers=headers);second=await client.put(f"/api/v1/student/attempts/{attempt_id}/questions/{question['public_id']}/answer",json=payload,headers=headers);assert first.status_code==second.status_code==200;assert first.json()["data"]["acknowledgement"]["save_version"]==second.json()["data"]["acknowledgement"]["save_version"]
    resumed=await client.get(f"/api/v1/student/attempts/{attempt_id}",headers=headers);assert resumed.json()["data"]["current_question"]["selected_option_ids"]==selected;assert resumed.json()["data"]["current_question"]["is_marked_for_review"] is True

@pytest.mark.asyncio
async def test_manual_and_duplicate_submission_return_same_receipt(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"];headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]);payload={"confirmed":True,"request_id":"manual-submit-request"};first=await client.post(f"/api/v1/student/attempts/{attempt_id}/submit",json=payload,headers=headers);second=await client.post(f"/api/v1/student/attempts/{attempt_id}/submit",json=payload,headers=headers);assert first.status_code==second.status_code==200;assert first.json()["data"]["receipt_number"]==second.json()["data"]["receipt_number"];assert first.json()["data"]["submission_type"]=="manual"

@pytest.mark.asyncio
async def test_automatic_submission_on_resume(client,student_tokens):
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"]
    async with SessionLocal() as db:
        attempt=await db.scalar(select(ExamAttempt).where(ExamAttempt.public_id==attempt_id));attempt.server_end_at=utcnow()-timedelta(seconds=1);await db.commit()
    response=await client.get(f"/api/v1/student/attempts/{attempt_id}",headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]));assert response.status_code==200;assert response.json()["data"]["attempt"]["status"]=="auto_submitted";assert response.json()["data"]["timer"]["remaining_seconds"]==0

@pytest.mark.asyncio
async def test_one_device_restriction(client,student_tokens):
    await start(client,student_tokens,"test-device-00000001");aid=await assignment(client,student_tokens);response=await client.post(f"/api/v1/student/exams/{aid}/start",json={"device_id":"second-device-000002","instructions_accepted":True,"declaration_accepted":True,"identity_confirmed":True,"request_id":"second-device-start"},headers=auth(student_tokens["access_token"]));assert response.status_code==409

@pytest.mark.asyncio
async def test_student_cannot_access_another_students_attempt(client,student_tokens,second_student_tokens):
    other=await start(client,second_student_tokens,"second-student-device");response=await client.get(f"/api/v1/student/attempts/{other['attempt']['public_id']}",headers={**auth(student_tokens["access_token"]),"X-Attempt-Token":other["attempt_session_token"],"X-Device-ID":"second-student-device"});assert response.status_code==403

@pytest.mark.asyncio
async def test_no_answer_key_leakage_during_attempt(client,student_tokens):
    data=await start(client,student_tokens);serialized=str(data).lower();assert "is_correct" not in serialized;assert "correct_answer" not in serialized;assert "explanation" not in serialized;assert "internal_notes" not in serialized;assert "review_actions" not in serialized

@pytest.mark.asyncio
async def test_previous_navigation_policy_enforced(client,student_tokens):
    async with SessionLocal() as db:
        version=await db.scalar(select(ExamVersion).where(ExamVersion.version_number==1));version.previous_navigation_allowed=False;await db.commit()
    data=await start(client,student_tokens);attempt_id=data["attempt"]["public_id"];headers=attempt_headers(student_tokens,attempt_id,data["attempt_session_token"]);first=data["palette"][0]["public_id"];second=data["palette"][1]["public_id"];assert (await client.post(f"/api/v1/student/attempts/{attempt_id}/navigate",json={"attempt_question_public_id":second},headers=headers)).status_code==200;back=await client.post(f"/api/v1/student/attempts/{attempt_id}/navigate",json={"attempt_question_public_id":first},headers=headers);assert back.status_code==409

@pytest.mark.asyncio
async def test_authorized_admin_can_monitor_live_attempt(client,student_tokens,admin_tokens):
    data=await start(client,student_tokens);response=await client.get("/api/v1/admin/live-attempts",headers=auth(admin_tokens["access_token"]));assert response.status_code==200;assert any(x["attempt_public_id"]==data["attempt"]["public_id"] for x in response.json()["data"]["items"])
