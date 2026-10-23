# Tra cứu nhanh mô hình dữ liệu

Đối tượng: người thiết kế migration, repository và kiểm thử dữ liệu. Đây là mô hình logic dự kiến trong [kiến trúc v1.3 mục 3](../specifications/SYSTEM_ARCHITECTURE.md), chưa phải DDL hoàn chỉnh để chạy trực tiếp. PostgreSQL là nguồn dữ liệu nghiệp vụ; ChromaDB là chỉ mục vector có thể dựng lại.

## Tám bảng PostgreSQL

| Bảng | Khóa/quan hệ chính | Nội dung cần giữ |
| --- | --- | --- |
| `users` | `id` UUID PK | `email` duy nhất, `full_name`, `password_hash`, `role` chỉ `teacher`/`admin`, `must_change_password`, `credential_version` |
| `documents` | `id` PK; `owner_id → users.id` RESTRICT | tệp, checksum, trạng thái, `deleted_at`, `indexed_at` |
| `document_chunks` | `id` PK; `document_id → documents.id` CASCADE | thứ tự, text gốc, offset/trang, token count/cờ ước lượng, `vector_id`, model/dimension |
| `generation_jobs` | `id` PK; `owner_id → users.id`, `document_id → documents.id` RESTRICT | request bất biến, idempotency, trạng thái, counters, checkpoint, lỗi/retry/hủy |
| `exams` | `id` PK; owner/document RESTRICT; `job_id → generation_jobs.id` SET NULL | đề, tỷ lệ năng lực, số câu, `review_status`, `updated_at` |
| `questions` | `id` PK; `exam_id → exams.id` CASCADE | loại, mức năng lực, Bloom, stem, thứ tự |
| `question_sources` | `question_id → questions.id` CASCADE; `chunk_id → document_chunks.id` RESTRICT | trích dẫn nguyên văn, offset, điểm truy xuất |
| `answers` | `id` PK; `question_id → questions.id` CASCADE | phương án/đáp án, `is_correct`, thứ tự, giải thích, rubric |

## Ràng buộc phải có trong migration

| Đối tượng | Ràng buộc |
| --- | --- |
| `documents` | `0 < file_size_bytes <= 20 * 1024 * 1024`; checksum duy nhất theo `(owner_id, content_sha256)` khi chưa xóa mềm |
| `users` | `credential_version >= 1`; tài khoản teacher mới/được đặt lại có `must_change_password=true`; mật khẩu chỉ lưu dạng bcrypt hash |
| `document_chunks` | `UNIQUE(document_id, chunk_index)`, `UNIQUE(vector_id)`, `0 <= char_start < char_end`; dimension 768 trong cấu hình hiện tại |
| `generation_jobs` | `UNIQUE(owner_id, idempotency_key)`; `requested_count` 1–50; `valid_count + failed_count <= requested_count`; `progress_percent` 0–100 |
| `questions` | `UNIQUE(exam_id, order_index)`, thứ tự bắt đầu từ 1; nhãn năng lực/Bloom đúng ánh xạ |
| `question_sources` | PK `(question_id, chunk_id, evidence_start, evidence_end)`; `0 <= evidence_start < evidence_end`; backend kiểm tra quote và document của chunk |
| `answers` | `UNIQUE(question_id, option_order)` khi thứ tự có giá trị; số phương án và số đáp án đúng kiểm tra trong giao dịch |

Các trường bổ sung của `generation_jobs` so với bảng mô tả ban đầu trong kiến trúc: `request_config JSONB`, `request_hash VARCHAR(64)`, `checkpoint_json JSONB`, `cancel_requested_at TIMESTAMPTZ`, `next_retry_at TIMESTAMPTZ`, `repair_count INT`. `exams` bổ sung `review_status` (`DRAFT`/`REVIEWED`). Không thiết kế lease/heartbeat cho bản một tiến trình.

## Liên kết với ChromaDB

Collection có manifest `embedding_model`, `dimension=768`, `metric=cosine`, `index_version` và phiên bản chunker. ID vector là chuỗi UUID của `document_chunks.id`; metadata gồm `document_id`, `owner_id`, `chunk_id`, `chunk_index`, `content_sha256`. Query lọc `owner_id` và `document_id` trước khi xếp hạng.

Nếu Chroma trả cosine distance `d`, điểm similarity dùng so ngưỡng là `s = 1 - d`. Không trộn hai loại điểm trong `retrieval_score`. Đổi embedding model phải tạo collection mới và re-embed. Chỉ đặt tài liệu `READY` khi chunks và vectors khớp đúng phiên bản.

Một câu hỏi có thể có nhiều hàng `question_sources`. Tài liệu đã dùng làm nguồn được xóa mềm, không xóa cứng chunk đang được tham chiếu. Việc sửa học liệu tạo `document_id` mới để bảo toàn nguồn đã ghi trên đề.
