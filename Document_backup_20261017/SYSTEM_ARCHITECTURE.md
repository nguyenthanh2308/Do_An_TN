# HỆ THỐNG SINH ĐỀ THI TỰ ĐỘNG VÀ CÂU TRẢ LỜI SỬ DỤNG RAG VÀ GEMINI FREE TIER
> **Tài liệu Kiến trúc & Ngữ cảnh Kỹ thuật Toàn diện dành cho AI Agent & Kỹ sư Phần mềm**  
> **Phiên bản:** 1.1 (Đồng bộ chuẩn hóa theo SRS v1.2 & Tài liệu Thiết kế Hệ thống)  
> **Mục đích:** Cung cấp ngữ cảnh chi tiết, chính xác, không mơ hồ để AI (Claude, GPT, Gemini, Coding Assistants) có thể đọc hiểu 100% hệ thống, tự động sinh code, viết test và xây dựng toàn bộ dự án từ Frontend, Backend, Database đến RAG Pipeline.

---

## 1. TỔNG QUAN HỆ THỐNG & RANH GIỚI PHẠM VI (SYSTEM BOUNDARIES)

### 1.1. Mục tiêu cốt lõi
Hệ thống là ứng dụng web hỗ trợ giảng viên soạn đề thi bán tự động:
1. Giảng viên tải lên tài liệu học liệu (đề cương, bài giảng) định dạng `.pdf`, `.docx`, `.txt`.
2. Hệ thống trích xuất văn bản thuần, chia nhỏ thành các phân đoạn (chunking), tạo vector embedding 768 chiều và lưu vào **ChromaDB**.
3. Khi giảng viên cấu hình đề thi (số lượng câu, tỷ lệ phân bổ theo 3 mức năng lực Trung bình / Khá / Giỏi, loại câu hỏi):
   - Hệ thống truy xuất các đoạn văn bản ngữ cảnh liên quan nhất qua Cosine similarity.
   - Nhóm câu hỏi theo bậc nhận thức Bloom và gọi **Gemini Flash LLM (Free Tier)** theo cơ chế **Batch Prompting** để sinh câu hỏi và đáp án chi tiết.
   - Từng câu hỏi **bắt buộc** phải có bằng chứng trích dẫn nguyên văn (`evidence_quote`) và liên kết ngược về đoạn nguồn (`question_sources`).
4. Giảng viên xem lại, chỉnh sửa thủ công nếu cần và xuất đề thi ra file `.pdf`, `.docx` hoặc `.json`.

### 1.2. Ranh giới khép kín (Strict Negative Constraints - TUYỆT ĐỐI KHÔNG LÀM)
* **KHÔNG** sử dụng, không truy xuất, không tích hợp bất kỳ ngân hàng câu hỏi có sẵn hoặc dữ liệu đề thi bên ngoài nào. Mọi câu hỏi phải sinh mới từ học liệu.
* **KHÔNG** thực hiện OCR cho tài liệu scan. Nếu không trích xuất được text $\rightarrow$ Đánh dấu `EXTRACTION_FAILED` và dừng lại.
* **KHÔNG** làm tính năng tự động chấm điểm bài thi của học sinh.
* **KHÔNG** tích hợp LMS (Canvas, Moodle, Google Classroom,...).
* **KHÔNG** xử lý câu hỏi dựa trên hình ảnh, đồ thị phức tạp.
* **KHÔNG** dùng bất kỳ AI provider nào khác ngoài **Gemini Developer API Free Tier** (Không OpenAI, không DeepSeek, không Pinecone, không Local LLM/Ollama).

---

## 2. STACK CÔNG NGHỆ & MÔI TRƯỜNG TRIỂN KHAI

| Tầng / Thành phần | Công nghệ / Thư viện | Chi tiết cấu hình & Ràng buộc |
| :--- | :--- | :--- |
| **Frontend** | Next.js (App Router), TypeScript, Tailwind CSS | Chạy trên Node.js v24. Gọi Backend qua REST API, quản lý token JWT ở header, polling tiến trình qua job_id. |
| **Backend API** | Python 3.11, FastAPI, Pydantic V2, Uvicorn | Cấu trúc phân tầng (Routers, Services, Repositories). Quản lý tiến trình ngầm bằng `FastAPI.BackgroundTasks`. |
| **Relational DB** | PostgreSQL 18 | Port 5432. Quản lý toàn vẹn dữ liệu: users, documents, document_chunks, exams, questions, answers, question_sources, generation_jobs. |
| **Vector DB** | ChromaDB (In-process Persistent) | Lưu trữ vector embedding cục bộ tại `./data/chroma`. Distance metric: `cosine`. Dimension: `768`. |
| **AI - Embedding** | Gemini Embedding API | Model: `text-embedding-004` (hoặc Gemini embedding tương đương). Cố định `output_dimensionality = 768`. |
| **AI - Generation** | Gemini Flash Model (Free Tier) | Gọi qua `google-genai` SDK với `response_mime_type="application/json"`. |
| **File Extraction** | `pypdf`, `pdfplumber`, `python-docx` | Đọc text thuần từ file tải lên lưu trong `./data/uploads/`. |

