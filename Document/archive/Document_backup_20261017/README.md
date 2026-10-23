# Tài liệu Đồ án Tốt nghiệp: Hệ thống Sinh Đề thi Tự động (RAG & Gemini Flash)

> Bộ tài liệu kỹ thuật được chuẩn hóa và tái cấu trúc theo **Framework Diataxis**, phân chia rõ ràng theo 4 nhu cầu độc lập của người đọc: **Học (Tutorials)**, **Làm tác vụ (How-to Guides)**, **Tra cứu (Reference)**, và **Hiểu bối cảnh (Explanation)**.

---

## Bản đồ Tài liệu theo Framework Diataxis

```text
Document/
├── tutorials/       (Học qua thực hành: Dẫn dắt người mới từ zero đến hoàn thành mục tiêu)
├── how-to/          (Giải quyết vấn đề cụ thể: Hướng dẫn kỹ thuật từng bước có kiểm tra & xử lý lỗi)
├── reference/       (Tra cứu dữ kiện: Lược đồ CSDL, danh sách API, hợp đồng JSON, thông số kỹ thuật)
└── explanation/     (Hiểu bản chất: Kiến trúc hệ thống, tư duy thiết kế, các đánh đổi kỹ thuật)
```

---

## 1. 🎓 Tutorials (Học qua Thực hành)
Dành cho lập trình viên mới gia nhập dự án hoặc kiểm thử viên muốn nhanh chóng làm quen và tạo ra kết quả thực tế đầu tiên.

- **[Khởi đầu nhanh: Tạo Đề thi Đầu tiên](tutorials/quickstart-exam-generation.md)**  
  *Đi theo một lộ trình khép kín: Đăng nhập $\rightarrow$ Tải học liệu $\rightarrow$ Lập chỉ mục ChromaDB $\rightarrow$ Gọi API sinh đề thi 10 câu với 3 mức năng lực $\rightarrow$ Kiểm tra trích dẫn nguồn.*

---

## 2. 🛠️ How-to Guides (Hướng dẫn Tác vụ Cụ thể)
Dành cho kỹ sư phát triển backend và AI khi triển khai hoặc mở rộng các tính năng trọng yếu của hệ thống.

- **[Xử lý Rate Limit 15 RPM & Kiểm soát Concurrency](how-to/handle-rate-limits-and-concurrency.md)**  
  *Thiết lập `asyncio.Semaphore(1)` và thuật toán Exponential Backoff (2s, 8s, 32s) khi tương tác với Gemini Free Tier.*
- **[Triển khai Phân đoạn Ngữ cảnh Ngoại tuyến (Offline Heuristic Chunking)](how-to/implement-offline-chunking.md)**  
  *Thuật toán cắt văn bản tiếng Việt 3 cấp độ (800 tokens, overlap 150 tokens) không tốn hạn ngạch token API kèm mã băm idempotent.*
- **[Xác thực Bằng chứng Trích dẫn (`evidence_quote`) & Truy vết Nguồn](how-to/verify-evidence-and-traceability.md)**  
  *Kiểm tra chuỗi con trích dẫn nguyên văn từ chunk, liên kết bảng `question_sources` và kích hoạt Prompt sửa chữa 1 lần.*

---

## 3. 📖 Reference (Tra cứu Dữ kiện Kỹ thuật)
Dành cho việc tra cứu nhanh thông số kỹ thuật chính xác, schema cơ sở dữ liệu và hợp đồng giao tiếp mà không có lời văn dẫn dắt.

- **[Đặc tả Cơ sở Dữ liệu Quan hệ (PostgreSQL 18 DDL Schema)](reference/database-schema.md)**  
  *Toàn bộ câu lệnh DDL 8 bảng dữ liệu, khóa chính UUID, ràng buộc toàn vẹn khóa ngoại (Cascade/Restrict) và các chỉ mục.*
- **[Đặc tả API RESTful (`/api/v1`)](reference/api-specification.md)**  
  *Chi tiết các endpoint Auth, Documents, Generation Jobs, Exams kèm theo HTTP Status Code và cấu trúc bao đóng lỗi (Error Envelope).*
- **[Đặc tả Hợp đồng Dữ liệu LLM (Prompts & JSON Schemas)](reference/llm-prompts-and-schemas.md)**  
  *Mẫu System Prompt, bảng ánh xạ bậc nhận thức Bloom, JSON Schema đầu ra và mẫu Repair Prompt.*
- **[Cấu hình Môi trường & Các Giới hạn Hệ thống](reference/configuration-and-environment.md)**  
  *Bảng công nghệ sử dụng, danh mục biến môi trường trong file `.env`, các ngưỡng giới hạn (upload size, token chunking, timeout).*

---

## 4. 💡 Explanation (Hiểu Kiến trúc & Quyết định Thiết kế)
Dành cho việc đọc hiểu bức tranh toàn cảnh, cơ chế hoạt động đằng sau và lý do tại sao hệ thống lại được thiết kế như vậy.

- **[Tổng quan Kiến trúc Hệ thống (Architecture Overview)](explanation/architecture-overview.md)**  
  *Bối cảnh đồ án, mô hình xử lý 2 luồng (Ingestion & Generation), ranh giới hệ thống nghiêm ngặt và các đánh đổi kiến trúc.*
- **[Chiến lược RAG & Cơ chế Batch Prompting theo Thang Bloom](explanation/rag-and-bloom-strategy.md)**  
  *Phân tích bài toán giới hạn 15 RPM vs yêu cầu $p95 \le 30s$, lý do chia 3 requests duy nhất theo thang Bloom, và cơ chế chốt chặn chống ảo giác.*
