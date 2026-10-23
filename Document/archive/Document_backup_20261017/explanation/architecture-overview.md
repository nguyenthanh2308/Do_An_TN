# Tổng quan Kiến trúc Hệ thống (Architecture Overview)

## 1. Bối cảnh & Mục tiêu Hệ thống
Hệ thống là ứng dụng web hỗ trợ giảng viên soạn thảo đề thi bán tự động dựa trên mô hình RAG (Retrieval-Augmented Generation) kết hợp mô hình ngôn ngữ lớn (Gemini Developer API Free Tier).

Hệ thống giải quyết bài toán:
- Tự động hóa khâu đọc hiểu giáo trình, bài giảng để soạn câu hỏi thi theo đúng chuẩn sư phạm.
- Đảm bảo tính trung thực học thuật (Grounding): 100% câu hỏi phải có căn cứ trích dẫn nguyên văn từ tài liệu nguồn của giảng viên.
- Phân bổ câu hỏi khoa học theo 3 mức độ năng lực (Trung bình, Khá, Giỏi) dựa trên thang nhận thức Bloom.

---

## 2. Mô hình Khái niệm (Mental Model) & Luồng Xử lý Dữ liệu
Kiến trúc hệ thống vận hành theo 2 luồng độc lập:

### 2.1. Luồng Lập chỉ mục Tài liệu (Ingestion Pipeline)
1. **Tiếp nhận tài liệu**: Giảng viên tải lên học liệu định dạng `.pdf`, `.docx`, hoặc `.txt`.
2. **Trích xuất văn bản thuần**: Hệ thống bóc tách nội dung, loại bỏ định dạng thừa.
3. **Phân đoạn ngữ cảnh (Chunking)**: Cắt văn bản thành các đoạn nhỏ (chunk) với kích thước ~800 tokens, bước nhảy gối đầu (overlap) ~150 tokens.
4. **Vector Embedding**: Chuyển đổi từng chunk thành vector 768 chiều qua mô hình `text-embedding-004`.
5. **Lưu trữ kép**: 
   - Metadata và text lưu vào PostgreSQL (`documents`, `document_chunks`).
   - Vector embedding lưu vào ChromaDB (In-process local persistent).

### 2.2. Luồng Sinh Đề thi (Generation Pipeline)
1. **Tiếp nhận cấu hình**: Giảng viên chọn tài liệu nguồn, số lượng câu, cơ cấu năng lực và loại câu hỏi.
2. **Truy xuất ngữ cảnh (Retrieval)**: Tìm kiếm các chunk có độ tương đồng Cosine cao nhất từ ChromaDB (`top_k = 8`).
3. **Kiểm tra chốt chặn (Guardrail)**: Đảm bảo có tối thiểu 3 chunks hợp lệ; nếu không đủ sẽ dừng ngay để chống ảo giác.
4. **Batch Prompting**: Nhóm câu hỏi theo 3 bậc Bloom và gửi 3 requests song song/tuần tự tới Gemini Flash.
5. **Xác thực trích dẫn (Traceability)**: Kiểm tra chuỗi `evidence_quote` trong kết quả của LLM đối chiếu với văn bản gốc trong chunk.
6. **Lưu trữ & Phê duyệt**: Lưu đề thi vào PostgreSQL (`exams`, `questions`, `answers`, `question_sources`) để giảng viên rà soát, chỉnh sửa và xuất file.

---

## 3. Ranh giới Hệ thống & Ràng buộc Tiêu cực (Strict Negative Constraints)
Để đảm bảo phạm vi đồ án tập trung và khả thi, hệ thống tuân thủ các nguyên tắc loại trừ bắt buộc:

- **Không tích hợp ngân hàng câu hỏi ngoài**: Toàn bộ câu hỏi phải được tổng hợp từ chính tài liệu giảng viên cung cấp.
- **Không thực hiện OCR hình ảnh**: Chỉ hỗ trợ trích xuất văn bản dạng text layer. Nếu file scan không có text, hệ thống trả trạng thái `EXTRACTION_FAILED`.
- **Không tự động chấm điểm**: Hệ thống chỉ dừng ở khâu soạn thảo đề thi và đáp án, không đóng vai trò phòng thi trực tuyến.
- **Không tích hợp LMS**: Không kết nối trực tiếp với Canvas, Moodle hoặc Google Classroom.
- **Không sử dụng AI provider trả phí hoặc mô hình cục bộ nặng**: Chỉ sử dụng duy nhất Google Gemini Developer API (Free Tier).

---

## 4. Đánh đổi Thiết kế (Trade-offs)

| Thành phần | Lựa chọn kiến trúc | Ưu điểm | Đánh đổi / Chi phí |
| :--- | :--- | :--- | :--- |
| **Vector DB** | ChromaDB (In-process) | Đơn giản, chạy trực tiếp trong tiến trình, không cần server riêng | Giới hạn mở rộng phân tán, phụ thuộc vào ổ đĩa cục bộ |
| **Xử lý bất đồng bộ** | `FastAPI.BackgroundTasks` | Tận dụng sẵn cơ chế nội tại của FastAPI, không cần Redis/Celery | Tiến trình mất nếu server khởi động lại đột ngột |
| **Quota AI** | Gemini Free Tier (15 RPM) | Hoàn toàn miễn phí, phù hợp nghiên cứu và đồ án sinh viên | Bắt buộc phải áp dụng Batch Prompting và Semaphore để tránh lỗi HTTP 429 |
| **Truy vết nguồn** | Liên kết N-N (`question_sources`) | Kiểm soát hoàn toàn tính trung thực của câu hỏi | Tăng độ phức tạp khi validate chuỗi trích dẫn (`evidence_quote`) |

---

## 5. Tài liệu Liên quan
- **Hiểu sâu về chiến lược Prompt & Guardrail**: [RAG & Bloom Strategy](rag-and-bloom-strategy.md)
- **Tra cứu Schema CSDL**: [Database Schema](../reference/database-schema.md)
- **Tra cứu Danh sách API**: [API Specification](../reference/api-specification.md)
- **Hướng dẫn thực hành tạo đề đầu tiên**: [Quickstart Guide](../tutorials/quickstart-exam-generation.md)
