"""Secure student examination attempt engine.

Revision ID: 0005_attempt_engine
Revises: 0004_exam_delivery
"""
from alembic import op
from sqlalchemy import inspect
from app.models import AttemptAnswer, AttemptEvent, AttemptIdempotencyKey, AttemptQuestion, AttemptQuestionOption, ExamAttempt

revision = "0005_attempt_engine"
down_revision = "0004_exam_delivery"
branch_labels = None
depends_on = None

TABLES = [ExamAttempt.__table__, AttemptQuestion.__table__, AttemptQuestionOption.__table__, AttemptAnswer.__table__, AttemptEvent.__table__, AttemptIdempotencyKey.__table__]

def upgrade() -> None:
    bind=op.get_bind();existing=set(inspect(bind).get_table_names())
    for table in TABLES:
        if table.name not in existing:table.create(bind=bind,checkfirst=True)

def downgrade() -> None:
    bind=op.get_bind();existing=set(inspect(bind).get_table_names())
    for table in reversed(TABLES):
        if table.name in existing:table.drop(bind=bind,checkfirst=True)
