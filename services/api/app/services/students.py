import secrets
from datetime import datetime, timezone
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models import Role, StudentGroup, StudentGroupMember, StudentProfile, User, UserRole, UserStatus
from app.schemas.management import StudentCreate, StudentUpdate
from app.security.password import hash_password, validate_password_strength
from app.services.audit import add_audit

def utcnow(): return datetime.now(timezone.utc).replace(tzinfo=None)

class DuplicateStudentError(Exception): pass

class StudentService:
    def __init__(self, db: AsyncSession): self.db = db

    async def create(self, payload: StudentCreate, actor: User, request_meta: tuple[str, str, str], commit: bool = True) -> tuple[User, str | None]:
        existing = await self.db.scalar(select(User).outerjoin(StudentProfile, StudentProfile.user_id == User.id).where(or_(User.email == payload.email.lower(), User.username == payload.username, StudentProfile.student_code == payload.student_code, User.phone_number == payload.phone_number if payload.phone_number else False)))
        if existing: raise DuplicateStudentError("Email, username, phone number or student code already exists")
        password = payload.initial_password or f"Temp!{secrets.token_urlsafe(9)}Aa1"
        validate_password_strength(password)
        user = User(email=payload.email.lower(), phone_number=payload.phone_number, username=payload.username, password_hash=hash_password(password), first_name=payload.first_name, last_name=payload.last_name, status=UserStatus(payload.status), force_password_change=True)
        self.db.add(user); await self.db.flush()
        profile = StudentProfile(user_id=user.id, student_code=payload.student_code, registration_number=payload.registration_number, date_of_birth=payload.date_of_birth, gender=payload.gender, institution_name=payload.institution_name, department=payload.department, identification_type=payload.identification_type, identification_number=payload.identification_number)
        self.db.add(profile)
        role = await self.db.scalar(select(Role).where(Role.code == "student")); self.db.add(UserRole(user_id=user.id, role_id=role.id, assigned_by=actor.id))
        if payload.group_public_id:
            group = await self.db.scalar(select(StudentGroup).where(StudentGroup.public_id == payload.group_public_id))
            if group: self.db.add(StudentGroupMember(group_id=group.id, student_user_id=user.id, assigned_by=actor.id))
        add_audit(self.db, "student_created", "student", user.public_id, actor, new_values={"email": user.email, "student_code": profile.student_code, "status": user.status.value}, ip_address=request_meta[0], user_agent=request_meta[1], request_id=request_meta[2])
        if commit: await self.db.commit()
        else: await self.db.flush()
        return user, password if payload.generate_password else None

    async def update(self, user: User, payload: StudentUpdate, actor: User, request_meta: tuple[str, str, str]) -> None:
        old = {"first_name": user.first_name, "last_name": user.last_name, "email": user.email, "phone_number": user.phone_number, "username": user.username, "institution_name": user.student_profile.institution_name, "department": user.student_profile.department}
        user_fields = {"first_name", "last_name", "email", "phone_number", "username"}
        profile_fields = set(payload.model_fields_set) - user_fields
        for key in user_fields.intersection(payload.model_fields_set): setattr(user, key, getattr(payload, key))
        for key in profile_fields: setattr(user.student_profile, key, getattr(payload, key))
        add_audit(self.db, "student_updated", "student", user.public_id, actor, old_values=old, new_values=payload.model_dump(exclude_unset=True, mode="json"), ip_address=request_meta[0], user_agent=request_meta[1], request_id=request_meta[2])
        await self.db.commit()

async def get_student(db: AsyncSession, public_id: str) -> User | None:
    return await db.scalar(select(User).join(StudentProfile).options(selectinload(User.roles), selectinload(User.student_profile)).where(User.public_id == public_id))

def student_summary(user: User, groups: list[dict] | None = None) -> dict:
    p = user.student_profile
    return {"public_id": user.public_id, "first_name": user.first_name, "last_name": user.last_name, "name": f"{user.first_name} {user.last_name}", "email": user.email, "phone_number": user.phone_number, "username": user.username, "status": user.status.value, "force_password_change": user.force_password_change, "created_at": user.created_at, "last_login_at": user.last_login_at, "profile": {"student_code": p.student_code, "registration_number": p.registration_number, "date_of_birth": p.date_of_birth, "gender": p.gender, "institution_name": p.institution_name, "department": p.department, "identification_type": p.identification_type, "identification_number": p.identification_number, "profile_photo_url": p.profile_photo_url}, "groups": groups or []}
