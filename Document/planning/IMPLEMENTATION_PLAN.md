# KẾ HOẠCH TRIỂN KHAI HỆ THỐNG SINH ĐỀ THI TỰ ĐỘNG (IMPLEMENTATION PLAN)
## Lộ trình Lát cắt Dọc (Tracer-Bullet Slices) & Tuân thủ Nguyên tắc Lập trình Cốt lõi

- **Dự án:** Hệ thống hỗ trợ sinh đề thi tự động từ học liệu theo chuẩn thang đo Bloom
- **Căn cứ kỹ thuật:** [SRS v1.4](../specifications/SRS.md) & [SYSTEM_ARCHITECTURE v1.3](../specifications/SYSTEM_ARCHITECTURE.md)
- **Quy chuẩn lập trình tham khảo:** `C:\Rules\AI_UNIVERSAL_CODING_RULES.md` (YAGNI, bảo vệ dữ liệu, Single Source of Truth, kiểm thử theo lát cắt); khi có xung đột, SRS và kiến trúc trong thư mục này là hợp đồng sản phẩm.
- **Kết quả thử kết nối ngày 21/10/2026:** `gemini-3.5-flash-lite` trả lời một prompt đơn giản; `gemini-embedding-001` trả vector 768 chiều trên mẫu thử. Đây chưa phải kiểm chứng quota Free Tier, structured output, chất lượng RAG hay benchmark. Model triển khai lấy từ `GEMINI_GENERATION_MODEL` và `GEMINI_EMBEDDING_MODEL`, cần kiểm chứng lại với project thực tế trước khi chốt.
- **File tài liệu đích:** `C:\Users\MSI\Do_An_TN\Document\planning\IMPLEMENTATION_PLAN.md`

---

## 1. NGUYÊN TẮC CỐT LÕI & RÀNG BUỘC KIẾN TRÚC

### 1.1. Tuân thủ AI Universal Coding Rules
1. **Kiểm tra quyền sở hữu (Authorization & Data Isolation):**
   - Mọi thao tác truy vấn, đọc, ghi, cập nhật, xóa trên `documents`, `generation_jobs`, `exams`, `questions`, `answers` đều phải xác thực `owner_id` từ token/session của người dùng hiện tại.
   - Tuyệt đối không tin tưởng `owner_id` hoặc client-provided IDs trong body/params để cấp quyền.
   - Vector query trên ChromaDB bắt buộc pre-filter `owner_id` và `document_id`; sau truy xuất đối chiếu lại chunk với PostgreSQL trước khi dùng làm bằng chứng.
2. **Toàn vẹn dữ liệu & Giao dịch nguyên tử (Data Integrity & Atomic Transactions):**
   - PostgreSQL 18 là **Single Source of Truth** duy nhất; ChromaDB là index phái sinh có thể tái tạo (rebuildable).
   - Mỗi lần lưu một batch đã kiểm chứng, cập nhật exam, questions, answers, question_sources, counters và checkpoint trong cùng một DB transaction ngắn; không giữ transaction trong lúc chờ Gemini.
   - Sử dụng Soft Delete (`deleted_at`) cho `documents`; không xóa cứng các chunks đang được `question_sources` tham chiếu.
   - Không để lại bản ghi mồ côi (orphaned records); định nghĩa khóa ngoại và ràng buộc toàn vẹn rõ ràng.
3. **Quản lý bất đồng bộ & Điều phối tài nguyên (Concurrency & Rate Limiting):**
   - Chạy 1 tiến trình backend FastAPI duy nhất (`Uvicorn workers=1`), dùng `FastAPI.BackgroundTasks`.
   - Giới hạn Provider Concurrency = 1 request đồng thời cho cả Generation và Embedding bằng `asyncio.Semaphore(1)`.
   - Tối đa 1 job thế hệ ở trạng thái `RUNNING` trong hệ thống demo.
   - Khi restart, chuyển job RUNNING còn dang dở thành FAILED hoặc PARTIAL_FAILED theo số câu đã lưu và gán `PROCESS_INTERRUPTED` vào error_code; không tự tiếp tục job cũ. Thử lại/sinh bù tạo job mới với Idempotency-Key mới, giữ kết quả cũ và tránh sinh trùng slot.
4. **Tracer-Bullet Strategy (Lát cắt dọc):**
   - Mỗi giai đoạn hoàn thiện một luồng chạy xuyên suốt từ Database $\to$ Backend Domain/Service $\to$ API $\to$ Test, đảm bảo tích hợp sớm và phản hồi nhanh thay vì xây dựng theo từng tầng ngang cô lập.

### 1.2. Ranh giới sản phẩm và điều kiện chuyển phase
- Chỉ sinh **câu hỏi mới** từ học liệu do giảng viên cung cấp; không tích hợp hay dùng ngân hàng câu hỏi/đề cũ làm nguồn prompt.
- Không triển khai chấm điểm tự động, OCR tài liệu scan, LMS, hay câu hỏi cần phân tích hình ảnh/sơ đồ phức tạp. Phân cấp tiểu học/THCS/THPT là hướng phát triển sau, không nằm trong bản demo này.
- BE/FE được xây với adapter Gemini cấu hình được và mock cho test nghiệp vụ. Khi nối BE với Gemini ở P2-T3/P4-T2, chạy smoke test tối thiểu để xác nhận generation, structured output và embedding 768 chiều. Sau khi BE/FE hoàn chỉnh, chạy bộ kiểm thử end-to-end và đo quota Free Tier, chất lượng, độ trễ trên project thực tế. Một request thử ngày 21/10/2026 không thay cho kiểm thử hệ thống.
- Mỗi ticket phải có test/AC tương ứng trước khi chuyển ticket phụ thuộc. Các mục tiêu p95 và chất lượng nội dung là mục tiêu đo, chưa được coi là đã đạt.