### 2.1. Biến môi trường Backend (`.env`)
```env
# Database Configuration
DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/exam_rag_db

# Security & JWT
JWT_SECRET_KEY=your-super-secret-key-at-least-32-chars
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# Gemini Developer API (Free Tier)
GEMINI_API_KEY=AIzaSy...
GEMINI_GENERATION_MODEL=gemini-1.5-flash
GEMINI_EMBEDDING_MODEL=text-embedding-004
GEMINI_EMBEDDING_DIMENSION=768

# System Paths & Limits
CHROMA_PERSIST_DIR=./data/chroma
UPLOAD_DIR=./data/uploads
MAX_UPLOAD_SIZE_MB=20
```

---

## 3. CƠ SỞ DỮ LIỆU QUAN HỆ (POSTGRESQL 18 DDL SCHEMA)

```sql
-- Kích hoạt extension UUID
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- 1. Bảng users
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    role VARCHAR(50) NOT NULL DEFAULT 'teacher' CHECK (role IN ('teacher', 'admin')),
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

-- 2. Bảng documents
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

-- 3. Bảng document_chunks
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

-- 4. Bảng generation_jobs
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

-- 5. Bảng exams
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

-- 6. Bảng questions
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

-- 7. Bảng question_sources (Liên kết N-N: 1 câu hỏi trích từ 1 hoặc nhiều chunks)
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

-- 8. Bảng answers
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

## 4. BỘ ĐẶC TẢ CHI TIẾT CÁC ĐIỂM NGHẼN & GIẢI PHÁP KỸ THUẬT (CRITICAL RESOLUTIONS)

### Điểm nghẽn 1: Giới hạn 15 RPM của Gemini Free Tier vs NFR1.2 ($p95 \le 30s$)
* **Vấn đề:** Đề thi 20 câu hỏi nếu sinh từng câu sẽ tốn 20 calls $\rightarrow$ Gây lỗi `HTTP 429` (vượt 15 RPM) và thời gian sinh kéo dài $> 60s$.
* **Giải pháp:** **Batch Prompting phân theo thang Bloom (3 requests duy nhất)**:
  1. Request 1: Sinh toàn bộ câu hỏi **Trung bình** (`Remember`, `Understand`).
  2. Request 2: Sinh toàn bộ câu hỏi **Khá** (`Apply`, `Analyze`).
  3. Request 3: Sinh toàn bộ câu hỏi **Giỏi** (`Evaluate`, `Create`).
* **Hiệu quả:** Tiêu tốn đúng 3 calls/đề, thời gian phản hồi đạt 12 – 20s, hoàn toàn không chạm trần 15 RPM.

### Điểm nghẽn 2: Tokenizer Offline cho khâu Chunking
* **Vấn đề:** Gemini không phát hành thư viện tokenizer local riêng biệt. Gọi `countTokens` API cho từng đoạn văn lúc upload sẽ tiêu diệt quota 15 RPM ngay lập tức.
* **Giải pháp:** Cắt văn bản 100% offline bằng chiến lược Heuristic 3 cấp độ:
  - Tách đoạn văn (`\n\n`), tách câu (`.`, `!`, `?`), tách từ.
  - Ánh xạ độ dài: 1 token $\approx$ 3.5 ký tự tiếng Việt.
  - Mục tiêu: 800 token ($\approx 2800$ chars), tối đa 900 token, overlap 150 token ($\approx 500$ chars).

### Điểm nghẽn 3: Kiểm soát ảo giác & Chốt chặn dừng sớm (Stopping Condition)
* **Vấn đề:** Tài liệu tải lên quá ngắn hoặc tìm kiếm RAG không ra đủ nội dung, LLM sẽ tự bịa kiến thức nền (hallucination).
* **Giải pháp:**
  1. Sau khi truy vấn ChromaDB với `top_k = 8`, nếu số chunk liên quan hợp lệ $< 3$ chunks $\rightarrow$ Dừng ngay lập tức, chuyển job sang `INSUFFICIENT_EVIDENCE`, không gọi LLM.
  2. Bất kỳ câu hỏi nào trả về từ LLM phải có chuỗi `evidence_quote`. Backend chạy hàm kiểm tra xem chuỗi này có thực sự nằm trong văn bản của chunk nguồn hay không. Nếu không $\rightarrow$ Gửi repair prompt duy nhất 1 lần.

### Điểm nghẽn 4: Thuật toán Retry Exponential Backoff & Hàng đợi
* **Vấn đề:** Dịch vụ Free Tier có thể gặp đột biến 429 hoặc 5xx.
* **Giải pháp:**
  - Retry tối đa 3 lần sau 2s, 8s, 32s.
  - Tôn trọng header `Retry-After`.
  - Giới hạn concurrency `asyncio.Semaphore(1)` tại service gọi Gemini để các jobs không tranh chấp quota của nhau.

---

## 5. HỢP ĐỒNG DỮ LIỆU JSON (LLM INPUT/OUTPUT CONTRACT)

### 5.1. System Prompt Template cho Gemini Flash
```text
Bạn là chuyên gia khảo thí sư phạm. Nhiệm vụ của bạn là sinh câu hỏi thi CHỈ DỰA TRÊN ngữ cảnh học liệu được cung cấp dưới đây.
TUYỆT ĐỐI KHÔNG dùng kiến thức bên ngoài văn bản.
TUYỆT ĐỐI KHÔNG bịa đặt thông tin.

