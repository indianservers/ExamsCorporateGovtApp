import io
from PIL import Image
import pytest

def auth(token):return {"Authorization":f"Bearer {token}"}

@pytest.fixture
async def question_meta(client,setter_tokens):
    response=await client.get("/api/v1/question-bank/meta",headers=auth(setter_tokens["access_token"]));assert response.status_code==200
    return response.json()["data"]

def base_question(meta,qtype="single_correct"):
    return {"question_type":qtype,"question_text":"Which value correctly completes this test question?","subject_public_id":meta["subjects"][0]["public_id"],"difficulty_level":"medium","marks":"2","negative_marks":"0.5","options":[{"option_text":"First answer","internal_sequence":1,"is_correct":True},{"option_text":"Second answer","internal_sequence":2,"is_correct":False}],"explanation":"The first answer is correct.","tags":["phase-three","validation"],"source_reference":"Internal test","internal_notes":"Automated test","language":"en"}

async def create_and_approve(client,setter_tokens,reviewer_tokens,meta):
    created=await client.post("/api/v1/questions",json=base_question(meta),headers=auth(setter_tokens["access_token"]));assert created.status_code==201,created.text;pid=created.json()["data"]["public_id"]
    assert (await client.post(f"/api/v1/questions/{pid}/submit",headers=auth(setter_tokens["access_token"]))).status_code==200
    approved=await client.post(f"/api/v1/questions/{pid}/review",json={"action":"approve","comments":"Meets the review standard"},headers=auth(reviewer_tokens["access_token"]));assert approved.status_code==200,approved.text
    return pid

@pytest.mark.asyncio
async def test_single_answer_validation(client,setter_tokens,question_meta):
    payload=base_question(question_meta);payload["options"][1]["is_correct"]=True
    response=await client.post("/api/v1/questions",json=payload,headers=auth(setter_tokens["access_token"]));assert response.status_code==422

@pytest.mark.asyncio
async def test_multiple_answer_validation(client,setter_tokens,question_meta):
    payload=base_question(question_meta,"multiple_correct")
    response=await client.post("/api/v1/questions",json=payload,headers=auth(setter_tokens["access_token"]));assert response.status_code==422
    payload["options"][1]["is_correct"]=True;payload["allow_partial_marks"]=True
    assert (await client.post("/api/v1/questions",json=payload,headers=auth(setter_tokens["access_token"]))).status_code==201

@pytest.mark.asyncio
async def test_true_false_validation_and_automatic_options(client,setter_tokens,question_meta):
    payload=base_question(question_meta,"true_false");payload["options"]=[];payload["true_false_answer"]=True
    response=await client.post("/api/v1/questions",json=payload,headers=auth(setter_tokens["access_token"]));assert response.status_code==201
    options=response.json()["data"]["options"];assert [x["option_text"] for x in options]==["True","False"];assert sum(x["is_correct"] for x in options)==1
    payload["true_false_answer"]=None;assert (await client.post("/api/v1/questions",json=payload,headers=auth(setter_tokens["access_token"]))).status_code==422

@pytest.mark.asyncio
async def test_question_review_workflow(client,setter_tokens,reviewer_tokens,question_meta):
    pid=await create_and_approve(client,setter_tokens,reviewer_tokens,question_meta);detail=await client.get(f"/api/v1/questions/{pid}",headers=auth(setter_tokens["access_token"]));assert detail.json()["data"]["status"]=="approved";assert detail.json()["data"]["review_actions"][0]["action"]=="approved"

@pytest.mark.asyncio
async def test_self_approval_prevention(client,admin_tokens,question_meta):
    created=await client.post("/api/v1/questions",json=base_question(question_meta),headers=auth(admin_tokens["access_token"]));pid=created.json()["data"]["public_id"];await client.post(f"/api/v1/questions/{pid}/submit",headers=auth(admin_tokens["access_token"]));response=await client.post(f"/api/v1/questions/{pid}/review",json={"action":"approve","comments":"self"},headers=auth(admin_tokens["access_token"]));assert response.status_code==400

@pytest.mark.asyncio
async def test_super_admin_self_review_requires_and_audits_override(client,admin_tokens,question_meta):
    created=await client.post("/api/v1/questions",json=base_question(question_meta),headers=auth(admin_tokens["access_token"]));pid=created.json()["data"]["public_id"];await client.post(f"/api/v1/questions/{pid}/submit",headers=auth(admin_tokens["access_token"]))
    approved=await client.post(f"/api/v1/questions/{pid}/review",json={"action":"approve","comments":"Emergency approval","override_reason":"Independent reviewer unavailable during controlled release"},headers=auth(admin_tokens["access_token"]));assert approved.status_code==200
    audits=await client.get("/api/v1/audit-logs",params={"action":"question_review_approved"},headers=auth(admin_tokens["access_token"]));assert audits.status_code==200;event=next(x for x in audits.json()["data"]["items"] if x["entity_id"]==pid);assert event["new_values"]["override_reason"]

