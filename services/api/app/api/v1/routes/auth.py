from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.dependencies import get_current_user
from app.core.config import settings
from app.database.session import get_db
from app.models import RefreshToken, User
from app.schemas.auth import LoginRequest, LogoutRequest, PasswordChangeRequest, PasswordResetConfirm, PasswordResetRequest, RefreshRequest, UserResponse
from app.services.auth import AuthenticationError, AuthorizationError, AuthService, RateLimitError, TokenReuseError

router = APIRouter(prefix="/auth", tags=["authentication"])

def meta(request: Request) -> tuple[str, str, str]:
    return request.client.host if request.client else "unknown", request.headers.get("user-agent", "unknown"), request.state.request_id

def envelope(request: Request, message: str, data=None):
    return {"success": True, "message": message, "data": data, "error": None, "request_id": request.state.request_id}

def set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie("refresh_token", token, httponly=True, secure=settings.environment == "production", samesite="lax", max_age=settings.refresh_token_expire_days * 86400, path=f"{settings.api_v1_prefix}/auth")

@router.post("/login")
async def login(payload: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    service = AuthService(db); ip, agent, rid = meta(request)
    try:
        user = await service.authenticate(payload, ip, agent, rid)
        data = await service.issue_tokens(user, payload.device_id or request.headers.get("x-device-id"), ip, agent)
        await db.commit()
    except RateLimitError as exc: raise HTTPException(status_code=429, detail=str(exc))
    except AuthenticationError as exc: raise HTTPException(status_code=401, detail=str(exc))
    except AuthorizationError as exc: raise HTTPException(status_code=403, detail=str(exc))
    data.pop("record"); set_refresh_cookie(response, data["refresh_token"])
    data["user"] = UserResponse.model_validate(user).model_dump(mode="json")
    return envelope(request, "Login successful", data)

@router.post("/refresh")
async def refresh(payload: RefreshRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    raw = payload.refresh_token or request.cookies.get("refresh_token")
    if not raw: raise HTTPException(status_code=401, detail="Refresh token required")
    try: _, data = await AuthService(db).rotate(raw, request.headers.get("x-device-id"), *meta(request))
    except TokenReuseError as exc: raise HTTPException(status_code=401, detail=str(exc))
    except AuthenticationError as exc: raise HTTPException(status_code=401, detail=str(exc))
    set_refresh_cookie(response, data["refresh_token"])
    return envelope(request, "Token refreshed", data)

@router.post("/logout")
async def logout(payload: LogoutRequest, request: Request, response: Response, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await AuthService(db).logout(user, payload.refresh_token or request.cookies.get("refresh_token"), payload.all_devices, *meta(request))
    response.delete_cookie("refresh_token", path=f"{settings.api_v1_prefix}/auth")
    return envelope(request, "Logout successful", None)

@router.post("/forgot-password")
async def forgot_password(payload: PasswordResetRequest, request: Request, db: AsyncSession = Depends(get_db)):
    await AuthService(db).request_reset(payload.identifier, *meta(request))
    return envelope(request, "If the account exists, password-reset instructions have been sent", None)

@router.post("/reset-password")
async def reset_password(payload: PasswordResetConfirm, request: Request, db: AsyncSession = Depends(get_db)):
    try: await AuthService(db).confirm_reset(payload.token, payload.new_password, payload.password_confirmation, *meta(request))
    except (AuthenticationError, ValueError) as exc: raise HTTPException(status_code=400, detail=str(exc))
    return envelope(request, "Password reset successful", None)

@router.post("/change-password")
async def change_password(payload: PasswordChangeRequest, request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    try: await AuthService(db).change_password(user, payload.current_password, payload.new_password, payload.password_confirmation, *meta(request))
    except AuthenticationError as exc: raise HTTPException(status_code=401, detail=str(exc))
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    return envelope(request, "Password changed; other sessions were revoked", None)

@router.get("/sessions")
async def sessions(request: Request, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).order_by(RefreshToken.created_at.desc()))).all()
    data = [{"public_id": row.public_id, "device_id": row.device_id, "user_agent": row.user_agent, "ip_address": row.ip_address, "created_at": row.created_at, "expires_at": row.expires_at} for row in rows]
    return envelope(request, "Active sessions retrieved", data)

@router.get("/me")
async def me(request: Request, user: User = Depends(get_current_user)):
    return envelope(request, "Current user retrieved", UserResponse.model_validate(user).model_dump(mode="json"))
