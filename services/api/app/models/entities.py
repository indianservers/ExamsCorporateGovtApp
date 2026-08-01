from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from sqlalchemy import BigInteger, Boolean, Date, DateTime, Enum, ForeignKey, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.database.base import Base, PublicIdMixin, SoftDeleteMixin, TimestampMixin

BIGINT = BigInteger().with_variant(Integer, "sqlite")

class UserStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    LOCKED = "locked"
    ARCHIVED = "archived"

class RecordStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    INACTIVE = "inactive"
    ARCHIVED = "archived"

class QuestionType(StrEnum):
    SINGLE_CORRECT = "single_correct"
    MULTIPLE_CORRECT = "multiple_correct"
    TRUE_FALSE = "true_false"

class DifficultyLevel(StrEnum):
    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"

class QuestionStatus(StrEnum):
    DRAFT = "draft"
    SUBMITTED_FOR_REVIEW = "submitted_for_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    REJECTED = "rejected"
    ARCHIVED = "archived"

class ReviewAction(StrEnum):
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"
    REJECTED = "rejected"

class QuestionImportStatus(StrEnum):
    VALIDATED = "validated"
    IMPORTED = "imported"
    FAILED = "failed"

class GroupStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"

class ImportStatus(StrEnum):
    VALIDATED = "validated"
    IMPORTED = "imported"
    FAILED = "failed"