---

## 2. KIẾN TRÚC CÔNG NGHỆ CHUẨN HÓA

```mermaid
flowchart TD
    subgraph Frontend["Frontend (Next.js 15+ / TypeScript / Tailwind CSS)"]
        UI_Upload["Upload & Dashboard Học liệu"]
        UI_Matrix["Cấu hình Ma trận Bloom & Job"]
        UI_Review["Giao diện Soát xét DRAFT -> REVIEWED"]
        UI_Export["Xuất bản Đề thi (PDF / DOCX)"]
    end

    subgraph Backend["Backend (FastAPI / Python 3.12+ / Single Worker)"]
        API_Gateway["API Routers (Auth, Docs, Jobs, Exams)"]
        BG_Tasks["FastAPI BackgroundTasks & Semaphore(1)"]
        Ingest_Service["Ingestion & Chunking Service"]
        RAG_Engine["RAG Retrieval & Token Budget Engine"]
        Gen_Service["Generation & Pydantic Validation Service"]
        Exam_Service["Exam & Review Workflow Service"]
    end

    subgraph Storage["Kho lưu trữ & nhà cung cấp AI"]
        PG[("PostgreSQL 18 (8 Bảng - Source of Truth)")]
        Chroma[("ChromaDB PersistentClient (768-dim, Cosine)")]
        Google_AI["Gemini Developer API Free Tier\n(model ID qua cấu hình)"]
    end

    UI_Upload --> API_Gateway
    UI_Matrix --> API_Gateway
    UI_Review --> API_Gateway
    UI_Export --> API_Gateway

    API_Gateway --> Ingest_Service
    API_Gateway --> BG_Tasks
    BG_Tasks --> Ingest_Service
    BG_Tasks --> Gen_Service

    Ingest_Service --> PG
    Ingest_Service --> Google_AI
    Ingest_Service --> Chroma

    Gen_Service --> RAG_Engine
    RAG_Engine --> Chroma
    RAG_Engine --> PG
    Gen_Service --> Google_AI
    Gen_Service --> PG
    Exam_Service --> PG
```

---

## 3. LỘ TRÌNH TRIỂN KHAI CHI TIẾT (7 PHASES)

### PHASE 1: Project Scaffold, Database DDL/Migration, xác thực & môi trường
**Mục tiêu:** Thiết lập cấu trúc dự án, kết nối DB, DDL 8 bảng PostgreSQL theo thiết kế đã được GVHD chốt, xác thực và cấu hình môi trường.

#### Ticket P1-T1: Backend & Frontend Workspace Scaffold
- **Blocked by:** Không.
- **Deliverables:**
  - Cấu trúc thư mục monorepo/polyrepo: `backend/` (FastAPI), `frontend/` (Next.js).
  - `backend/pyproject.toml` hoặc `requirements.txt` (FastAPI, Pydantic v2, SQLAlchemy 2, asyncpg, Alembic, ChromaDB, pdfplumber, python-docx, httpx và thư viện PDF export khi tới P5).
  - `backend/app/core/config.py` nạp `DATABASE_URL`, `GEMINI_API_KEY`, `GEMINI_GENERATION_MODEL`, `GEMINI_EMBEDDING_MODEL`, `EMBEDDING_DIMENSION=768`, `JWT_SECRET` từ môi trường; secret không được trả về API/log.
  - `.env.example` và `.gitignore` bảo vệ tuyệt đối secrets.
- **Tiêu chí chấp nhận (AC):**
  1. Backend khởi động thành công với `uvicorn app.main:app --workers 1`.
  2. Endpoint `GET /health` trả về `200 OK` cùng thông tin version và database status.

