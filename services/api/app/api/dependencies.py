from collections.abc import Callable
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import get_db
from app.models import User, UserStatus
from app.repositories.users import UserRepository
from app.security.tokens import decode_token

bearer = HTTPBearer(auto_error=False)

async def get_current_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: AsyncSession = Depends(get_db)) -> User:
    unauthorized = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    if not credentials:
        raise unauthorized
    try:
        payload = decode_token(credentials.credentials, "access")
    except ValueError:
        raise unauthorized
    user = await UserRepository(db).by_public_id(payload.sub)
    if not user or user.status != UserStatus.ACTIVE:
        raise unauthorized
    request.state.user_id = user.public_id
    return user

def require_roles(*allowed_roles: str) -> Callable:
    async def dependency(user: User = Depends(get_current_user)) -> User:
        if user.force_password_change:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Password change required before continuing")
        if not {role.code for role in user.roles}.intersection(allowed_roles):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user
    return dependency

PERMISSIONS = {
    "super_admin": {"*"},
    "exam_admin": {"students:read", "students:write", "groups:read", "groups:write", "audits:read"},
    "question_setter": {"questions:create", "questions:update_own"},
    "question_reviewer": {"questions:review"},
    "invigilator": {"live_exams:read"},
    "report_viewer": {"reports:read"},
    "student": {"profile:read", "profile:update"},
}

def require_permission(permission: str) -> Callable:
    async def dependency(user: User = Depends(get_current_user)) -> User:
        if user.force_password_change:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Password change required before continuing")
        granted = set().union(*(PERMISSIONS.get(role.code, set()) for role in user.roles))
        if "*" not in granted and permission not in granted:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user
    return dependency
