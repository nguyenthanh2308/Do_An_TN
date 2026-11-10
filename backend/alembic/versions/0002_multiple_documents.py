"""Add selected-document associations without replacing legacy primary sources.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table, parent_column, parent_table in (
        ("job_documents", "job_id", "generation_jobs"),
        ("exam_documents", "exam_id", "exams"),
    ):
        op.create_table(
            table,
            sa.Column(parent_column, postgresql.UUID(as_uuid=True), nullable=False),
            sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
            sa.ForeignKeyConstraint([parent_column], [parent_table + ".id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
            sa.PrimaryKeyConstraint(parent_column, "document_id"),
        )
        op.create_index("ix_" + table + "_document_id", table, ["document_id"])
        op.execute(sa.text(
            f"INSERT INTO {table} ({parent_column}, document_id) SELECT id, document_id FROM {parent_table}"
        ))


def downgrade() -> None:
    op.drop_table("exam_documents")
    op.drop_table("job_documents")
