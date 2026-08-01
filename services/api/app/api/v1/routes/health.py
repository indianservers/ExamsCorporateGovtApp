from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db
from app.core.config import settings

router = APIRouter(tags=["health"])

@router.get("/health")
async def health(request: Request, db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))
    return {"success": True, "message": "Service is healthy", "data": {"status": "healthy", "database": "connected"}, "error": None, "request_id": request.state.request_id}

@router.get("/live")
async def liveness(request:Request):
    return {"success":True,"message":"Service is alive","data":{"status":"alive"},"error":None,"request_id":request.state.request_id}

@router.get("/ready")
async def readiness(request:Request,response:Response,db:AsyncSession=Depends(get_db)):
    response.status_code=200
    await db.execute(text("SELECT 1"));redis_status="unavailable";worker_status="unknown"
    try:
        from redis.asyncio import from_url
        redis=from_url(settings.redis_url,decode_responses=True,socket_connect_timeout=1);await redis.ping();redis_status="connected";worker_status="healthy" if await redis.get("mcq:worker:heartbeat") else "missing";await redis.aclose()
    except Exception:
        if settings.environment=="production":response.status_code=503
    status="ready" if response.status_code<400 else "not_ready"
    return {"success":response.status_code<400,"message":"Service readiness checked","data":{"status":status,"database":"connected","redis":redis_status,"worker":worker_status},"error":None,"request_id":request.state.request_id}

@router.get("/metrics",include_in_schema=False)
async def metrics():
    from prometheus_client import CONTENT_TYPE_LATEST,generate_latest
    return Response(generate_latest(),media_type=CONTENT_TYPE_LATEST)