#### Ticket P1-T2: PostgreSQL 18 Migration - 8 Bảng Chuẩn
- **Blocked by:** P1-T1.
- **Deliverables:**
  - Alembic migration script khởi tạo trọn vẹn 8 bảng theo đặc tả [SYSTEM_ARCHITECTURE v1.3 mục 3.1](../specifications/SYSTEM_ARCHITECTURE.md):
    1. `users`: `id` UUID PK, `email` UNIQUE, `full_name`, `password_hash`, `role` CHECK in ('teacher', 'admin'), `must_change_password` BOOLEAN, `credential_version` INT >= 1.
    2. `documents`: `id` UUID PK, `owner_id` FK -> users(id), `file_type` CHECK ('pdf','docx','txt'), `file_size_bytes` tối đa 20 MiB, `content_sha256`, `status` CHECK ('PROCESSING','READY','EXTRACTION_FAILED','ERROR'), `extraction_error`, `deleted_at`. Unique index `(owner_id, content_sha256)` khi `deleted_at IS NULL`.
    3. `document_chunks`: `id` UUID PK, `document_id` FK -> documents(id) ON DELETE CASCADE, `chunk_index`, `content`, `token_count`, `token_count_is_estimate`, `page_start/end`, `char_start/end`, `content_sha256`, `vector_id` UNIQUE, `embedding_model`, `embedding_dimension=768`, `indexed_at`; UNIQUE `(document_id,chunk_index)`.
    4. `generation_jobs`: `id` UUID PK, `owner_id`/`document_id` FK, `idempotency_key`, `request_config` JSONB, `request_hash`, `provider_model`, `requested_count`, `valid_count`, `failed_count`, `progress_percent`, `error_code`, `status` CHECK ('QUEUED','RUNNING','SUCCEEDED','PARTIAL_FAILED','FAILED','CANCELLED'), `checkpoint_json`, `cancel_requested_at`, `next_retry_at`, `repair_count`; UNIQUE `(owner_id,idempotency_key)` và CHECK counters hợp lệ.
    5. `exams`: `id` UUID PK, `owner_id`/`document_id` FK, `job_id` FK NULL, `total_questions`, `ability_distribution` JSONB, `review_status` CHECK ('DRAFT','REVIEWED'), `updated_at`.
    6. `questions`: `id` UUID PK, `exam_id` FK ON DELETE CASCADE, `question_type` CHECK ('MCQ','TRUE_FALSE','FILL_BLANK','ESSAY'), `ability_level` CHECK ('trung_binh','kha','gioi'), `bloom_level`, `stem`, `order_index`; UNIQUE `(exam_id,order_index)` và kiểm tra cặp ability/Bloom ở service.
    7. `question_sources`: PK `(question_id,chunk_id,evidence_start,evidence_end)`, FK chunk ON DELETE RESTRICT, `evidence_quote` NOT NULL, `retrieval_score`; CHECK offset và kiểm tra chunk thuộc đúng document của exam ở service.
    8. `answers`: `id` UUID PK, `question_id` FK ON DELETE CASCADE, `answer_text`, `option_order`, `is_correct`, `explanation`, `rubric_json`; UNIQUE `(question_id,option_order)` khi option_order IS NOT NULL. Quy tắc số đáp án theo loại câu kiểm tra trong giao dịch nghiệp vụ.
  - SQLAlchemy 2.0 Async Models mapping đầy đủ quan hệ và kiểu dữ liệu.
- **Tiêu chí chấp nhận (AC):**
  1. Chạy `alembic upgrade head` không lỗi trên PostgreSQL 18.
  2. Bảng `question_sources` có composite primary key gồm 4 trường.
  3. Kiểm thử rollback `alembic downgrade base` chỉ trên DB thử nghiệm rỗng/có dữ liệu giả; không chạy trên DB chứa dữ liệu đồ án thật.

#### Ticket P1-T3: Đăng nhập, phân quyền và giới hạn API
- **Blocked by:** P1-T2.
- **Deliverables:**
  - Lệnh bootstrap cục bộ tạo admin đầu tiên một lần, nhập mật khẩu khi chạy; không có tài khoản/mật khẩu mặc định. `POST /api/v1/auth/login` xác thực bcrypt và cấp JWT chứa `credential_version`.
  - API admin tạo/list/đặt lại mật khẩu giảng viên: `POST/GET /api/v1/admin/teachers`, `POST /api/v1/admin/teachers/{id}/reset-password`. Chỉ admin gọi được; không có self-registration hay email tự động.
  - `POST /api/v1/auth/change-password` kiểm tra mật khẩu hiện tại, băm mật khẩu mới và yêu cầu đăng nhập lại. Tài khoản mới/được reset có `must_change_password=true`; token của họ chỉ dùng API đổi mật khẩu. Đổi/đặt lại tăng `credential_version` để token cũ vô hiệu.
  - Mật khẩu tạm thời/mới dài 12–72 byte UTF-8; admin chuyển mật khẩu tạm thời cho giảng viên ngoài hệ thống. Không trả mật khẩu/hash trong response và không ghi log.
  - API khác yêu cầu token, owner/admin được kiểm tra phía server. Teacher gọi tuyến admin trả 403; tài nguyên của owner khác trả 404.
  - Rate limit theo user/IP phù hợp mô hình một instance: auth 10/phút, upload 10/phút, generation 5/phút, API đọc 100/phút; HTTP 429 có `Retry-After`. Đây là giới hạn API người dùng, tách khỏi điều phối/quota Gemini.
  - Không đưa API key, password hash, `file_path` máy chủ hoặc stack trace vào response/log.
- **Tiêu chí chấp nhận (AC):**
  1. Không token trả 401; token hợp lệ của A truy cập tài nguyên B trả 404; sai mật khẩu trả 401.
  2. Test vượt từng ngưỡng trả 429 và `Retry-After`; key/secret không xuất hiện trong response/log kiểm thử.
  3. Admin tạo teacher thành công trả 201 không có mật khẩu; email trùng 409; teacher gọi admin API trả 403. Teacher mới bị chặn F1–F5 đến khi đổi mật khẩu, JWT cũ bị từ chối sau đổi/đặt lại.

---

### PHASE 2: Ingestion & Vector Indexing Service
**Mục tiêu:** Xây dựng dịch vụ tải lên học liệu, trích xuất văn bản, chunking mục tiêu ~800 tokens/overlap ~150, gọi Gemini Developer API Free Tier cho embedding và lưu ChromaDB 768 chiều.

