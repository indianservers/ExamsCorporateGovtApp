"""Phase 2 identity and student management schema.

Revision ID: 0002_identity
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from app.models import LoginAttempt, PasswordResetToken, RefreshToken, StudentGroup, StudentGroupMember, StudentImportError, StudentImportJob

revision = "0002_identity"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

NEW_TABLES = [RefreshToken.__table__, PasswordResetToken.__table__, LoginAttempt.__table__, StudentGroup.__table__, StudentGroupMember.__table__, StudentImportJob.__table__, StudentImportError.__table__]

def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if "force_password_change" not in {column["name"] for column in inspector.get_columns("users")}:
        op.add_column("users", sa.Column("force_password_change", sa.Boolean(), server_default=sa.text("0"), nullable=False))
    existing = set(inspector.get_table_names())
    for table in NEW_TABLES:
        if table.name not in existing:
            table.create(bind=bind, checkfirst=True)

def downgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    existing = set(inspector.get_table_names())
    for table in reversed(NEW_TABLES):
        if table.name in existing:
            table.drop(bind=bind, checkfirst=True)
    if "force_password_change" in {column["name"] for column in inspect(bind).get_columns("users")}:
        op.drop_column("users", "force_password_change")
