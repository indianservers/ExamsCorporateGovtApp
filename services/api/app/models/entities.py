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

class ExamVersionStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ACTIVE = "active"
    CLOSED = "closed"
    CANCELLED = "cancelled"

class AttemptStatus(StrEnum):
    NOT_STARTED = "not_started"
    STARTING = "starting"
    IN_PROGRESS = "in_progress"
    PAUSED_BY_SYSTEM = "paused_by_system"
    SUBMITTED = "submitted"
    AUTO_SUBMITTED = "auto_submitted"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    INVALIDATED = "invalidated"

class EvaluationStatus(StrEnum):
    PENDING_EVALUATION = "pending_evaluation"
    EVALUATING = "evaluating"
    EVALUATED = "evaluated"
    WITHHELD = "withheld"
    PUBLISHED = "published"
    CANCELLED = "cancelled"
    RE_EVALUATION_PENDING = "re_evaluation_pending"

class AnswerScoreStatus(StrEnum):
    UNANSWERED = "unanswered"
    CORRECT = "correct"
    INCORRECT = "incorrect"
    PARTIALLY_CORRECT = "partially_correct"
    INVALID = "invalid"

class IncidentStatus(StrEnum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"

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

class ExamVersion(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "exam_versions"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_id: Mapped[int] = mapped_column(ForeignKey("exams.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[ExamVersionStatus] = mapped_column(Enum(ExamVersionStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=ExamVersionStatus.DRAFT, index=True)
    duration_minutes: Mapped[int] = mapped_column(Integer)
    available_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    available_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    max_attempts: Mapped[int] = mapped_column(Integer, default=1)
    randomize_questions: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    randomize_options: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    previous_navigation_allowed: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    section_navigation_locked: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    clear_answer_allowed: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    review_marking_allowed: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    full_screen_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    single_device_only: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    identity_confirmation_required: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    one_question_per_page: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    instructions: Mapped[str | None] = mapped_column(Text)
    pass_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=40, server_default="40")
    multiple_correct_mode: Mapped[str] = mapped_column(String(30), default="exact_match", server_default="exact_match")
    partial_scoring_formula: Mapped[dict] = mapped_column(JSON, default=lambda: {"correct_fraction": "equal", "incorrect_fraction": "equal", "minimum": "negative_marks"})
    ranking_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    ranking_rule: Mapped[list] = mapped_column(JSON, default=lambda: ["score_desc", "incorrect_asc", "completion_time_asc", "submitted_at_asc", "shared_rank"])
    provisional_ranking: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    publication_mode: Mapped[str] = mapped_column(String(20), default="manual", server_default="manual")
    scheduled_publication_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    show_score: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    show_percentage: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    show_pass_status: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    show_rank: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    show_section_performance: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    show_subject_performance: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    answer_review_allowed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    show_correct_answers: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    show_explanations: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    __table_args__ = (UniqueConstraint("exam_id", "version_number", name="uq_exam_version_number"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class ExamSection(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "exam_sections"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    instructions: Mapped[str | None] = mapped_column(Text)
    sequence_number: Mapped[int] = mapped_column(Integer)
    __table_args__ = (UniqueConstraint("exam_version_id", "sequence_number", name="uq_exam_section_sequence"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class ExamVersionQuestion(Base):
    __tablename__ = "exam_version_questions"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="CASCADE"), index=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("exam_sections.id", ondelete="CASCADE"), index=True)
    question_version_id: Mapped[int] = mapped_column(ForeignKey("question_versions.id", ondelete="RESTRICT"), index=True)
    sequence_number: Mapped[int] = mapped_column(Integer)
    marks: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    negative_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    selection_pool: Mapped[str | None] = mapped_column(String(80), index=True)
    selection_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("exam_version_id", "question_version_id", name="uq_exam_version_question"), UniqueConstraint("exam_version_id", "sequence_number", name="uq_exam_question_sequence"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class ExamAssignment(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "exam_assignments"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="CASCADE"), index=True)
    student_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    max_attempts: Mapped[int | None] = mapped_column(Integer)
    extra_time_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    identity_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    assigned_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    __table_args__ = (UniqueConstraint("exam_version_id", "student_user_id", name="uq_exam_assignment_student"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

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

class ExamAttempt(Base, PublicIdMixin, TimestampMixin):
    __tablename__ = "exam_attempts"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="RESTRICT"), index=True)
    student_user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("exam_assignments.id", ondelete="RESTRICT"), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[AttemptStatus] = mapped_column(Enum(AttemptStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=25), default=AttemptStatus.NOT_STARTED, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    server_end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_activity_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    last_saved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    device_id: Mapped[str | None] = mapped_column(String(128), index=True)
    session_token_hash: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    initial_ip_address: Mapped[str | None] = mapped_column(String(45))
    latest_ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(500))
    extra_time_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    current_question_id: Mapped[int | None] = mapped_column(BIGINT, index=True)
    submission_reason: Mapped[str | None] = mapped_column(String(500))
    receipt_number: Mapped[str | None] = mapped_column(String(80), unique=True, index=True)
    __table_args__ = (UniqueConstraint("assignment_id", "attempt_number", name="uq_assignment_attempt_number"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class AttemptQuestion(Base, PublicIdMixin):
    __tablename__ = "attempt_questions"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), index=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("exam_sections.id", ondelete="SET NULL"), index=True)
    question_version_id: Mapped[int] = mapped_column(ForeignKey("question_versions.id", ondelete="RESTRICT"), index=True)
    sequence_number: Mapped[int] = mapped_column(Integer)
    marks: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    negative_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    visited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("attempt_id", "sequence_number", name="uq_attempt_question_sequence"), UniqueConstraint("attempt_id", "question_version_id", name="uq_attempt_question_version"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class AttemptQuestionOption(Base, PublicIdMixin):
    __tablename__ = "attempt_question_options"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_question_id: Mapped[int] = mapped_column(ForeignKey("attempt_questions.id", ondelete="CASCADE"), index=True)
    question_option_version_id: Mapped[str] = mapped_column(String(36), index=True)
    displayed_sequence: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("attempt_question_id", "displayed_sequence", name="uq_attempt_option_sequence"), UniqueConstraint("attempt_question_id", "question_option_version_id", name="uq_attempt_option_version"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class AttemptAnswer(Base, TimestampMixin):
    __tablename__ = "attempt_answers"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_question_id: Mapped[int] = mapped_column(ForeignKey("attempt_questions.id", ondelete="CASCADE"), unique=True, index=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), index=True)
    selected_option_ids: Mapped[list] = mapped_column(JSON, default=list)
    is_marked_for_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    first_answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    save_version: Mapped[int] = mapped_column(Integer, default=1)

class AttemptEvent(Base):
    __tablename__ = "attempt_events"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[str] = mapped_column(String(60), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    event_metadata: Mapped[dict | None] = mapped_column("metadata", JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(500))

class AttemptIdempotencyKey(Base):
    __tablename__ = "attempt_idempotency_keys"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(100))
    request_type: Mapped[str] = mapped_column(String(40))
    response_payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("attempt_id", "request_type", "idempotency_key", name="uq_attempt_idempotency"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class AttemptEvaluation(Base, PublicIdMixin):
    __tablename__ = "attempt_evaluations"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="RESTRICT"), index=True)
    evaluation_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[EvaluationStatus] = mapped_column(Enum(EvaluationStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=30), default=EvaluationStatus.PENDING_EVALUATION, index=True)
    total_questions: Mapped[int] = mapped_column(Integer, default=0)
    answered_questions: Mapped[int] = mapped_column(Integer, default=0)
    unanswered_questions: Mapped[int] = mapped_column(Integer, default=0)
    correct_questions: Mapped[int] = mapped_column(Integer, default=0)
    incorrect_questions: Mapped[int] = mapped_column(Integer, default=0)
    partially_correct_questions: Mapped[int] = mapped_column(Integer, default=0)
    total_marks: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    marks_obtained: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    negative_marks: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)
    percentage: Mapped[Decimal] = mapped_column(Numeric(7, 2), default=0)
    pass_status: Mapped[str] = mapped_column(String(20), default="failed", index=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    evaluated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    evaluation_source: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str | None] = mapped_column(String(500))
    checksum: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("attempt_id", "evaluation_version", name="uq_attempt_evaluation_version"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class AttemptQuestionScore(Base):
    __tablename__ = "attempt_question_scores"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("attempt_evaluations.id", ondelete="CASCADE"), index=True)
    attempt_question_id: Mapped[int] = mapped_column(ForeignKey("attempt_questions.id", ondelete="RESTRICT"), index=True)
    response_snapshot: Mapped[list] = mapped_column(JSON)
    correct_answer_snapshot: Mapped[list] = mapped_column(JSON)
    answer_status: Mapped[AnswerScoreStatus] = mapped_column(Enum(AnswerScoreStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=25), index=True)
    maximum_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    positive_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    negative_marks: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    marks_awarded: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=0)
    scoring_reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("evaluation_id", "attempt_question_id", name="uq_evaluation_question_score"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class ResultPublication(Base, PublicIdMixin):
    __tablename__ = "result_publications"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="RESTRICT"), index=True)
    publication_version: Mapped[int] = mapped_column(Integer)
    published_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    publication_mode: Mapped[str] = mapped_column(String(20))
    remarks: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", index=True)
    __table_args__ = (UniqueConstraint("exam_version_id", "publication_version", name="uq_result_publication_version"), {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"})

class ResultRank(Base):
    __tablename__ = "result_ranks"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="CASCADE"), index=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("attempt_evaluations.id", ondelete="CASCADE"), unique=True, index=True)
    rank: Mapped[int] = mapped_column(Integer, index=True)
    tie_break_snapshot: Mapped[dict] = mapped_column(JSON)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

class ExamIncident(Base, PublicIdMixin):
    __tablename__ = "exam_incidents"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("exam_attempts.id", ondelete="CASCADE"), index=True)
    incident_type: Mapped[str] = mapped_column(String(40), index=True)
    severity: Mapped[str] = mapped_column(String(20), index=True)
    description: Mapped[str] = mapped_column(Text)
    evidence_metadata: Mapped[dict | None] = mapped_column(JSON)
    reported_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[IncidentStatus] = mapped_column(Enum(IncidentStatus, values_callable=lambda items: [item.value for item in items], native_enum=False, length=20), default=IncidentStatus.OPEN, index=True)
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

class ResultExportJob(Base, PublicIdMixin):
    __tablename__ = "result_export_jobs"
    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    exam_version_id: Mapped[int] = mapped_column(ForeignKey("exam_versions.id", ondelete="CASCADE"), index=True)
    export_type: Mapped[str] = mapped_column(String(40))
    file_format: Mapped[str] = mapped_column(String(10))
    status: Mapped[str] = mapped_column(String(20), default="completed", index=True)
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    checksum: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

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