#### Ticket P2-T1: Document Upload & Extraction Engine
- **Blocked by:** P1-T3.
- **Deliverables:**
   - `app/services/extractor.py`: Trích xuất text theo thứ tự và vị trí trang cho PDF có text layer (`pdfplumber`), DOCX (`python-docx`), TXT UTF-8; lưu bản text gốc dùng để đối chiếu evidence.
   - Kiểm tra extension/MIME/chữ ký khi áp dụng được, giới hạn 20 MiB, SHA-256 chống trùng trong phạm vi owner chưa xóa mềm.
   - Nếu văn bản trích xuất < 100 ký tự không trắng $\to$ gán `EXTRACTION_FAILED` và `extraction_error`, dừng; không OCR và không dùng ngưỡng này để suy luận mức độ đủ kiến thức.
- **Tiêu chí chấp nhận (AC):**
  1. API `POST /api/v1/documents/upload` trả về HTTP `202 Accepted` kèm `document_id` và trạng thái ban đầu `PROCESSING`.
   2. PDF scan không có text layer vẫn nhận 202 ban đầu; tác vụ nền cập nhật status `EXTRACTION_FAILED` và lưu nguyên nhân vào `extraction_error` để UI polling hiển thị.

#### Ticket P2-T2: Chunking Algorithm & Token Counter
- **Blocked by:** P2-T1.
- **Deliverables:**
  - `app/services/chunker.py`: Thuật toán chia phân đoạn phân cấp (Đoạn văn $\to$ Câu $\to$ Từ).
   - Tham số thử nghiệm: mục tiêu $\approx 800$ tokens/chunk, overlap $\approx 150$ tokens; giới hạn cứng chỉ xác nhận bằng phép đếm token tương thích model, không mặc định trần 900 từ ước lượng.
   - Lưu `token_count_is_estimate`, `page_start/end` và Unicode character offset `char_start`, `char_end` trên bản text gốc PostgreSQL (đầu gồm, cuối không gồm).
  - Quy tắc tài liệu ngắn: Tài liệu ngắn được giữ thành 1 chunk duy nhất; **loại bỏ quy tắc tối thiểu 3 chunks**.
- **Tiêu chí chấp nhận (AC):**
  1. Kiểm tra nghiệm thu: Chuỗi `text[char_start:char_end]` từ DB trùng khớp 100% với nội dung chunk.
  2. File ngắn < 800 tokens tạo đúng 1 chunk hợp lệ, không tự sinh chunk rác.

#### Ticket P2-T3: ChromaDB 768-dim Client & Background Indexing Task
- **Blocked by:** P2-T2.
- **Deliverables:**
   - `app/services/chroma.py`: Khởi tạo `chromadb.PersistentClient`, collection `document_chunks_<index_version>` với cosine metric và manifest gồm embedding model, dimension, index_version, phiên bản chunker; đổi model tạo collection mới và re-embed, không trộn vector.
  - `app/services/ai_client.py`: Gọi embedding model từ `GEMINI_EMBEDDING_MODEL`; dùng mock trong test nghiệp vụ, smoke test dimension 768 lúc tích hợp BE, xác nhận quyền Free Tier/quota ở bộ kiểm thử end-to-end. Kết quả thử `gemini-embedding-001` là ứng viên ban đầu, không định nghĩa fallback model chưa kiểm chứng.
  - Background task nạp vector vào ChromaDB: metadata bắt buộc gồm `document_id`, `owner_id`, `chunk_id`, `chunk_index`, `content_sha256`. ID vector là chuỗi UUID của chunk.
   - Upsert vector theo `chunk_id`; chỉ chuyển `documents.status = 'READY'` khi từng chunk PostgreSQL có vector tương ứng đúng model, dimension, index_version, không chỉ khi hai tổng số bằng nhau. Lỗi giữ `ERROR` và cho giảng viên chủ động dùng retry-index.
- **Tiêu chí chấp nhận (AC):**
  1. Gọi truy vấn thử nghiệm trên ChromaDB với pre-filter `{"$and": [{"owner_id": "..."}, {"document_id": "..."}]}` trả về kết quả chính xác.
   2. Mọi vector trong collection hiện hành có dimension = 768; thử thiếu/sai một vector phải chặn READY và báo `INDEX_INCONSISTENT` khi truy xuất.

---

### PHASE 3: RAG Retrieval Engine
**Mục tiêu:** Hiện thực hóa cơ chế truy xuất rộng theo chủ đề (Candidate K=20) và quản lý ngân sách token cho context.

#### Ticket P3-T1: Multi-Query Topic Planner & Broad Retrieval
- **Blocked by:** P2-T3.
- **Deliverables:**
  - `app/services/rag/planner.py`: Sinh danh sách truy vấn chủ đề từ tiêu đề tài liệu, mục lục và các đoạn văn bản đại diện.
   - `app/services/rag/retriever.py`: Truy xuất rộng ngay lượt đầu trên toàn bộ index của tài liệu theo nhiều query chủ đề; `RETRIEVAL_CANDIDATE_K` mặc định thử nghiệm 20 ứng viên/query, không quá số chunks. Tài liệu có <= K chunks thì xét toàn bộ làm ứng viên; không dùng số chunks làm tiêu chí tài liệu đủ kiến thức.
   - Hợp nhất theo `chunk_id`, khử lặp vùng overlap và xếp hạng theo cosine similarity ($s = 1 - d$ khi Chroma trả cosine distance), đồng thời phân bổ theo chủ đề; ghi query, K và kế hoạch thực tế để tái lập.
- **Tiêu chí chấp nhận (AC):**
  1. Truy vấn luôn áp dụng metadata pre-filter theo `owner_id` và `document_id`.
  2. Không xảy ra trùng lặp chunk trong danh sách ứng viên sau khi gộp.
   3. Nếu index thiếu/hỏng vector tương ứng Postgres $\to$ `INDEX_INCONSISTENT` và hướng dẫn re-index. Chỉ khi không tìm được context làm căn cứ hợp lệ $\to$ `CONTEXT_NOT_FOUND`, không kết luận học liệu thiếu kiến thức.

