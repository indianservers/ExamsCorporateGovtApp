import pytest

def auth(tokens):return{"Authorization":f"Bearer {tokens['access_token']}"}

@pytest.mark.asyncio
async def test_security_headers_and_sanitized_errors(client):
    response=await client.get("/api/v1/live");assert response.status_code==200
    assert response.headers["x-content-type-options"]=="nosniff"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    missing=await client.get("/api/v1/admin/dashboard");assert missing.status_code==401;assert "traceback" not in missing.text.lower()

@pytest.mark.asyncio
async def test_liveness_readiness_and_database_health(client):
    assert (await client.get("/api/v1/live")).json()["data"]["status"]=="alive"
    ready=await client.get("/api/v1/ready");assert ready.status_code==200;assert ready.json()["data"]["database"]=="connected"
    assert (await client.get("/api/v1/health")).status_code==200

@pytest.mark.asyncio
async def test_report_authorization_and_pagination_safe_shape(client,student_tokens,admin_tokens):
    assert (await client.get("/api/v1/admin/reports/participation",headers=auth(student_tokens))).status_code==403
    response=await client.get("/api/v1/admin/reports/participation",headers=auth(admin_tokens));assert response.status_code==200;assert isinstance(response.json()["data"]["items"],list)

@pytest.mark.asyncio
async def test_security_report_is_explicitly_non_conclusive(client,admin_tokens):
    response=await client.get("/api/v1/admin/reports/security",headers=auth(admin_tokens));assert response.status_code==200;assert "not conclusive proof" in response.json()["data"]["notice"]

@pytest.mark.asyncio
async def test_request_size_limit(client):
    response=await client.post("/api/v1/auth/login",content=b"x"*100,headers={"content-length":"99999999","content-type":"application/json"});assert response.status_code==413
