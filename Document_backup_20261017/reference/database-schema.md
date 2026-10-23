# Đặc tả Cơ sở Dữ liệu Quan hệ (PostgreSQL 18 DDL Schema)

## 1. Tổng quan
Hệ thống sử dụng **PostgreSQL 18** làm cơ sở dữ liệu quan hệ quản lý người dùng, tài liệu học liệu, các đoạn phân đoạn (chunks), tiến trình sinh câu hỏi, đề thi và ma trận liên kết truy vết nguồn (`question_sources`).

---

## 2. Kịch bản Khởi tạo DDL (Schema Definition)

```sql
-- Kích hoạt extension hỗ trợ UUID
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Bảng users: Quản lý người dùng hệ thống (Giảng viên, Quản trị viên)
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'teacher' CHECK (role IN ('teacher', 'admin')),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- 2. Bảng documents: Lưu trữ siêu dữ liệu của file tài liệu học liệu tải lên
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(255) NOT NULL,
    file_type VARCHAR(20) NOT NULL CHECK (file_type IN ('pdf', 'docx', 'txt')),
    file_path VARCHAR(500) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    content_sha256 VARCHAR(64) NOT NULL,
    page_count INT DEFAULT 0,
    status VARCHAR(50) NOT NULL DEFAULT 'PROCESSING' CHECK (status IN ('PROCESSING', 'READY', 'EXTRACTION_FAILED', 'ERROR')),
    extraction_error TEXT NULL,
    uploaded_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    indexed_at TIMESTAMP WITH TIME ZONE NULL,
    deleted_at TIMESTAMP WITH TIME ZONE NULL
);
CREATE INDEX idx_documents_owner ON documents(owner_id);
CREATE INDEX idx_documents_sha256 ON documents(content_sha256);

-- 3. Bảng document_chunks: Lưu trữ từng đoạn văn bản đã chia nhỏ sau khi tiền xử lý
CREATE TABLE document_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index INT NOT NULL,
    content TEXT NOT NULL,
    token_count INT NOT NULL,
    page_start INT NULL,
    page_end INT NULL,
    char_start INT NOT NULL,
    char_end INT NOT NULL,
    content_sha256 VARCHAR(64) NOT NULL,
    vector_id VARCHAR(255) NOT NULL,
    embedding_model VARCHAR(100) NOT NULL,
    embedding_dimension INT NOT NULL DEFAULT 768,
    indexed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_chunks_document ON document_chunks(document_id);
CREATE UNIQUE INDEX uq_chunk_doc_hash ON document_chunks(document_id, content_sha256);

-- 4. Bảng generation_jobs: Quản lý trạng thái và tiến trình sinh câu hỏi ngầm
CREATE TABLE generation_jobs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    idempotency_key VARCHAR(100) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'QUEUED' CHECK (status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'PARTIAL_FAILED', 'FAILED', 'CANCELLED')),
    progress_percent INT NOT NULL DEFAULT 0,
    requested_count INT NOT NULL,
    valid_count INT NOT NULL DEFAULT 0,
    failed_count INT NOT NULL DEFAULT 0,
    provider_model VARCHAR(100) NOT NULL,
    attempt_count INT NOT NULL DEFAULT 0,
    error_code VARCHAR(100) NULL,
    error_message TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE NULL,
    CONSTRAINT uq_owner_idempotency UNIQUE(owner_id, idempotency_key)
);
CREATE INDEX idx_jobs_owner_status ON generation_jobs(owner_id, status);

-- 5. Bảng exams: Quản lý thông tin chung của đề thi
CREATE TABLE exams (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    owner_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    document_id UUID NOT NULL REFERENCES documents(id) ON DELETE RESTRICT,
    job_id UUID NULL REFERENCES generation_jobs(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL,
    total_questions INT NOT NULL,
    ability_distribution JSONB NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_exams_owner ON exams(owner_id);

-- 6. Bảng questions: Lưu trữ các câu hỏi thuộc đề thi
CREATE TABLE questions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    exam_id UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,
    question_type VARCHAR(30) NOT NULL CHECK (question_type IN ('trac_nghiem', 'tu_luan', 'dien_khuyet')),
    ability_level VARCHAR(30) NOT NULL CHECK (ability_level IN ('trung_binh', 'kha', 'gioi')),
    bloom_level VARCHAR(50) NOT NULL CHECK (bloom_level IN ('Remember', 'Understand', 'Apply', 'Analyze', 'Evaluate', 'Create')),
    stem TEXT NOT NULL,
    order_index INT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_questions_exam ON questions(exam_id);

-- 7. Bảng question_sources: Ma trận liên kết N-N phục vụ truy vết nguồn học liệu
CREATE TABLE question_sources (
    question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    chunk_id UUID NOT NULL REFERENCES document_chunks(id) ON DELETE RESTRICT,
    evidence_start INT NOT NULL,
    evidence_end INT NOT NULL,
    evidence_quote TEXT NOT NULL,
    retrieval_score FLOAT NULL,
    PRIMARY KEY (question_id, chunk_id, evidence_start)
);
CREATE INDEX idx_qs_chunk ON question_sources(chunk_id);

-- 8. Bảng answers: Lưu trữ đáp án và hướng dẫn giải thích của câu hỏi
CREATE TABLE answers (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    question_id UUID NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    answer_text TEXT NOT NULL,
    is_correct BOOLEAN NULL,
    option_order INT NULL,
    explanation TEXT NULL,
    rubric_json JSONB NULL
);
CREATE INDEX idx_answers_question ON answers(question_id);
```

---

## 3. Bảng Tham chiếu Các Khóa Ngoại & Hành vi Xóa (Foreign Key Cascades)

| Khóa ngoại | Bảng cha | Bảng con | On Delete | Ý nghĩa nghiệp vụ |
| :--- | :--- | :--- | :--- | :--- |
| `documents.owner_id` | `users` | `documents` | `CASCADE` | Xóa tài khoản sẽ xóa toàn bộ tài liệu thuộc sở hữu |
| `document_chunks.document_id` | `documents` | `document_chunks` | `CASCADE` | Xóa tài liệu sẽ xóa mọi phân đoạn chunk tương ứng |
| `exams.document_id` | `documents` | `exams` | `RESTRICT` | Không được xóa tài liệu nếu đang có đề thi liên kết |
| `exams.job_id` | `generation_jobs` | `exams` | `SET NULL` | Xóa nhật ký job không làm mất đề thi đã tạo |
| `questions.exam_id` | `exams` | `questions` | `CASCADE` | Xóa đề thi sẽ xóa toàn bộ câu hỏi bên trong |
| `question_sources.chunk_id` | `document_chunks` | `question_sources` | `RESTRICT` | Bảo vệ toàn vẹn: Không xóa chunk khi đang là nguồn căn cứ của câu hỏi |
| `answers.question_id` | `questions` | `answers` | `CASCADE` | Xóa câu hỏi sẽ xóa đáp án kèm theo |
