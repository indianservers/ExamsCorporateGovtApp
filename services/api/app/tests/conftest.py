import os
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app

@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as value:
        yield value

@pytest.fixture
async def admin_tokens(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "superadmin@example.com", "password": "Admin@12345", "portal": "admin"})
    assert response.status_code == 200
    return response.json()["data"]

@pytest.fixture
async def student_tokens(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "student@example.com", "password": "Student@123", "portal": "student"})
    assert response.status_code == 200
    return response.json()["data"]

@pytest.fixture
async def second_student_tokens(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "student2@example.com", "password": "Student2@123", "portal": "student"})
    assert response.status_code == 200
    return response.json()["data"]

@pytest.fixture
async def setter_tokens(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "questionsetter", "password": "Setter@12345", "portal": "admin"})
    assert response.status_code == 200
    return response.json()["data"]

@pytest.fixture
async def reviewer_tokens(client):
    response = await client.post("/api/v1/auth/login", json={"identifier": "questionreviewer", "password": "Reviewer@123", "portal": "admin"})
    assert response.status_code == 200
    return response.json()["data"]
