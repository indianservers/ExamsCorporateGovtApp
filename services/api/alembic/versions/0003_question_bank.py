"""Phase 3 question bank, review, versioning, media and import schema.

Revision ID: 0003_question_bank
Revises: 0002_identity
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from app.models import MediaFile, QuestionImportError, QuestionImportJob, QuestionReviewAction, QuestionTag, QuestionTagMapping, QuestionVersion

revision = "0003_question_bank"
down_revision = "0002_identity"
branch_labels = None
depends_on = None

QUESTION_COLUMNS = [
    sa.Column("formatted_content", sa.Text(), nullable=True),
    sa.Column("image_url", sa.String(500), nullable=True),
    sa.Column("subtopic_id", sa.BigInteger(), sa.ForeignKey("topics.id", ondelete="SET NULL"), nullable=True),
    sa.Column("allow_partial_marks", sa.Boolean(), server_default=sa.text("0"), nullable=False),
    sa.Column("explanation", sa.Text(), nullable=True),
    sa.Column("source_reference", sa.String(500), nullable=True),
    sa.Column("internal_notes", sa.Text(), nullable=True),
    sa.Column("language", sa.String(20), server_default="en", nullable=False),
    sa.Column("version_number", sa.Integer(), server_default="1", nullable=False),
    sa.Column("approved_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
]
OPTION_COLUMNS = [
    sa.Column("internal_sequence", sa.Integer(), server_default="1", nullable=False),
    sa.Column("option_image_url", sa.String(500), nullable=True),
]
NEW_TABLES = [QuestionTag.__table__, QuestionTagMapping.__table__, QuestionVersion.__table__, QuestionReviewAction.__table__, MediaFile.__table__, QuestionImportJob.__table__, QuestionImportError.__table__]

def upgrade() -> None:
    bind = op.get_bind(); inspector = inspect(bind)
    question_columns = {column["name"] for column in inspector.get_columns("questions")}
    missing_question_columns = [column for column in QUESTION_COLUMNS if column.name not in question_columns]
    if bind.dialect.name == "sqlite" and missing_question_columns:
        # SQLite cannot add foreign-key constraints with ALTER TABLE. Batch mode
        # recreates the table while preserving Phase 1/2 question data.
        with op.batch_alter_table("questions", recreate="always") as batch:
            for column in missing_question_columns:
                batch.add_column(column)
    else:
        for column in missing_question_columns:
            op.add_column("questions", column)
    option_columns = {column["name"] for column in inspector.get_columns("question_options")}
    for column in OPTION_COLUMNS:
        if column.name not in option_columns: op.add_column("question_options", column)
    op.execute("UPDATE questions SET status='submitted_for_review' WHERE status='in_review'")
    op.execute("UPDATE questions SET question_type='single_correct' WHERE question_type='single_choice'")
    op.execute("UPDATE questions SET question_type='multiple_correct' WHERE question_type='multiple_choice'")
    op.execute("UPDATE question_options SET internal_sequence=display_order WHERE internal_sequence=1")
    existing = set(inspector.get_table_names())
    for table in NEW_TABLES:
        if table.name not in existing: table.create(bind=bind, checkfirst=True)

def downgrade() -> None:
    bind = op.get_bind(); existing = set(inspect(bind).get_table_names())
    for table in reversed(NEW_TABLES):
        if table.name in existing: table.drop(bind=bind, checkfirst=True)
    option_columns = {column["name"] for column in inspect(bind).get_columns("question_options")}
    for column in reversed(OPTION_COLUMNS):
        if column.name in option_columns: op.drop_column("question_options", column.name)
    question_columns = {column["name"] for column in inspect(bind).get_columns("questions")}
    for column in reversed(QUESTION_COLUMNS):
        if column.name in question_columns: op.drop_column("questions", column.name)