@pytest.mark.asyncio
async def test_approved_question_versioning(client,setter_tokens,reviewer_tokens,question_meta):
    pid=await create_and_approve(client,setter_tokens,reviewer_tokens,question_meta);payload=base_question(question_meta);payload["question_text"]="Revised approved question content";payload["change_reason"]="Clarified wording"
    updated=await client.put(f"/api/v1/questions/{pid}",json=payload,headers=auth(setter_tokens["access_token"]));assert updated.status_code==200,updated.text;data=updated.json()["data"];assert data["status"]=="draft";assert data["version_number"]==2;assert len(data["versions"])==2

@pytest.mark.asyncio
async def test_option_changes_are_audited(client,setter_tokens,admin_tokens,question_meta):
    created=await client.post("/api/v1/questions",json=base_question(question_meta),headers=auth(setter_tokens["access_token"]));pid=created.json()["data"]["public_id"];payload=base_question(question_meta);payload["options"][1]["option_text"]="Revised second answer";payload["change_reason"]="Corrected answer wording"
    assert (await client.put(f"/api/v1/questions/{pid}",json=payload,headers=auth(setter_tokens["access_token"]))).status_code==200
    audits=await client.get("/api/v1/audit-logs",params={"action":"question_options_changed"},headers=auth(admin_tokens["access_token"]));assert audits.status_code==200;assert any(x["entity_id"]==pid for x in audits.json()["data"]["items"])

@pytest.mark.asyncio
async def test_setter_bulk_archive_cannot_archive_approved_question(client,setter_tokens,reviewer_tokens,question_meta):
    pid=await create_and_approve(client,setter_tokens,reviewer_tokens,question_meta);response=await client.post("/api/v1/questions/bulk-action",json={"question_public_ids":[pid],"action":"archive","reason":"Attempt approved archive"},headers=auth(setter_tokens["access_token"]));assert response.status_code==200;assert response.json()["data"]["changed"]==0
    detail=await client.get(f"/api/v1/questions/{pid}",headers=auth(setter_tokens["access_token"]));assert detail.json()["data"]["status"]=="approved"

@pytest.mark.asyncio
async def test_bulk_import_and_invalid_rows(client,setter_tokens,question_meta):
    code=question_meta["subjects"][0]["code"];text="question_type,question_text,option_a,option_b,option_c,option_d,option_e,correct_answers,subject_code,topic_code,difficulty,marks,negative_marks,explanation,tags\n"+f"single_correct,Imported valid question,One,Two,,,,A,{code},,easy,1,0,Explanation,imported\n"+f"multiple_correct,Invalid multiple question,One,Two,,,,A,{code},,medium,2,0,,invalid\n"
    validated=await client.post("/api/v1/question-imports/validate",files={"file":("questions.csv",text,"text/csv")},headers=auth(setter_tokens["access_token"]));assert validated.status_code==200,validated.text;data=validated.json()["data"];assert data["valid_rows"]==1;assert data["invalid_rows"]==1
    confirmed=await client.post(f"/api/v1/question-imports/{data['job_public_id']}/confirm",headers=auth(setter_tokens["access_token"]));assert confirmed.status_code==200;assert confirmed.json()["data"]["imported"]==1;assert confirmed.json()["data"]["status"]=="draft"

@pytest.mark.asyncio
async def test_true_false_import_rejects_non_boolean_answer(client,setter_tokens,question_meta):
    code=question_meta["subjects"][0]["code"];text="question_type,question_text,option_a,option_b,option_c,option_d,option_e,correct_answers,subject_code,topic_code,difficulty,marks,negative_marks,explanation,tags\n"+f"true_false,Imported Boolean question,,,,,,MAYBE,{code},,easy,1,0,,boolean\n"
    response=await client.post("/api/v1/question-imports/validate",files={"file":("questions.csv",text,"text/csv")},headers=auth(setter_tokens["access_token"]));assert response.status_code==200;data=response.json()["data"];assert data["valid_rows"]==0;assert data["invalid_rows"]==1

@pytest.mark.asyncio
async def test_media_file_validation_and_upload(client,setter_tokens):
    invalid=await client.post("/api/v1/media/images",files={"file":("fake.png",b"not an image","image/png")},headers=auth(setter_tokens["access_token"]));assert invalid.status_code==400
    buf=io.BytesIO();Image.new("RGB",(20,20),(20,100,180)).save(buf,format="PNG");valid=await client.post("/api/v1/media/images",files={"file":("question.png",buf.getvalue(),"image/png")},headers=auth(setter_tokens["access_token"]));assert valid.status_code==201,valid.text;assert valid.json()["data"]["url"].endswith(".png")

@pytest.mark.asyncio
async def test_student_serializer_never_leaks_answers(client,setter_tokens,reviewer_tokens,student_tokens,question_meta):
    pid=await create_and_approve(client,setter_tokens,reviewer_tokens,question_meta);response=await client.get(f"/api/v1/student/questions/{pid}/preview",headers=auth(student_tokens["access_token"]));assert response.status_code==200;body=response.json();serialized=str(body).lower();assert "is_correct" not in serialized;assert "correct_answer" not in serialized;assert "explanation" not in serialized;assert "internal_notes" not in serialized

@pytest.mark.asyncio
async def test_unauthorized_question_access(client,student_tokens):
    response=await client.get("/api/v1/questions",headers=auth(student_tokens["access_token"]));assert response.status_code==403
