# Tra cứu nhanh mô hình dữ liệu

Đối tượng: người thiết kế migration, repository và kiểm thử dữ liệu. Bảng bên dưới mô tả mô hình nghiệp vụ đang triển khai, áp dụng [kiến trúc nền](../specifications/SYSTEM_ARCHITECTURE.md) và addendum mới. DDL thực tế nằm trong các migration backend; không chạy bảng mô tả này như SQL. PostgreSQL là nguồn dữ liệu nghiệp vụ; ChromaDB là chỉ mục vector có thể dựng lại.

Quan hệ nhiều học liệu theo [bổ sung ngày 05/11](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md) được thêm bằng migration `0002`, giữ các trường nguồn chính của dữ liệu cũ.

## Mười bảng nghiệp vụ PostgreSQL

`alembic_version` là bảng quản lý revision riêng, không tính trong mười bảng nghiệp vụ.

| Bảng | Khóa/quan hệ chính | Nội dung cần giữ |
| --- | --- | --- |
| `users` | `id` UUID PK | `email` duy nhất, `full_name`, `password_hash`, `role` chỉ `teacher`/`admin`, `must_change_password`, `credential_version` |
| `documents` | `id` PK; `owner_id → users.id` RESTRICT | tệp, checksum, trạng thái, `deleted_at`, `indexed_at` |
| `document_chunks` | `id` PK; `document_id → documents.id` CASCADE | thứ tự, text gốc, offset/trang, token count/cờ ước lượng, `vector_id`, model/dimension |
| `generation_jobs` | `id` PK; `owner_id → users.id`, `document_id → documents.id` RESTRICT | request bất biến, idempotency, trạng thái, counters, checkpoint, lỗi/retry/hủy |
| `job_documents` | PK `(job_id, document_id)`; job CASCADE, document RESTRICT | toàn bộ học liệu được chọn khi tạo job, kể cả nguồn chưa được trích dẫn |
| `exams` | `id` PK; owner/document RESTRICT; `job_id → generation_jobs.id` SET NULL | đề, tỷ lệ năng lực, số câu, `review_status`, `updated_at` |
| `exam_documents` | PK `(exam_id, document_id)`; exam CASCADE, document RESTRICT | tập học liệu của đề, được giữ khi sao chép |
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

`generation_jobs.document_id` và `exams.document_id` vẫn là FK nguồn chính để tương thích. Job mới chọn nguồn chính theo UUID nhỏ nhất trong tập chuẩn hóa; hai bảng liên kết lưu toàn bộ tập. Migration thêm liên kết từ `document_id` lịch sử, không đổi request, hash hoặc nội dung đề cũ. Replay cũ được đối chiếu bằng cấu hình chuẩn hóa tại dịch vụ.

Tạo job khóa các hàng nguồn và ghi `job_documents` trong cùng giao dịch. Xóa mềm/retry-index cũng khóa nguồn, từ chối `DOCUMENT_IN_USE` khi nguồn thuộc job `QUEUED`/`RUNNING`, gồm cả liên kết phụ. Worker kiểm tra lại toàn bộ tập nguồn trước truy xuất.

## Liên kết với ChromaDB

Collection có manifest `embedding_model`, `dimension=768`, `metric=cosine`, `index_version` và phiên bản chunker. ID vector là chuỗi UUID của `document_chunks.id`; metadata gồm `document_id`, `owner_id`, `chunk_id`, `chunk_index`, `content_sha256`. Mỗi query lọc đúng owner và một tài liệu thuộc tập đã chọn trước khi hợp nhất kết quả. Chunk được đối chiếu lại với PostgreSQL.

Nếu Chroma trả cosine distance `d`, điểm similarity dùng so ngưỡng là `s = 1 - d`. Không trộn hai loại điểm trong `retrieval_score`. Đổi embedding model phải tạo collection mới và re-embed. Chỉ đặt tài liệu `READY` khi chunks và vectors khớp đúng phiên bản.

Một câu hỏi có thể có nhiều hàng `question_sources`. Tài liệu đã dùng làm nguồn được xóa mềm, không xóa cứng chunk đang được tham chiếu. Việc sửa học liệu tạo `document_id` mới để bảo toàn nguồn đã ghi trên đề.

`question_sources` lưu các nguồn thực sự được trích dẫn, khác với tập được chọn trong `exam_documents`. API suy ra `document_id`, `document_title` từ `question_sources → document_chunks → documents`, kể cả tài liệu đã xóa mềm. Không lấy tên nguồn do model hoặc metadata Chroma tự khai làm căn cứ.

Chính sách nguồn không sửa nội dung hoặc offset của chunk. Ngoại lệ do người dùng cho phép ngày 05/11/2026 chỉ xét đoạn kiến thức trần thuật trong “Gợi ý nghiên cứu”; câu hỏi, phương án, khóa đáp án và bài trả lời mẫu vẫn bị loại. Cho phép nguồn không đồng nghĩa giảng viên đã duyệt nội dung. Bằng chứng QA giữ phiên bản chính sách và các vùng nguồn thực tế để phân biệt các lượt thử.
