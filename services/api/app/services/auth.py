import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.config import settings
from app.models import LoginAttempt, PasswordResetToken, RefreshToken, User, UserStatus
from app.repositories.users import UserRepository
from app.schemas.auth import LoginRequest
from app.security.password import hash_password, validate_password_strength, verify_password
from app.security.tokens import create_access_token, create_refresh_token, decode_token
from app.services.audit import add_audit
from app.services.email import DevelopmentEmailService

ADMIN_ROLES = {"super_admin", "exam_admin", "question_setter", "question_reviewer", "invigilator", "report_viewer"}

def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

class AuthenticationError(Exception): pass
class AuthorizationError(Exception): pass
class RateLimitError(Exception): pass
class TokenReuseError(Exception): pass

class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.users = UserRepository(db)

    async def authenticate(self, payload: LoginRequest, ip: str, user_agent: str, request_id: str) -> User:
        now = utcnow()
        window = now - timedelta(minutes=settings.login_rate_limit_window_minutes)
        attempts = await self.db.scalar(select(func.count(LoginAttempt.id)).where(LoginAttempt.ip_address == ip, LoginAttempt.successful.is_(False), LoginAttempt.created_at >= window)) or 0
        if attempts >= settings.login_rate_limit_attempts:
            add_audit(self.db, "login_rate_limited", "authentication", None, ip_address=ip, user_agent=user_agent, request_id=request_id, new_values={"identifier": payload.identifier})
            await self.db.commit()
            raise RateLimitError("Too many login attempts. Try again later")

        user = await self.users.by_identifier(payload.identifier)
        if user and user.status == UserStatus.LOCKED and user.locked_until and user.locked_until <= now:
            user.status = UserStatus.ACTIVE
            user.locked_until = None
            user.failed_login_attempts = 0

        valid = bool(user and verify_password(payload.password, user.password_hash))
        if not valid:
            self.db.add(LoginAttempt(user_id=user.id if user else None, identifier=payload.identifier[:254], ip_address=ip, successful=False))
            if user:
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= settings.max_login_attempts:
                    user.status = UserStatus.LOCKED
                    user.locked_until = now + timedelta(minutes=settings.account_lock_minutes)
            add_audit(self.db, "login_failed", "user", user.public_id if user else None, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id, new_values={"identifier": payload.identifier})
            await self.db.commit()
            raise AuthenticationError("Invalid credentials")

        if user.status != UserStatus.ACTIVE or (user.locked_until and user.locked_until > now):
            add_audit(self.db, "login_blocked", "user", user.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id, new_values={"status": user.status.value})
            await self.db.commit()
            raise AuthenticationError("Account is unavailable")

        role_codes = {role.code for role in user.roles}
        if payload.portal == "student" and "student" not in role_codes:
            raise AuthorizationError("This account cannot access the student portal")
        if payload.portal == "admin" and not role_codes.intersection(ADMIN_ROLES):
            raise AuthorizationError("This account cannot access the admin portal")
        user.failed_login_attempts = 0
        user.last_login_at = now
        self.db.add(LoginAttempt(user_id=user.id, identifier=payload.identifier[:254], ip_address=ip, successful=True))
        add_audit(self.db, "login_success", "user", user.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id)
        await self.db.commit()
        return user

    async def issue_tokens(self, user: User, device_id: str | None, ip: str, user_agent: str, family_id: str | None = None) -> dict:
        roles = [role.code for role in user.roles]
        access = create_access_token(user.public_id, roles)
        refresh = create_refresh_token(user.public_id, roles)
        record = RefreshToken(user_id=user.id, token_hash=token_hash(refresh), family_id=family_id or str(uuid4()), device_id=device_id, user_agent=user_agent[:500], ip_address=ip, expires_at=utcnow() + timedelta(days=settings.refresh_token_expire_days))
        self.db.add(record)
        await self.db.flush()
        return {"access_token": access, "refresh_token": refresh, "token_type": "bearer", "expires_in": settings.access_token_expire_minutes * 60, "record": record}

    async def rotate(self, raw_token: str, device_id: str | None, ip: str, user_agent: str, request_id: str) -> tuple[User, dict]:
        try:
            payload = decode_token(raw_token, "refresh")
        except ValueError as exc:
            raise AuthenticationError(str(exc)) from exc
        record = await self.db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash(raw_token)))
        if not record:
            raise AuthenticationError("Invalid refresh token")
        if record.revoked_at:
            await self.db.execute(update(RefreshToken).where(RefreshToken.family_id == record.family_id, RefreshToken.revoked_at.is_(None)).values(revoked_at=utcnow()))
            add_audit(self.db, "refresh_token_reuse", "refresh_token", record.public_id, ip_address=ip, user_agent=user_agent, request_id=request_id)
            await self.db.commit()
            raise TokenReuseError("Refresh token reuse detected; this session family was revoked")
        if record.expires_at <= utcnow():
            raise AuthenticationError("Refresh token expired")
        user = await self.users.by_public_id(payload.sub)
        if not user or user.status != UserStatus.ACTIVE:
            raise AuthenticationError("Account is unavailable")
        tokens = await self.issue_tokens(user, device_id or record.device_id, ip, user_agent, record.family_id)
        record.revoked_at = utcnow()
        record.replaced_by_token_id = tokens["record"].id
        add_audit(self.db, "refresh_token_rotated", "refresh_token", record.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id)
        await self.db.commit()
        tokens.pop("record")
        return user, tokens

    async def logout(self, user: User, raw_token: str | None, all_devices: bool, ip: str, user_agent: str, request_id: str) -> None:
        query = update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        if not all_devices:
            if not raw_token:
                return
            query = query.where(RefreshToken.token_hash == token_hash(raw_token))
        await self.db.execute(query.values(revoked_at=utcnow()))
        add_audit(self.db, "logout_all" if all_devices else "logout", "user", user.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id)
        await self.db.commit()

    async def request_reset(self, identifier: str, ip: str, user_agent: str, request_id: str) -> None:
        user = await self.users.by_identifier(identifier)
        if user and user.status not in {UserStatus.ARCHIVED}:
            await self.db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)).values(used_at=utcnow()))
            raw = secrets.token_urlsafe(32)
            self.db.add(PasswordResetToken(user_id=user.id, token_hash=token_hash(raw), expires_at=utcnow() + timedelta(minutes=settings.password_reset_expire_minutes)))
            add_audit(self.db, "password_reset_requested", "user", user.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id)
            await self.db.commit()
            await DevelopmentEmailService.send_password_reset(user.email, f"{settings.frontend_student_url}/reset-password?token={raw}", raw)

    async def confirm_reset(self, raw_token: str, new_password: str, confirmation: str, ip: str, user_agent: str, request_id: str) -> None:
        if new_password != confirmation:
            raise ValueError("Password confirmation does not match")
        validate_password_strength(new_password)
        record = await self.db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash(raw_token)))
        if not record or record.used_at or record.expires_at <= utcnow():
            raise AuthenticationError("Invalid or expired reset token")
        user = await self.db.get(User, record.user_id)
        if verify_password(new_password, user.password_hash):
            raise ValueError("New password must differ from the current password")
        user.password_hash = hash_password(new_password)
        user.force_password_change = False
        user.failed_login_attempts = 0
        if user.status == UserStatus.LOCKED and user.locked_until:
            user.status = UserStatus.ACTIVE
            user.locked_until = None
        record.used_at = utcnow()
        await self.db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=utcnow()))
        add_audit(self.db, "password_reset", "user", user.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id)
        await self.db.commit()

    async def change_password(self, user: User, current: str, new: str, confirmation: str, ip: str, user_agent: str, request_id: str) -> None:
        if not verify_password(current, user.password_hash):
            raise AuthenticationError("Current password is incorrect")
        if new != confirmation:
            raise ValueError("Password confirmation does not match")
        validate_password_strength(new)
        if verify_password(new, user.password_hash):
            raise ValueError("New password must differ from the current password")
        user.password_hash = hash_password(new)
        user.force_password_change = False
        await self.db.execute(update(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).values(revoked_at=utcnow()))
        add_audit(self.db, "password_changed", "user", user.public_id, user=user, ip_address=ip, user_agent=user_agent, request_id=request_id)
        await self.db.commit()
