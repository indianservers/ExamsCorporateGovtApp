import pytest

@pytest.mark.asyncio
async def test_health_and_database_connection(client):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["database"] == "connected"

