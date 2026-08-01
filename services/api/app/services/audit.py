from typing import Any
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import AuditLog, User

SENSITIVE_KEYS = {"password", "password_hash", "current_password", "new_password", "password_confirmation", "token", "refresh_token", "token_hash"}

def mask_sensitive(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: "***" if key.lower() in SENSITIVE_KEYS else mask_sensitive(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_sensitive(item) for item in value]
    return value

def add_audit(db: AsyncSession, action: str, entity_type: str, entity_id: str | None, user: User | None = None, old_values: dict | None = None, new_values: dict | None = None, ip_address: str | None = None, user_agent: str | None = None, request_id: str | None = None) -> AuditLog:
    log = AuditLog(user_id=user.id if user else None, action=action, entity_type=entity_type, entity_id=entity_id, old_values=mask_sensitive(old_values), new_values=mask_sensitive(new_values), ip_address=ip_address, user_agent=(user_agent or "")[:500] or None, request_id=request_id)
    db.add(log)
    return log