#### Ticket P3-T2: Dynamic Token Budget Manager
- **Blocked by:** P3-T1.
- **Deliverables:**
  - `app/services/rag/budget.py`: Tính toán phân bổ token budget cho từng lượt gọi LLM.
   - Cấu trúc ngân sách: `System Prompt` + `Schema/Format Instructions` + `Retrieved Chunks Context` + `Reserved Completion Tokens` + `Safety Headroom`; completion/headroom là cấu hình được đo với model đã chọn, không mặc định 150–500/20% như giới hạn đã được chứng thực.
   - Ước lượng để chọn context sơ bộ, sau đó xác nhận token bằng phép đếm tương thích model và cache theo model/checksum. Khi vượt ngưỡng: giảm overlap trùng hoặc chia batch, không cắt mất evidence âm thầm.
- **Tiêu chí chấp nhận (AC):**
   1. Tổng token đầu vào cộng phần đầu ra dự trữ không vượt giới hạn đã kiểm chứng của model trong cấu hình; test trường hợp context quá dài phải chia batch hoặc dừng an toàn.
  2. Nếu không xác minh được giới hạn token $\to$ trả về lỗi `TOKEN_BUDGET_UNVERIFIED`.

---

### PHASE 4: Generation Service & Structured Validation
**Mục tiêu:** Tích hợp generation model đã kiểm chứng qua cấu hình, sinh mới câu hỏi từ học liệu RAG (không dùng ngân hàng câu hỏi), kiểm chứng schema, Bloom và trích dẫn nguyên văn `evidence_quote`.

#### Ticket P4-T1: Pydantic Schema & Bloom Mapping Engine
- **Blocked by:** P3-T2.
- **Deliverables:**
   - `app/schemas/question.py`: Dùng đúng 4 giá trị `question_type` của SRS/kiến trúc, không thêm multiple-correct:
     1. `MCQ`: 4 phương án khác nhau, đúng 1 phương án đúng.
     2. `TRUE_FALSE`: một phát biểu, đáp án TRUE hoặc FALSE.
     3. `FILL_BLANK`: đúng một dấu `___`, đáp án không rỗng.
     4. `ESSAY`: đáp án mẫu và rubric ít nhất một tiêu chí, không chấm tự động.
  - Ánh xạ mức năng lực sang thang Bloom theo chuẩn:
    + `trung_binh` $\to$ Remember, Understand.
    + `kha` $\to$ Apply, Analyze.
    + `gioi` $\to$ Evaluate, Create.
  - Thuật toán phân bổ số câu theo ma trận: Largest Remainder Method (Hamilton-Hare).
- **Tiêu chí chấp nhận (AC):**
  1. Request sinh 7 câu với tỷ lệ 40/40/20 được chia chính xác thành 3 trung bình, 3 khá, 1 giỏi.
   2. Pydantic và nghiệp vụ từ chối MCQ có 2 đáp án đúng, FILL_BLANK sai số chỗ trống, ESSAY thiếu rubric, nhãn Bloom sai kế hoạch hoặc sources rỗng; UUID câu hỏi do server cấp.

#### Ticket P4-T2: LLM Generation Service & Retry/Repair Pipeline
- **Blocked by:** P4-T1.
- **Deliverables:**
   - `app/services/llm_generator.py`: Gọi Gemini Developer API bằng `GEMINI_GENERATION_MODEL`; có mock để test BE/FE, smoke test structured output lúc tích hợp và kiểm chứng quyền Free Tier/quota thực tế trong end-to-end. Trường hợp không gọi được trả `PROVIDER_UNAVAILABLE`, không âm thầm đổi model.
  - Cơ chế điều phối: Đảm bảo tối đa 1 job `RUNNING`, bọc bằng `asyncio.Semaphore(1)`.
  - Chiến lược Retry:
     + HTTP 429 ngắn hạn/5xx/lỗi mạng tạm thời: tối đa 3 retry sau lần gọi đầu với 2s, 8s, 32s + jitter 0–1s; chờ lâu hơn nếu `Retry-After`/provider yêu cầu. 401/403/model không tồn tại không retry tự động.
    + Lỗi cú pháp JSON / Schema: Cho phép tối đa 1 lượt repair prompt cho mỗi batch và tăng bộ đếm `repair_count`.
     + Hết hạn mức ngày: ghi `PROVIDER_QUOTA_EXHAUSTED`; `PARTIAL_FAILED` nếu đã có câu hợp lệ, `FAILED` nếu chưa có. Không tự tiếp tục khi quota hồi phục.
- **Tiêu chí chấp nhận (AC):**
  1. Khi gặp HTTP 429 giả lập, service kích hoạt exponential backoff và phục hồi thành công.
  2. Tuyệt đối không tự động chuyển sang API trả phí hoặc model ngoài danh mục.

