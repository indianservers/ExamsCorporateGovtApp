"""Server-side evaluation, result publication, ranking, exports and incidents.

Revision ID: 0006_evaluation_results
Revises: 0005_attempt_engine
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect
from app.models import AttemptEvaluation, AttemptQuestionScore, ExamIncident, ResultExportJob, ResultPublication, ResultRank

revision = "0006_evaluation_results"
down_revision = "0005_attempt_engine"
branch_labels = None
depends_on = None

TABLES = [
    AttemptEvaluation.__table__,
    AttemptQuestionScore.__table__,
    ResultPublication.__table__,
    ResultRank.__table__,
    ExamIncident.__table__,
    ResultExportJob.__table__,
]

VERSION_COLUMNS = {
    "pass_percentage": sa.Column("pass_percentage", sa.Numeric(5, 2), nullable=False, server_default="40"),
    "multiple_correct_mode": sa.Column("multiple_correct_mode", sa.String(30), nullable=False, server_default="exact_match"),
    "partial_scoring_formula": sa.Column("partial_scoring_formula", sa.JSON(), nullable=True),
    "ranking_enabled": sa.Column("ranking_enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    "ranking_rule": sa.Column("ranking_rule", sa.JSON(), nullable=True),
    "provisional_ranking": sa.Column("provisional_ranking", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    "publication_mode": sa.Column("publication_mode", sa.String(20), nullable=False, server_default="manual"),
    "scheduled_publication_at": sa.Column("scheduled_publication_at", sa.DateTime(timezone=True), nullable=True),
    "show_score": sa.Column("show_score", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    "show_percentage": sa.Column("show_percentage", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    "show_pass_status": sa.Column("show_pass_status", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    "show_rank": sa.Column("show_rank", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    "show_section_performance": sa.Column("show_section_performance", sa.Boolean(), nullable=False, server_default=sa.text("1")),
    "show_subject_performance": sa.Column("show_subject_performance", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    "answer_review_allowed": sa.Column("answer_review_allowed", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    "show_correct_answers": sa.Column("show_correct_answers", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    "show_explanations": sa.Column("show_explanations", sa.Boolean(), nullable=False, server_default=sa.text("0")),
}

def upgrade() -> None:
    bind = op.get_bind()
    existing = set(inspect(bind).get_table_names())
    if "exam_versions" in existing:
        columns = {item["name"] for item in inspect(bind).get_columns("exam_versions")}
        for name, column in VERSION_COLUMNS.items():
            if name not in columns:
                op.add_column("exam_versions", column)
        versions = sa.table("exam_versions", sa.column("partial_scoring_formula", sa.JSON()), sa.column("ranking_rule", sa.JSON()))
        op.execute(versions.update().where(versions.c.partial_scoring_formula.is_(None)).values(partial_scoring_formula={"correct_fraction":"equal","incorrect_fraction":"equal","minimum":"negative_marks"}))
        op.execute(versions.update().where(versions.c.ranking_rule.is_(None)).values(ranking_rule=["score_desc","incorrect_asc","completion_time_asc","submitted_at_asc","shared_rank"]))
    existing = set(inspect(bind).get_table_names())
    for table in TABLES:
        if table.name not in existing:
            table.create(bind=bind, checkfirst=True)

def downgrade() -> None:
    bind = op.get_bind()
    existing = set(inspect(bind).get_table_names())
    for table in reversed(TABLES):
        if table.name in existing:
            table.drop(bind=bind, checkfirst=True)
    if "exam_versions" in existing:
        columns = {item["name"] for item in inspect(bind).get_columns("exam_versions")}
        for name in reversed(VERSION_COLUMNS):
            if name in columns:
                op.drop_column("exam_versions", name)
