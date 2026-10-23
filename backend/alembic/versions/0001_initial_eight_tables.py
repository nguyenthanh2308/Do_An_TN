"""0001_initial_eight_tables

Revision ID: 0001
Revises: 
Create Date: 2026-10-22 10:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. users table
    op.create_table(
        'users',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('full_name', sa.String(length=255), nullable=False),
        sa.Column('role', sa.String(length=50), server_default=sa.text("'teacher'"), nullable=False),
        sa.Column('must_change_password', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('credential_version', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("role IN ('teacher', 'admin')", name='check_user_role'),
        sa.CheckConstraint('credential_version >= 1', name='check_credential_version'),
        sa.PrimaryKeyConstraint('id', name='pk_users')
    )
    op.create_index('ix_users_email', 'users', ['email'], unique=True)

    # 2. documents table
    op.create_table(
        'documents',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('file_type', sa.String(length=20), nullable=False),
        sa.Column('file_path', sa.String(length=500), nullable=False),
        sa.Column('file_size_bytes', sa.BigInteger(), nullable=False),
        sa.Column('content_sha256', sa.String(length=64), nullable=False),
        sa.Column('page_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'PROCESSING'"), nullable=False),
        sa.Column('extraction_error', sa.Text(), nullable=True),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('indexed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("file_type IN ('pdf', 'docx', 'txt')", name='check_doc_file_type'),
        sa.CheckConstraint('file_size_bytes > 0 AND file_size_bytes <= 20971520', name='check_doc_file_size'),
        sa.CheckConstraint('page_count >= 0', name='check_doc_page_count'),
        sa.CheckConstraint("status IN ('PROCESSING', 'READY', 'EXTRACTION_FAILED', 'ERROR')", name='check_doc_status'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name='fk_documents_owner_id', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name='pk_documents')
    )
    op.create_index('ix_documents_owner_id', 'documents', ['owner_id'], unique=False)
    op.create_index('ix_documents_content_sha256', 'documents', ['content_sha256'], unique=False)
    op.create_index('ix_documents_deleted_at', 'documents', ['deleted_at'], unique=False)
    op.create_index(
        'uq_documents_owner_content_not_deleted',
        'documents',
        ['owner_id', 'content_sha256'],
        unique=True,
        postgresql_where=sa.text('deleted_at IS NULL')
    )

    # 3. document_chunks table
    op.create_table(
        'document_chunks',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('chunk_index', sa.Integer(), nullable=False),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column('token_count', sa.Integer(), nullable=False),
        sa.Column('token_count_is_estimate', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('page_start', sa.Integer(), nullable=True),
        sa.Column('page_end', sa.Integer(), nullable=True),
        sa.Column('char_start', sa.Integer(), nullable=False),
        sa.Column('char_end', sa.Integer(), nullable=False),
        sa.Column('content_sha256', sa.String(length=64), nullable=False),
        sa.Column('vector_id', sa.String(length=255), nullable=False),
        sa.Column('embedding_model', sa.String(length=100), nullable=False),
        sa.Column('embedding_dimension', sa.Integer(), server_default=sa.text('768'), nullable=False),
        sa.Column('indexed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint('token_count > 0', name='check_chunk_token_count'),
        sa.CheckConstraint('char_start >= 0', name='check_chunk_char_start'),
        sa.CheckConstraint('char_end > char_start', name='check_chunk_char_end'),
        sa.CheckConstraint('embedding_dimension = 768', name='check_chunk_dimension'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name='fk_chunks_document_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_document_chunks'),
        sa.UniqueConstraint('document_id', 'chunk_index', name='uq_chunks_document_index'),
        sa.UniqueConstraint('vector_id', name='uq_chunks_vector_id')
    )
    op.create_index('ix_document_chunks_document_id', 'document_chunks', ['document_id'], unique=False)
    op.create_index('ix_document_chunks_vector_id', 'document_chunks', ['vector_id'], unique=True)

    # 4. generation_jobs table
    op.create_table(
        'generation_jobs',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('idempotency_key', sa.String(length=100), nullable=False),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'QUEUED'"), nullable=False),
        sa.Column('progress_percent', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('requested_count', sa.Integer(), nullable=False),
        sa.Column('valid_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('failed_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('provider_model', sa.String(length=100), nullable=False),
        sa.Column('attempt_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('error_code', sa.String(length=100), nullable=True),
        sa.Column('error_message', sa.Text(), nullable=True),
        sa.Column('request_config', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('request_hash', sa.String(length=64), nullable=False),
        sa.Column('checkpoint_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('cancel_requested_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_retry_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('repair_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'PARTIAL_FAILED', 'FAILED', 'CANCELLED')", name='check_job_status'),
        sa.CheckConstraint('progress_percent BETWEEN 0 AND 100', name='check_job_progress'),
        sa.CheckConstraint('requested_count BETWEEN 1 AND 50', name='check_job_requested_count'),
        sa.CheckConstraint('valid_count >= 0', name='check_job_valid_count'),
        sa.CheckConstraint('failed_count >= 0', name='check_job_failed_count'),
        sa.CheckConstraint('valid_count + failed_count <= requested_count', name='check_job_counts_sum'),
        sa.CheckConstraint('attempt_count >= 0', name='check_job_attempt_count'),
        sa.CheckConstraint('repair_count >= 0', name='check_job_repair_count'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name='fk_jobs_document_id', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name='fk_jobs_owner_id', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name='pk_generation_jobs'),
        sa.UniqueConstraint('owner_id', 'idempotency_key', name='uq_jobs_owner_idempotency')
    )
    op.create_index('ix_generation_jobs_owner_id', 'generation_jobs', ['owner_id'], unique=False)
    op.create_index('ix_generation_jobs_document_id', 'generation_jobs', ['document_id'], unique=False)
    op.create_index('ix_generation_jobs_idempotency_key', 'generation_jobs', ['idempotency_key'], unique=False)

    # 5. exams table
    op.create_table(
        'exams',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('owner_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('document_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('job_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('total_questions', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('ability_distribution', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('review_status', sa.String(length=30), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('total_questions >= 0', name='check_exam_total_questions'),
        sa.CheckConstraint("review_status IN ('DRAFT', 'REVIEWED')", name='check_exam_review_status'),
        sa.ForeignKeyConstraint(['document_id'], ['documents.id'], name='fk_exams_document_id', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['job_id'], ['generation_jobs.id'], name='fk_exams_job_id', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name='fk_exams_owner_id', ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id', name='pk_exams')
    )
    op.create_index('ix_exams_owner_id', 'exams', ['owner_id'], unique=False)
    op.create_index('ix_exams_document_id', 'exams', ['document_id'], unique=False)
    op.create_index('ix_exams_job_id', 'exams', ['job_id'], unique=False)

    # 6. questions table
    op.create_table(
        'questions',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('exam_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('question_type', sa.String(length=30), nullable=False),
        sa.Column('ability_level', sa.String(length=30), nullable=False),
        sa.Column('bloom_level', sa.String(length=50), nullable=False),
        sa.Column('stem', sa.Text(), nullable=False),
        sa.Column('order_index', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("question_type IN ('MCQ', 'TRUE_FALSE', 'FILL_BLANK', 'ESSAY')", name='check_question_type'),
        sa.CheckConstraint("ability_level IN ('trung_binh', 'kha', 'gioi')", name='check_question_ability_level'),
        sa.CheckConstraint("bloom_level IN ('Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create')", name='check_question_bloom_level'),
        sa.CheckConstraint('order_index >= 1', name='check_question_order_index'),
        sa.ForeignKeyConstraint(['exam_id'], ['exams.id'], name='fk_questions_exam_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_questions'),
        sa.UniqueConstraint('exam_id', 'order_index', name='uq_questions_exam_order')
    )
    op.create_index('ix_questions_exam_id', 'questions', ['exam_id'], unique=False)

    # 7. question_sources table (COMPOSITE PRIMARY KEY 4 FIELDS)
    op.create_table(
        'question_sources',
        sa.Column('question_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('chunk_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('evidence_start', sa.Integer(), nullable=False),
        sa.Column('evidence_end', sa.Integer(), nullable=False),
        sa.Column('evidence_quote', sa.Text(), nullable=False),
        sa.Column('retrieval_score', sa.Float(), nullable=True),
        sa.CheckConstraint('evidence_start >= 0', name='check_source_evidence_start'),
        sa.CheckConstraint('evidence_end > evidence_start', name='check_source_evidence_end'),
        sa.ForeignKeyConstraint(['chunk_id'], ['document_chunks.id'], name='fk_sources_chunk_id', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['question_id'], ['questions.id'], name='fk_sources_question_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('question_id', 'chunk_id', 'evidence_start', 'evidence_end', name='pk_question_sources')
    )
    op.create_index('ix_question_sources_chunk_id', 'question_sources', ['chunk_id'], unique=False)

    # 8. answers table
    op.create_table(
        'answers',
        sa.Column('id', postgresql.UUID(as_uuid=True), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('question_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('answer_text', sa.Text(), nullable=False),
        sa.Column('is_correct', sa.Boolean(), nullable=True),
        sa.Column('option_order', sa.Integer(), nullable=True),
        sa.Column('explanation', sa.Text(), nullable=True),
        sa.Column('rubric_json', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.CheckConstraint('option_order IS NULL OR option_order >= 1', name='check_answer_option_order'),
        sa.ForeignKeyConstraint(['question_id'], ['questions.id'], name='fk_answers_question_id', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_answers')
    )
    op.create_index('ix_answers_question_id', 'answers', ['question_id'], unique=False)
    op.create_index(
        'uq_answers_question_option_order_not_null',
        'answers',
        ['question_id', 'option_order'],
        unique=True,
        postgresql_where=sa.text('option_order IS NOT NULL')
    )


def downgrade() -> None:
    # Drop in reverse dependency order
    op.drop_table('answers')
    op.drop_table('question_sources')
    op.drop_table('questions')
    op.drop_table('exams')
    op.drop_table('generation_jobs')
    op.drop_table('document_chunks')
    op.drop_table('documents')
    op.drop_table('users')