#### Ticket P4-T3: Evidence Verifier & Deduplication Engine
- **Blocked by:** P4-T2.
- **Deliverables:**
   - `app/services/verifier.py`: Kiểm chứng cấu trúc và truy vết kỹ thuật của câu hỏi; không tuyên bố xác thực nội dung sư phạm hoàn toàn:
     + `chunk_id` phải thuộc đúng tài liệu và nằm trong context thực sự đã gửi cho lượt sinh đó.
    + So khớp chuỗi `evidence_quote` nguyên văn: Kiểm tra vị trí ký tự `evidence_start`, `evidence_end` trong chunk và đảm bảo chuỗi trích dẫn khớp từng ký tự với bản văn gốc.
     + Chống trùng: so stem chuẩn hóa và embedding cosine similarity giữa câu trong cùng đề; ngưỡng cosine >= 0,85 là giá trị thử để gắn cờ, không phải ngưỡng Levenshtein/Jaccard. Câu bị gắn cờ phải loại/sinh lại hoặc được giảng viên quyết định trước REVIEWED.
   - Lưu từng batch đã qua kiểm tra vào PostgreSQL bằng transaction ngắn gồm câu hỏi, đáp án, sources, counts và checkpoint. Chỉ giữ câu được nguồn hỗ trợ ở mức cấu trúc dưới dạng DRAFT; giảng viên vẫn phải kiểm tra đáp án, mức Bloom và tính phù hợp.
- **Tiêu chí chấp nhận (AC):**
  1. Câu hỏi có `evidence_quote` bịa đặt hoặc sai lệch ký tự so với văn bản gốc bị loại bỏ ngay lập tức.
  2. Bản ghi `question_sources` lưu chính xác vị trí offset và nội dung quote.

---

### PHASE 5: Quản lý Đề thi, Luồng duyệt DRAFT -> REVIEWED & Export
**Mục tiêu:** Quản lý vòng đời đề thi, cơ chế khóa lạc quan (Optimistic Concurrency Control) khi chỉnh sửa và xuất file PDF/DOCX chuẩn.

#### Ticket P5-T1: Exam CRUD & Optimistic Lock Review Flow
- **Blocked by:** P4-T3.
- **Deliverables:**
   - `app/routers/exams.py`: API danh sách, chi tiết, sửa, sao chép và xóa đề theo đúng mục 6.1 kiến trúc; bản sao giữ nguồn và ở trạng thái DRAFT.
  - Trạng thái kiểm duyệt: Mặc định đề mới sinh ở trạng thái `DRAFT`.
  - Quy tắc nghiệp vụ kiểm duyệt: Giảng viên kiểm tra chuyên môn và bấm xác nhận chuyển sang `REVIEWED`.
   - Khóa lạc quan qua `expected_updated_at` so với `updated_at` trong transaction cho PUT/review. Sửa nội dung/đáp án/nhãn của đề REVIEWED hoặc sao chép đề đưa về DRAFT; không tự cập nhật evidence khi nội dung đã đổi.
- **Tiêu chí chấp nhận (AC):**
  1. Thử nghiệm ghi đè đồng thời (concurrent update) phát hiện xung đột và trả về HTTP `409 Conflict`.
   2. Chỉ review khi giảng viên xác nhận đã kiểm tra đúng phiên bản và bằng chứng còn hợp lệ; sửa nội dung/đáp án/nhãn hạ `review_status` về DRAFT.

#### Ticket P5-T2: Export Engine (DOCX & PDF)
- **Blocked by:** P5-T1.
- **Deliverables:**
  - `app/services/exporter.py`: Xuất đề thi ra định dạng DOCX (`python-docx`) và PDF (`reportlab` / `weasyprint`).
   - Chỉ tạo bản đề thi từ dữ liệu đã lưu (tiêu đề, nội dung câu hỏi, các phương án MCQ); không gọi LLM trong export. Không đưa đáp án, lời giải, rubric hoặc nguồn vào file. Những dữ liệu này vẫn hiển thị cho giảng viên tại GET chi tiết/màn soát xét.
- **Tiêu chí chấp nhận (AC):**
   1. PDF/DOCX chỉ xuất khi `review_status=REVIEWED`; DRAFT trả 409 `EXAM_NOT_REVIEWED`. Test nội dung file không chứa đáp án, lời giải, rubric hoặc evidence.
   2. API `GET /api/v1/exams/{id}/export?format=docx` hoặc `format=pdf` trả đúng file/MIME; format khác trả 422. Không có `with_answers` hay file JSON xuất riêng.

---

### PHASE 6: Frontend Next.js (TypeScript & Tailwind CSS)
**Mục tiêu:** Xây dựng giao diện web người dùng trực quan, hiển thị quy trình tạo đề, thanh tiến trình, soát xét câu hỏi và xuất bản.

#### Ticket P6-T1: Dashboard, Auth & Document Manager UI
- **Blocked by:** P1-T3, P2-T1.
- **Deliverables:**
  - Ứng dụng Next.js (App Router), cài đặt Tailwind CSS và thư viện component (shadcn/ui hoặc tương đương).
   - Giao diện đăng nhập cho admin/giảng viên; màn admin tối giản để liệt kê, tạo và đặt lại mật khẩu tạm thời cho giảng viên. Không có màn tự đăng ký.
   - Màn đổi mật khẩu lần đầu; khi `must_change_password=true`, điều hướng bắt buộc đến màn này và không hiển thị chức năng học liệu/sinh đề trước khi đổi.
   - Màn hình quản lý học liệu: upload, hiển thị `PROCESSING`, `READY`, `EXTRACTION_FAILED`, `ERROR`, xem văn bản/chunks và nút retry-index theo trạng thái.
