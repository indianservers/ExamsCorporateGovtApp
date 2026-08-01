import pytest

@pytest.mark.asyncio
async def test_successful_login(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "student001", "password": "Student@123", "portal": "student"})
    assert response.status_code == 200
    assert response.json()["data"]["access_token"]

@pytest.mark.asyncio
async def test_invalid_login(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "student001", "password": "wrong-password", "portal": "student"})
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_protected_endpoint(client, student_tokens):
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {student_tokens['access_token']}"})
    assert response.status_code == 200
    assert response.json()["data"]["username"] == "student001"

@pytest.mark.asyncio
async def test_student_cannot_access_admin_api(client, student_tokens):
    response = await client.get("/api/v1/admin/ping", headers={"Authorization": f"Bearer {student_tokens['access_token']}"})
    assert response.status_code == 403

@pytest.mark.asyncio
async def test_admin_role_access(client, admin_tokens):
    response = await client.get("/api/v1/admin/ping", headers={"Authorization": f"Bearer {admin_tokens['access_token']}"})
    assert response.status_code == 200

