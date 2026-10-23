# Cấu hình Môi trường & Các Giới hạn Hệ thống

## 1. Danh mục Công nghệ Triển khai (Technology Stack)

| Tầng / Thành phần | Công nghệ / Thư viện | Phiên bản / Chi tiết | Ràng buộc kiến trúc |
| :--- | :--- | :--- | :--- |
| **Frontend** | Next.js (App Router), TypeScript, Tailwind CSS | Next.js 15+, Node.js v24 | Giao tiếp hoàn toàn qua REST API Backend, polling job progress |
| **Backend API** | Python, FastAPI, Pydantic V2, Uvicorn | Python 3.11 | Kiến trúc phân tầng (Router - Service - Repository), chạy async |
| **Relational DB** | PostgreSQL | PostgreSQL 18 (Port 5432) | Khóa chính UUID, toàn vẹn tham chiếu, chỉ mục truy vết nguồn |
| **Vector DB** | ChromaDB (In-process) | Phiên bản tương thích Python 3.11 | Local persistent directory `./data/chroma`, cosine distance, 768 dim |
| **AI - Embedding** | Gemini Developer API | `text-embedding-004` | Cố định `output_dimensionality = 768` |
| **AI - Generation** | Gemini Developer API (Free Tier) | `gemini-1.5-flash` | Gọi qua `google-genai` SDK, `response_mime_type="application/json"` |
| **File Parser** | `pypdf`, `pdfplumber`, `python-docx` | Thư viện Python chuẩn | Bóc tách text layer thuần túy từ tài liệu, không dùng OCR |

---

## 2. Đặc tả Biến Môi trường Backend (`.env`)

```env
# ==============================================================================
# CẤU HÌNH CƠ SỞ DỮ LIỆU POSTGRESQL 18
# ==============================================================================
DATABASE_URL=postgresql+asyncpg://postgres:YOUR_PASSWORD@localhost:5432/exam_rag_db

# ==============================================================================
# BẢO MẬT & XÁC THỰC JSON WEB TOKEN (JWT)
# ==============================================================================
JWT_SECRET_KEY=your-super-secret-key-at-least-32-chars
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# ==============================================================================
# GOOGLE GEMINI DEVELOPER API (FREE TIER)
# ==============================================================================
GEMINI_API_KEY=AIzaSy...
GEMINI_GENERATION_MODEL=gemini-1.5-flash
GEMINI_EMBEDDING_MODEL=text-embedding-004
GEMINI_EMBEDDING_DIMENSION=768

# ==============================================================================
# ĐƯỜNG DẪN DỮ LIỆU CỤC BỘ & GIỚI HẠN TẢI LÊN
# ==============================================================================
CHROMA_PERSIST_DIR=./data/chroma
UPLOAD_DIR=./data/uploads
MAX_UPLOAD_SIZE_MB=20
```

---

## 3. Các Ngưỡng & Giới hạn Hệ thống (System Limits & Constraints)

| Thông số | Giá trị mặc định | Giải thích ý nghĩa |
| :--- | :--- | :--- |
| `MAX_UPLOAD_SIZE_MB` | `20 MB` | Dung lượng tối đa của một tài liệu học liệu tải lên |
| `SUPPORTED_EXTENSIONS` | `.pdf`, `.docx`, `.txt` | Danh sách phần mở rộng file được phép xử lý |
| `TARGET_CHUNK_TOKENS` | `800 tokens` ($\approx 2800$ chars) | Độ dài mục tiêu khi bóc tách văn bản |
| `MAX_CHUNK_TOKENS` | `900 tokens` | Ngưỡng cắt cứng tối đa cho 1 phân đoạn |
| `CHUNK_OVERLAP_TOKENS`| `150 tokens` ($\approx 500$ chars) | Đoạn gối đầu giữa 2 phân đoạn liên tiếp |
| `RETRIEVAL_TOP_K` | `8` | Số lượng chunk tương đồng nhất lấy từ ChromaDB |
| `MIN_REQUIRED_CHUNKS` | `3` | Ngưỡng chặn dừng sớm: nếu $< 3$ chunks sẽ hủy job chống ảo giác |
| `GEMINI_RPM_LIMIT` | `15 RPM` | Hạn ngạch gọi API tối đa của tài khoản Free Tier |
| `API_SEMAPHORE_LIMIT` | `1` | Số lượng request gọi Gemini đồng thời trong service |
| `BACKOFF_RETRIES` | `3 lần (2s, 8s, 32s)` | Cơ chế thử lại lũy thừa khi gặp lỗi 429 hoặc 5xx |