- **Tiêu chí chấp nhận (AC):**
  1. Giảng viên chỉ nhìn thấy và thao tác được trên các tài liệu do chính mình sở hữu.
  2. Upload hiển thị thanh tiến trình và tự động cập nhật trạng thái `READY` mà không cần F5 (SWR/React Query polling).
  3. Admin tạo tài khoản giảng viên trên UI; giảng viên không thể mở màn/admin API, và đăng nhập lần đầu phải đổi mật khẩu trước khi upload.

#### Ticket P6-T2: Matrix Configuration & Live Job Polling UI
- **Blocked by:** P4-T3, P6-T1.
- **Deliverables:**
  - Màn hình thiết lập cấu hình đề thi:
    + Chọn tài liệu học liệu nguồn.
    + Thiết lập số câu (1-50), chọn các dạng câu hỏi mong muốn.
    + Cấu hình thanh trượt ma trận độ khó (Trung bình % / Khá % / Giỏi % tự động cân bằng tổng = 100%).
  - Màn hình tiến trình sinh đề (Job Monitoring):
     + Polling trạng thái job mỗi 3 giây khi trang đang mở (`GET /api/v1/generation-jobs/{id}`); khi nhận 429 tăng khoảng chờ theo `Retry-After`.
    + Hiển thị progress bar phần trăm, số câu đã sinh thành công / thất bại theo thời gian thực.
     + Hiển thị `PROCESS_INTERRUPTED`, quota và số câu đã lưu; cho giảng viên chủ động tạo job mới cho slot còn thiếu hoặc hủy job đang chạy, không mô tả là mất toàn bộ kết quả.
- **Tiêu chí chấp nhận (AC):**
  1. Form chặn submit nếu tổng tỷ lệ 3 mức không bằng 100%.
   2. Polling dừng ở mọi terminal state: `SUCCEEDED`, `PARTIAL_FAILED`, `FAILED`, `CANCELLED`.

#### Ticket P6-T3: Exam Review Studio & Export UI
- **Blocked by:** P5-T2, P6-T2.
- **Deliverables:**
  - Giao diện Soát xét đề thi (Exam Studio):
    + Hiển thị danh sách câu hỏi kèm nhãn Bloom, dạng câu, các đáp án.
    + Panel xem bằng chứng (Evidence Drawer): Nhấp vào câu hỏi hiển thị đoạn văn bản trích dẫn nguyên văn trong học liệu và số trang nguồn.
    + Inline edit cho phép giảng viên chỉnh sửa nội dung stem, đảo vị trí đáp án hoặc sửa rubric.
    + Nút bấm xác nhận chuyển trạng thái: `DRAFT` $\to$ `REVIEWED`.
     + Chỉ hiển thị nút tải PDF/DOCX bản đề khi REVIEWED; đáp án và nguồn ở màn soát xét cho giảng viên, không có nút tải file đáp án.
- **Tiêu chí chấp nhận (AC):**
  1. Giảng viên có thể chỉnh sửa trực tiếp và giao diện phản ánh cảnh báo trạng thái trở về `DRAFT`.
  2. Bấm xuất đề tải về file hoàn chỉnh đúng định dạng lựa chọn.

---

### PHASE 7: Test Coverage & Benchmark Thực nghiệm theo NFR
**Mục tiêu:** Tổng hợp regression tests đã viết cùng từng ticket, kiểm tra tải và đo các mục tiêu phi chức năng của SRS v1.4; không đợi đến phase này mới bắt đầu viết test.

#### Ticket P7-T1: Unit & Integration Test Suite (Seam-by-Seam TDD)
- **Blocked by:** P5-T2.
- **Deliverables:**
  - Bộ test `pytest` kết hợp `pytest-asyncio` và `httpx`:
    + Unit tests: Chunker, Token Budget, Bloom Matrix Calculator, Evidence Quote Matching.
     + Integration tests: ingestion/indexing, trạng thái BackgroundTasks, schema 4 loại câu, chống trùng, export DRAFT/REVIEWED.
    + Security & Ownership tests: Xác thực user A không thể đọc/sửa/xóa document, job, exam của user B (kiểm tra triệt để `owner_id`).
     + Idempotency tests: cùng owner/key/payload trả cùng job (202 đang xử lý, 200 terminal); cùng key khác payload trả 409, không tạo bản ghi trùng.
     + Failure tests: tài liệu một chunk và nhiều chương, scan không text, index thiếu/hỏng, quá context, quota 429/ngày, JSON sai, evidence nguyên văn nhưng đáp án sai, hủy, restart, nguồn xóa mềm và sinh một phần.
- **Tiêu chí chấp nhận (AC):**
   1. Toàn bộ test suite chạy tự động và đạt 100% test case đã định nghĩa, không phụ thuộc thứ tự chạy; báo số test và nhánh chưa phủ.
   2. Có kiểm thử rubric giảng viên riêng cho độ đúng đáp án/Bloom; JSON/evidence đúng chuỗi không được tính là chứng minh nội dung đúng.

