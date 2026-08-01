from fastapi import APIRouter, Depends, Request
from app.api.dependencies import require_roles
from app.models import User

router = APIRouter(tags=["protected examples"])
ADMIN_ROLES = ("super_admin", "exam_admin", "question_setter", "question_reviewer", "invigilator", "report_viewer")

@router.get("/admin/ping")
async def admin_ping(request: Request, user: User = Depends(require_roles(*ADMIN_ROLES))):
    return {"success": True, "message": "Admin access granted", "data": {"user": user.public_id}, "error": None, "request_id": request.state.request_id}

@router.get("/student/ping")
async def student_ping(request: Request, user: User = Depends(require_roles("student"))):
    return {"success": True, "message": "Student access granted", "data": {"user": user.public_id}, "error": None, "request_id": request.state.request_id}