Mức năng lực yêu cầu: {ability_level}
Thang nhận thức Bloom cho phép: {allowed_bloom_levels}
Số lượng câu hỏi cần sinh: {batch_size}
Loại câu hỏi: {question_type}

Dưới đây là các đoạn học liệu kèm ID:
---
{context_chunks_with_ids}
---

Yêu cầu định dạng đầu ra: Trả về duy nhất một mảng JSON tuân thủ schema quy định, không kèm theo bất kỳ văn bản giải thích nào khác.
```

### 5.2. JSON Output Schema của LLM
```json
[
  {
    "stem": "Nội dung câu hỏi...",
    "type": "trac_nghiem",
    "ability_level": "trung_binh",
    "bloom_level": "Remember",
    "options": [
      {"order": 1, "text": "Phương án A", "is_correct": false},
      {"order": 2, "text": "Phương án B", "is_correct": true},
      {"order": 3, "text": "Phương án C", "is_correct": false},
      {"order": 4, "text": "Phương án D", "is_correct": false}
    ],
    "explanation": "Giải thích vì sao phương án B đúng...",
    "rubric": null,
    "sources": [
      {
        "chunk_id": "8f3d1b2e-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
        "evidence_quote": "Đoạn trích nguyên văn chính xác từ chunk làm căn cứ..."
      }
    ]
  }
]
```

---

## 6. ĐẶC TẢ RESTFUL API ENDPOINTS (`/api/v1`)

### 6.1. Authentication (`/api/v1/auth`)
* `POST /login`: Nhận `{email, password}` $\rightarrow$ Trả `{access_token, token_type: "bearer", role}`.

### 6.2. Document Management (`/api/v1/documents`)
* `POST /upload`: Multipart form file (`.pdf`, `.docx`, `.txt`, max 20MB) $\rightarrow$ Trả `202 Accepted` kèm `document_id`. Kích hoạt task chạy ngầm trích xuất text, chia chunk và lập chỉ mục ChromaDB.
* `GET /`: Lấy danh sách tài liệu của user kèm trạng thái (`PROCESSING`, `READY`, `EXTRACTION_FAILED`, `ERROR`).
* `GET /{id}/chunks`: Lấy danh sách chunks kèm trích dẫn văn bản (dành cho việc đối chiếu).

### 6.3. Generation Jobs (`/api/v1/generation-jobs`)
* `POST /`: Tạo yêu cầu sinh đề thi.
  ```json
  {
    "document_id": "uuid",
    "idempotency_key": "unique-client-key-123",
    "total_questions": 20,
    "ability_distribution": {
      "trung_binh": 40,
      "kha": 40,
      "gioi": 20
    },
    "question_type": "trac_nghiem"
  }
  ```
  Trả về: `202 Accepted` kèm `job_id`.
* `GET /{id}`: Thăm dò trạng thái tiến trình:
  ```json
  {
    "job_id": "uuid",
    "status": "RUNNING",
    "progress_percent": 65,
    "valid_count": 13,
    "failed_count": 0,
    "error_code": null
  }
  ```
* `POST /{id}/cancel`: Hủy tiến trình đang thực hiện.

### 6.4. Exam Management (`/api/v1/exams`)
* `GET /{id}`: Lấy toàn bộ đề thi, gồm danh sách câu hỏi, các lựa chọn, đáp án, lời giải thích và bằng chứng trích dẫn `question_sources`.
* `PUT /{id}`: Giảng viên cập nhật thủ công đề thi (sửa câu hỏi, đổi đáp án, đổi mức năng lực).
* `GET /{id}/export?format=docx|pdf|json`: Xuất file đề thi hoàn chỉnh.

---

## 7. HƯỚNG DẪN DÀNH CHO AI AGENT KHI SINH MÃ NGUỒN (AI DEVELOPER DIRECTIVES)
1. **Tuyệt đối tuân thủ tên bảng và cột** trong Schema PostgreSQL ở Mục 3. Không tự ý thêm bớt cột làm sai lệch ma trận truy vết.
2. **Không gọi API Gemini trực tiếp từ Frontend.** Mọi tương tác AI đều thông qua FastAPI Services.
3. **Chunking Idempotency:** Trước khi insert vào `document_chunks` và `ChromaDB`, luôn kiểm tra `content_sha256` để tránh nhân bản dữ liệu khi người dùng retry indexing.
4. **Clean Code & Error Envelope:** Mọi lỗi API đều trả về dạng:
   ```json
   {
     "code": "INSUFFICIENT_EVIDENCE",
     "message": "Tài liệu không đủ ngữ cảnh để sinh đề thi theo yêu cầu.",
     "details": null
   }
   ```