#### Ticket P7-T2: NFR Benchmark Suite & Báo cáo Thử nghiệm
- **Blocked by:** P7-T1.
- **Deliverables:**
  - Script đo lường benchmark tự động `scripts/benchmark_nfr.py` ghi nhận thời gian thực thi:
     1. **NFR1.1 (Lập chỉ mục):** 50 trang, p95 < 60s từ khi nhận tác vụ sau upload đến READY; ghi chờ API/quota.
     2. **NFR1.2 (Sinh đề):** 20 câu, p95 < 30s từ POST được chấp nhận đến terminal, gồm retry/chờ quota; báo success/partial/failure riêng.
     3. **NFR1.3 (Truy xuất):** p95 < 2s cho toàn bộ retrieval của đề; ghi số query/ứng viên và embedding query riêng.
     4. **NFR1.4 (CRUD):** p95 < 500ms cho API không gọi LLM/indexing/export; ghi cấu hình tải.
   - Thu thập model ID thực tế từ cấu hình/job/manifest, quota Free Tier đã kiểm tra, phiên bản SDK, ngày đo và máy đo vào `Document/reports/BENCHMARK_REPORT.md`; không dùng kết quả smoke test như benchmark.
- **Tiêu chí chấp nhận (AC):**
  1. Script ghi nhận đầy đủ p50, p90, p95 và tỷ lệ lỗi nếu gặp quota 429.
   2. Các kết quả được lưu kèm mẫu số và tỷ lệ lỗi. Nếu không đạt mục tiêu SRS, báo không đạt và nguyên nhân; không thay bằng số đo chọn lọc.

---

## 4. MA TRẬN PHỤ THUỘC & THỨ TỰ THỰC THI (DEPENDENCY GRAPH)

```mermaid
flowchart TD
    P1_T1["P1-T1: Workspace Scaffold"] --> P1_T2["P1-T2: DB Migration (8 Bảng)"]
    P1_T2 --> P1_T3["P1-T3: Auth, Ownership & API Limits"]
    P1_T3 --> P2_T1["P2-T1: Document Extractor"]
    P2_T1 --> P2_T2["P2-T2: Chunker & Token Counter"]
    P2_T2 --> P2_T3["P2-T3: ChromaDB 768-dim & Indexing"]
    P2_T3 --> P3_T1["P3-T1: Topic Retrieval (K=20)"]
    P3_T1 --> P3_T2["P3-T2: Token Budget Manager"]
    P3_T2 --> P4_T1["P4-T1: Pydantic Schema & Bloom"]
    P4_T1 --> P4_T2["P4-T2: LLM Service & Retry"]
    P4_T2 --> P4_T3["P4-T3: Evidence Verifier & Dedup"]
    P4_T3 --> P5_T1["P5-T1: Exam CRUD & Review Flow"]
    P5_T1 --> P5_T2["P5-T2: Export PDF & DOCX"]
    
    P1_T3 -.-> P6_T1["P6-T1: Dashboard & Upload UI"]
    P2_T1 -.-> P6_T1
    P4_T3 -.-> P6_T2["P6-T2: Bloom Matrix & Polling UI"]
    P5_T2 -.-> P6_T3["P6-T3: Exam Studio & Export UI"]
    
    P5_T2 --> P7_T1["P7-T1: Unit & Integration Tests"]
    P7_T1 --> P7_T2["P7-T2: NFR Benchmark Suite"]
```

---

## 5. BẢNG CHECKLIST AN TOÀN & KIỂM SOÁT RỦI RO (RISK REGISTER)

| Rủi ro kỹ thuật | Mức độ | Biện pháp kiểm soát chủ động | Vị trí cài đặt |
| :--- | :---: | :--- | :--- |
| **Rò rỉ dữ liệu giữa các giảng viên** | Nghiêm trọng | Bắt buộc kiểm tra `owner_id` tại mọi DB query và metadata pre-filter trên ChromaDB. | Service & Repository layers |
| **Vượt hạn mức Google AI Free Tier (429)** | Cao | Tối đa 1 request đồng thời (`Semaphore(1)`), Exponential Backoff (2/8/32s) kèm Jitter, tôn trọng `Retry-After`. | `llm_generator.py` |
| **Server restart gián đoạn job** | Trung bình | Khi start lại, chuyển RUNNING cũ thành FAILED/PARTIAL_FAILED theo phần đã lưu, gán error_code `PROCESS_INTERRUPTED`; thử lại chủ động bằng job mới. | `main.py` lifespan event |
| **LLM sinh trích dẫn ảo hoặc đáp án sai** | Nghiêm trọng | So quote/offset/chunk trong context; loại câu không có nguồn hợp lệ. Giảng viên vẫn kiểm tra đáp án và suy luận trước REVIEWED. | `verifier.py` & review UI |
| **Xung đột sửa đổi đề thi** | Trung bình | Cơ chế Optimistic Locking qua `updated_at`; tự động hoàn về `DRAFT` khi có sửa đổi nội dung. | `exams.py` router |
| **Vector DB lệch model/số chiều** | Nghiêm trọng | Kiểm tra 768 chiều với model cấu hình; collection/manifest theo model và index_version, đổi model thì re-embed toàn bộ. | `chroma.py` & `ai_client.py` |

---

## 6. KẾT LUẬN & BƯỚC KHỞI ĐỘNG TIẾP THEO

Kế hoạch có **18 tickets** qua 7 phase. Đây là lộ trình triển khai theo SRS v1.4/kiến trúc v1.3, chưa phải bằng chứng hệ thống đã được xây dựng hay benchmark đã đạt. Model/quota thực tế được kiểm chứng end-to-end sau BE/FE; riêng kết nối/dimension/schema có smoke test lúc tích hợp. Admin tạo tài khoản giảng viên qua giao diện, không có đăng ký công khai.

**Bước khởi động ngay:** Tiến hành thực thi **Phase 1 (Scaffold & Database Migration 8 bảng)** để dựng nền móng cơ sở dữ liệu vững chắc cho toàn bộ hệ thống.
