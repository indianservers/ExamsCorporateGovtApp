from uuid import uuid4
import pytest
from app.services.email import DevelopmentEmailService

def auth(token): return {"Authorization": f"Bearer {token}"}

@pytest.fixture
def student_payload():
    suffix=uuid4().hex[:8]
    return {"first_name":"Phase","last_name":"Student","email":f"phase-{suffix}@example.com","phone_number":None,"username":f"phase{suffix}","student_code":f"P2-{suffix}","registration_number":f"REG-{suffix}","institution_name":"Test Institute","department":"Testing","initial_password":"Valid!Password123","generate_password":False,"status":"active"}

@pytest.fixture
async def created_student(client,admin_tokens,student_payload):
    response=await client.post("/api/v1/students",json=student_payload,headers=auth(admin_tokens["access_token"]));assert response.status_code==201,response.text
    return {"payload":student_payload,"student":response.json()["data"]["student"]}

@pytest.mark.asyncio
async def test_create_and_duplicate_student(client,admin_tokens,student_payload):
    first=await client.post("/api/v1/students",json=student_payload,headers=auth(admin_tokens["access_token"]));assert first.status_code==201
    duplicate=await client.post("/api/v1/students",json=student_payload,headers=auth(admin_tokens["access_token"]));assert duplicate.status_code==409

@pytest.mark.asyncio
async def test_login_lockout(client,created_student):
    p=created_student["payload"]
    for _ in range(5):
        response=await client.post("/api/v1/auth/login",json={"identifier":p["username"],"password":"Wrong!Password123","portal":"student"})
    assert response.status_code==401
    correct=await client.post("/api/v1/auth/login",json={"identifier":p["username"],"password":p["initial_password"],"portal":"student"});assert correct.status_code==401

@pytest.mark.asyncio
async def test_refresh_rotation_and_reuse_detection(client,created_student):
    p=created_student["payload"];login=await client.post("/api/v1/auth/login",json={"identifier":p["student_code"],"password":p["initial_password"],"portal":"student","device_id":"test-device"});assert login.status_code==200
    original=login.json()["data"]["refresh_token"];rotated=await client.post("/api/v1/auth/refresh",json={"refresh_token":original});assert rotated.status_code==200
    replacement=rotated.json()["data"]["refresh_token"];reuse=await client.post("/api/v1/auth/refresh",json={"refresh_token":original});assert reuse.status_code==401
    family_revoked=await client.post("/api/v1/auth/refresh",json={"refresh_token":replacement});assert family_revoked.status_code==401

@pytest.mark.asyncio
async def test_logout_revokes_current_session(client,created_student):
    p=created_student["payload"];login=await client.post("/api/v1/auth/login",json={"identifier":p["email"],"password":p["initial_password"],"portal":"student"});d=login.json()["data"]
    logout=await client.post("/api/v1/auth/logout",json={"refresh_token":d["refresh_token"],"all_devices":False},headers=auth(d["access_token"]));assert logout.status_code==200
    assert (await client.post("/api/v1/auth/refresh",json={"refresh_token":d["refresh_token"]})).status_code==401

@pytest.mark.asyncio
async def test_password_reset_is_single_use(client,created_student):
    p=created_student["payload"];response=await client.post("/api/v1/auth/forgot-password",json={"identifier":p["email"]});assert response.status_code==200
    token=DevelopmentEmailService.outbox[p["email"]];body={"token":token,"new_password":"Updated!Password123","password_confirmation":"Updated!Password123"}
    assert (await client.post("/api/v1/auth/reset-password",json=body)).status_code==200
    assert (await client.post("/api/v1/auth/reset-password",json=body)).status_code==400
    assert (await client.post("/api/v1/auth/login",json={"identifier":p["username"],"password":"Updated!Password123","portal":"student"})).status_code==200

@pytest.mark.asyncio
async def test_password_change_revokes_refresh_tokens(client,created_student):
    p=created_student["payload"];login=await client.post("/api/v1/auth/login",json={"identifier":p["username"],"password":p["initial_password"],"portal":"student"});d=login.json()["data"]
    changed=await client.post("/api/v1/auth/change-password",json={"current_password":p["initial_password"],"new_password":"Changed!Password123","password_confirmation":"Changed!Password123"},headers=auth(d["access_token"]));assert changed.status_code==200
    assert (await client.post("/api/v1/auth/refresh",json={"refresh_token":d["refresh_token"]})).status_code==401

@pytest.mark.asyncio
async def test_suspend_student_prevents_login(client,admin_tokens,created_student):
    p=created_student["payload"];pid=created_student["student"]["public_id"]
    response=await client.post(f"/api/v1/students/{pid}/status",json={"action":"suspend","reason":"Security test"},headers=auth(admin_tokens["access_token"]));assert response.status_code==200
    assert (await client.post("/api/v1/auth/login",json={"identifier":p["username"],"password":p["initial_password"],"portal":"student"})).status_code==401

@pytest.mark.asyncio
async def test_student_cannot_manage_students(client,created_student):
    p=created_student["payload"];login=await client.post("/api/v1/auth/login",json={"identifier":p["username"],"password":p["initial_password"],"portal":"student"});token=login.json()["data"]["access_token"]
    assert (await client.get("/api/v1/students",headers=auth(token))).status_code==403

@pytest.mark.asyncio
async def test_group_membership(client,admin_tokens,created_student):
    code=f"GRP-{uuid4().hex[:7]}";created=await client.post("/api/v1/student-groups",json={"name":"Phase 2 Cohort","code":code,"description":"Automated test group"},headers=auth(admin_tokens["access_token"]));assert created.status_code==201
    gid=created.json()["data"]["public_id"];pid=created_student["student"]["public_id"]
    added=await client.post(f"/api/v1/student-groups/{gid}/members",json={"student_public_ids":[pid]},headers=auth(admin_tokens["access_token"]));assert added.status_code==200;assert added.json()["data"]["added"]==1
    detail=await client.get(f"/api/v1/student-groups/{gid}",headers=auth(admin_tokens["access_token"]));assert detail.json()["data"]["members"][0]["public_id"]==pid

@pytest.mark.asyncio
async def test_bulk_import_validation(client,admin_tokens):
    suffix=uuid4().hex[:8];csv_text="first_name,last_name,email,phone_number,username,student_code,registration_number,institution_name,department,group_code\n"+f"Bulk,One,bulk-{suffix}@example.com,,bulk{suffix},B-{suffix},R1,Institute,Dept,\n"+f"Bulk,Duplicate,bulk-{suffix}@example.com,,bulk{suffix},B-{suffix},R2,Institute,Dept,\n"
    response=await client.post("/api/v1/student-imports/validate",files={"file":("students.csv",csv_text,"text/csv")},headers=auth(admin_tokens["access_token"]));assert response.status_code==200,response.text
    data=response.json()["data"];assert data["total_rows"]==2;assert data["valid_rows"]==1;assert data["invalid_rows"]==1;assert data["preview"][1]["errors"]

@pytest.mark.asyncio
async def test_final_super_admin_protection(client,admin_tokens):
    me=await client.get("/api/v1/auth/me",headers=auth(admin_tokens["access_token"]));pid=me.json()["data"]["public_id"]
    response=await client.put(f"/api/v1/admins/{pid}/roles",json={"role_codes":["exam_admin"]},headers=auth(admin_tokens["access_token"]));assert response.status_code==409
