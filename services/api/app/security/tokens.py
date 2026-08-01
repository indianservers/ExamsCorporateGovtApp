from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid4
from jose import JWTError, jwt
from pydantic import BaseModel
from app.core.config import settings

ALGORITHM = "HS256"

class TokenPayload(BaseModel):
    sub: str
    type: Literal["access", "refresh"]
    exp: datetime
    roles: list[str] = []
    jti: str

def _create_token(subject: str, token_type: Literal["access", "refresh"], expires: timedelta, roles: list[str]) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": subject, "type": token_type, "roles": roles, "jti": str(uuid4()), "iat": now, "exp": now + expires}, settings.secret_key, algorithm=ALGORITHM)

def create_access_token(subject: str, roles: list[str]) -> str:
    return _create_token(subject, "access", timedelta(minutes=settings.access_token_expire_minutes), roles)

def create_refresh_token(subject: str, roles: list[str]) -> str:
    return _create_token(subject, "refresh", timedelta(days=settings.refresh_token_expire_days), roles)

def decode_token(token: str, expected_type: Literal["access", "refresh"]) -> TokenPayload:
    try:
        payload = TokenPayload.model_validate(jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM]))
    except (JWTError, ValueError) as exc:
        raise ValueError("Invalid or expired token") from exc
    if payload.type != expected_type:
        raise ValueError("Incorrect token type")
    return payload
