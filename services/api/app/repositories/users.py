from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from app.models import StudentProfile, User

class UserRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def by_identifier(self, identifier: str) -> User | None:
        result = await self.db.execute(select(User).outerjoin(StudentProfile, StudentProfile.user_id == User.id).options(selectinload(User.roles), selectinload(User.student_profile), selectinload(User.admin_profile)).where(User.deleted_at.is_(None), or_(User.email == identifier.lower(), User.username == identifier, StudentProfile.student_code == identifier)))
        return result.scalar_one_or_none()

    async def by_public_id(self, public_id: str) -> User | None:
        result = await self.db.execute(select(User).options(selectinload(User.roles), selectinload(User.student_profile), selectinload(User.admin_profile)).where(User.public_id == public_id, User.deleted_at.is_(None)))
        return result.scalar_one_or_none()
