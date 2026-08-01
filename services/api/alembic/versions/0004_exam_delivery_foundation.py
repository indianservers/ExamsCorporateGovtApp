"""Immutable exam versions, sections, question links and assignments.

Revision ID: 0004_exam_delivery
Revises: 0003_question_bank
"""
from alembic import op
from sqlalchemy import inspect
from app.models import ExamAssignment, ExamSection, ExamVersion, ExamVersionQuestion

revision = "0004_exam_delivery"
down_revision = "0003_question_bank"
branch_labels = None
depends_on = None

TABLES = [ExamVersion.__table__, ExamSection.__table__, ExamVersionQuestion.__table__, ExamAssignment.__table__]

def upgrade() -> None:
    bind=op.get_bind();existing=set(inspect(bind).get_table_names())
    for table in TABLES:
        if table.name not in existing:table.create(bind=bind,checkfirst=True)

def downgrade() -> None:
    bind=op.get_bind();existing=set(inspect(bind).get_table_names())
    for table in reversed(TABLES):
        if table.name in existing:table.drop(bind=bind,checkfirst=True)
