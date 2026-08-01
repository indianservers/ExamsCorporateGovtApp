from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db

router = APIRouter(tags=["health"])

@router.get("/health")
async def health(request: Request, db: AsyncSession = Depends(get_db)):
    await db.execute(text("SELECT 1"))
    return {"success": True, "message": "Service is healthy", "data": {"status": "healthy", "database": "connected"}, "error": None, "request_id": request.state.request_id}