class User(Base, PublicIdMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    phone_number: Mapped[str | None] = mapped_column(String(20), unique=True, nullable=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    status: Mapped[UserStatus] = mapped_column(Enum(UserStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=UserStatus.PENDING, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    phone_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    force_password_change: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    roles: Mapped[list[Role]] = relationship(secondary="user_roles", primaryjoin="User.id == UserRole.user_id", secondaryjoin="Role.id == UserRole.role_id", back_populates="users", lazy="selectin")
    student_profile: Mapped[StudentProfile | None] = relationship(back_populates="user", uselist=False)
    admin_profile: Mapped[AdminProfile | None] = relationship(back_populates="user", uselist=False)

class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    users: Mapped[list[User]] = relationship(secondary="user_roles", primaryjoin="Role.id == UserRole.role_id", secondaryjoin="User.id == UserRole.user_id", back_populates="roles", viewonly=True)

class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    assigned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class StudentProfile(Base, TimestampMixin):
    __tablename__ = "student_profiles"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    student_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(30))
    institution_name: Mapped[str | None] = mapped_column(String(200))
    department: Mapped[str | None] = mapped_column(String(150))
    registration_number: Mapped[str | None] = mapped_column(String(100), index=True)
    profile_photo_url: Mapped[str | None] = mapped_column(String(500))
    identification_type: Mapped[str | None] = mapped_column(String(50))
    identification_number: Mapped[str | None] = mapped_column(String(100))
    user: Mapped[User] = relationship(back_populates="student_profile")

class AdminProfile(Base, TimestampMixin):
    __tablename__ = "admin_profiles"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    employee_code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    designation: Mapped[str | None] = mapped_column(String(150))
    department: Mapped[str | None] = mapped_column(String(150))
    user: Mapped[User] = relationship(back_populates="admin_profile")

class Subject(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RecordStatus] = mapped_column(Enum(RecordStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=RecordStatus.ACTIVE, index=True)

class Topic(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "topics"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="CASCADE"), index=True)
    parent_topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), index=True)
    name: Mapped[str] = mapped_column(String(150), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RecordStatus] = mapped_column(Enum(RecordStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=RecordStatus.ACTIVE, index=True)
    __table_args__ = (UniqueConstraint("subject_id", "parent_topic_id", "name", name="uq_topic_scope_name"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class Exam(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "exams"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), index=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    instructions: Mapped[str | None] = mapped_column(Text)
    status: Mapped[RecordStatus] = mapped_column(Enum(RecordStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=RecordStatus.DRAFT, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

class Question(Base, PublicIdMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    question_type: Mapped[QuestionType] = mapped_column(Enum(QuestionType, values_callable=lambda items: [item.value for item in items], native_enum=False, length=30))
    question_text: Mapped[str] = mapped_column(Text)
    formatted_content: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(500))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"), index=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), index=True)
    subtopic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), index=True)
    difficulty_level: Mapped[DifficultyLevel] = mapped_column(Enum(DifficultyLevel, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), index=True)
    default_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=1)
    default_negative_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    allow_partial_marks: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    explanation: Mapped[str | None] = mapped_column(Text)
    source_reference: Mapped[str | None] = mapped_column(String(500))
    internal_notes: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(20), default="en", server_default="en", index=True)
    status: Mapped[QuestionStatus] = mapped_column(Enum(QuestionStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=QuestionStatus.DRAFT, index=True)
    version_number: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

class QuestionOption(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "question_options"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    option_text: Mapped[str] = mapped_column(Text)
    display_order: Mapped[int] = mapped_column(Integer)
    internal_sequence: Mapped[int] = mapped_column(Integer, default=1)
    option_image_url: Mapped[str | None] = mapped_column(String(500))
    is_correct: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("question_id", "display_order", name="uq_question_option_order"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class QuestionTag(Base, PublicIdMixin):
    __tablename__ = "question_tags"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    code: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class QuestionTagMapping(Base):
    __tablename__ = "question_tag_mapping"
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("question_tags.id", ondelete="CASCADE"), primary_key=True)

class QuestionVersion(Base, PublicIdMixin):
    __tablename__ = "question_versions"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    question_snapshot: Mapped[dict] = mapped_column(JSON)
    options_snapshot: Mapped[list] = mapped_column(JSON)
    correct_answer_snapshot: Mapped[list] = mapped_column(JSON)
    marks_snapshot: Mapped[dict] = mapped_column(JSON)
    change_reason: Mapped[str] = mapped_column(String(500))
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("question_id", "version_number", name="uq_question_version_number"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class QuestionReviewAction(Base, PublicIdMixin):
    __tablename__ = "question_review_actions"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id", ondelete="CASCADE"), index=True)
    action: Mapped[ReviewAction] = mapped_column(Enum(ReviewAction, values_callable=lambda items: [item.value for item in items], native_enum=False, length=30), index=True)
    comments: Mapped[str | None] = mapped_column(Text)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class MediaFile(Base, PublicIdMixin):
    __tablename__ = "media_files"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    original_name: Mapped[str] = mapped_column(String(255))
    storage_path: Mapped[str] = mapped_column(String(500), unique=True)
    mime_type: Mapped[str] = mapped_column(String(100), index=True)
    file_size: Mapped[int] = mapped_column(BigInteger)
    checksum: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class QuestionImportJob(Base, PublicIdMixin):
    __tablename__ = "question_import_jobs"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[QuestionImportStatus] = mapped_column(Enum(QuestionImportStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=QuestionImportStatus.VALIDATED, index=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0)
    row_payload: Mapped[list] = mapped_column(JSON)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class QuestionImportError(Base):
    __tablename__ = "question_import_errors"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    import_job_id: Mapped[int] = mapped_column(ForeignKey("question_import_jobs.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    row_data: Mapped[dict] = mapped_column(JSON)
    errors: Mapped[list] = mapped_column(JSON)

class AuditLog(Base, PublicIdMixin):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(String(100), index=True)
    entity_id: Mapped[str | None] = mapped_column(String(100), index=True)
    old_values: Mapped[dict | None] = mapped_column(JSON)
    new_values: Mapped[dict | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    request_id: Mapped[str | None] = mapped_column(String(36), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    __table_args__ = (Index("ix_audit_entity", "entity_type", "entity_id"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class RefreshToken(Base, PublicIdMixin):
    __tablename__ = "refresh_tokens"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    family_id: Mapped[str] = mapped_column(String(36), index=True)
    device_id: Mapped[str | None] = mapped_column(String(100), index=True)
    user_agent: Mapped[str | None] = mapped_column(String(500))
    ip_address: Mapped[str | None] = mapped_column(String(45), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    replaced_by_token_id: Mapped[int | None] = mapped_column(ForeignKey("refresh_tokens.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class PasswordResetToken(Base, PublicIdMixin):
    __tablename__ = "password_reset_tokens"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    identifier: Mapped[str] = mapped_column(String(254), index=True)
    ip_address: Mapped[str] = mapped_column(String(45), index=True)
    successful: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    __table_args__ = (Index("ix_login_attempt_ip_time", "ip_address", "created_at"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class StudentGroup(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "student_groups"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[GroupStatus] = mapped_column(Enum(GroupStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=GroupStatus.ACTIVE, index=True)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)

class StudentGroupMember(Base):
    __tablename__ = "student_group_members"
    group_id: Mapped[int] = mapped_column(ForeignKey("student_groups.id", ondelete="CASCADE"), primary_key=True)
    student_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    assigned_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class StudentImportJob(Base, PublicIdMixin):
    __tablename__ = "student_import_jobs"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    status: Mapped[ImportStatus] = mapped_column(Enum(ImportStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=ImportStatus.VALIDATED, index=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0)
    row_payload: Mapped[list] = mapped_column(JSON)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class StudentImportError(Base):
    __tablename__ = "student_import_errors"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    import_job_id: Mapped[int] = mapped_column(ForeignKey("student_import_jobs.id", ondelete="CASCADE"), index=True)
    row_number: Mapped[int] = mapped_column(Integer)
    row_data: Mapped[dict] = mapped_column(JSON)
    errors: Mapped[list] = mapped_column(JSON)
