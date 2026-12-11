# Tra cứu nhanh hợp đồng API dự kiến

Đối tượng: người triển khai frontend, backend và kiểm thử. Các endpoint dưới đây lấy từ [kiến trúc v1.3 mục 6](../specifications/SYSTEM_ARCHITECTURE.md) và [SRS v1.4 mục 6](../specifications/SRS.md). Trang này tóm tắt hợp đồng thiết kế, không thay cho OpenAPI của bản đang chạy. Tra schema thực tế tại `http://localhost:8000/openapi.json` hoặc Swagger `/docs`; ghi nhận chênh lệch thay vì coi tài liệu này là bằng chứng kiểm thử API.

Chọn nhiều học liệu được mô tả trong [bổ sung ngày 05/11](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md). Request một học liệu vẫn được hỗ trợ.

Theo cho phép rõ ràng của người dùng ngày 05/11/2026, đoạn kiến thức trần thuật trong “Gợi ý nghiên cứu” được xét làm nguồn. Ngoại lệ này không nhận câu hỏi, phương án MCQ, khóa đáp án hoặc câu trả lời/bài giải mẫu; không phải phê duyệt học thuật của giảng viên. Xem [quy tắc nguồn](question-contract.md#adapter-provider-hiện-hành--cập-nhật-23102026).

## Chế độ tạo nhanh — cập nhật 11/12/2026

Request tạo job có thêm `generation_mode`, nhận `STANDARD` (mặc định) hoặc `FAST`. Bỏ trường này giữ luồng theo ma trận tùy chỉnh. Với `FAST`, server chuẩn hóa phân bố thành `{"trung_binh":50,"kha":30,"gioi":20}` trước khi tính hash và lưu cấu hình. Câu mới giữ Remember/Understand, Apply/Analyze và 20% Giỏi (Evaluate với câu đóng, Create có thể dùng cho tự luận). Không đổi nhãn câu sai để cho qua.

Ví dụ phần cấu hình FAST: `"generation_mode":"FAST", "ability_distribution":{"trung_binh":50,"kha":30,"gioi":20}`. Các trường nguồn, số câu, dạng câu và profile giữ hợp đồng cũ. Không thêm cột database hay trường nội bộ vào response công khai.

Ở tuyến APIVN có bật kiểm chứng ngữ nghĩa, nhóm câu được sinh riêng rồi chấm chung trong mỗi wave. Blind review và claim review theo cấu hình hiện hành, exact evidence/owner và kiểm tra trùng vẫn chạy trước khi lưu. Packet chấm quá lớn được chia theo ngân sách hiện có. Số lượt gọi không cố định vì có retry, chia packet và sửa câu thiếu. Giữ DRAFT để giảng viên duyệt.

## Quy ước

| Mục | Giá trị |
| --- | --- |
| Tiền tố | `/api/v1` |
| Xác thực | JWT cho mọi endpoint trừ login; kiểm tra quyền tại server |
| Tài nguyên không thuộc quyền | `404`, không tiết lộ sự tồn tại |
| Tuyến admin | Chỉ `role=admin`; teacher nhận `403` |
| Mật khẩu lần đầu | `must_change_password=true`: chỉ cho đổi mật khẩu; nghiệp vụ khác trả `403 PASSWORD_CHANGE_REQUIRED` |
| Token thiếu/sai | `401` |
| Danh sách | `page >= 1`, `page_size` mặc định 20, tối đa 100 |
| Upload | `multipart/form-data`; thành công `202` với `document_id`, `PROCESSING` |
| Tạo job | Header `Idempotency-Key` dài 8–100 ký tự; thành công `202` và `Location` |
| Lỗi | JSON `{code, message, request_id, details}`; không lộ key, stack trace, đường dẫn nội bộ |

## Danh mục endpoint

| Method | Endpoint | Thành công | Lỗi hoặc điều kiện đáng chú ý |
| --- | --- | --- | --- |
| POST | `/auth/login` | `200` token, `must_change_password` | `401` sai thông tin; `429` quá tần suất |
| POST | `/auth/change-password` | `200`, yêu cầu đăng nhập lại | `401` sai mật khẩu hiện tại; `422` mật khẩu mới không hợp lệ |
| POST | `/admin/teachers` | `201` tạo teacher; không trả mật khẩu | `403` không phải admin; `409` email trùng; `422` dữ liệu sai |
| GET | `/admin/teachers` | `200` danh sách teacher phân trang | `403` không phải admin; không trả password_hash |
| POST | `/admin/teachers/{id}/reset-password` | `200`, buộc teacher đổi lần sau | `403` không phải admin; `404` teacher không tồn tại |
| POST | `/documents/upload` | `202` `PROCESSING` | `413` quá 20 MiB; `415` sai định dạng |
| POST | `/documents/{id}/retry-index` | `202` khi có lỗi có thể thử lại | `409` nếu `READY`/đang xử lý; không OCR |
| GET | `/documents` | `200` danh sách phân trang | Không trả `file_path` máy chủ |
| GET | `/documents/{id}/chunks` | `200` chunks và vị trí nguồn | `404` không có quyền |
| POST | `/generation-jobs` | `202` job mới; `200` job cũ đã kết thúc khi gửi lặp hợp lệ | `422` cấu hình sai; `409` tài liệu chưa READY hoặc key trùng khác payload |
| GET | `/generation-jobs/{id}` | `200` trạng thái, bộ đếm và lỗi | Job lỗi sau `202` vẫn được đọc qua endpoint này |
| POST | `/generation-jobs/{id}/cancel` | `202` đang chờ hủy; `200` đã hủy | `409` đã hoàn tất |
| GET | `/exams` | `200` danh sách phân trang | Theo quyền owner/admin |
| GET | `/exams/{id}` | `200` nội dung và nguồn | Có `review_status` |
| PUT | `/exams/{id}` | `200` lưu sửa, về `DRAFT` | `409` xung đột `expected_updated_at` |
| POST | `/exams/{id}/review` | `200` đặt `REVIEWED` | `409` dữ liệu thay đổi hoặc thiếu bằng chứng |
| POST | `/exams/{id}/copy` | `201` bản sao `DRAFT` | Không gọi LLM |
| DELETE | `/exams/{id}` | `204` | Không xóa tài liệu nguồn |
| GET | `/exams/{id}/export?format=pdf\|docx` | `200` file đề thi | Cần `REVIEWED`; nếu không `409 EXAM_NOT_REVIEWED`; format khác `422` |

## Hợp đồng tài khoản

Admin đầu tiên được tạo bằng lệnh bootstrap cục bộ một lần; hệ thống không có mật khẩu mặc định hoặc endpoint tự đăng ký. `POST /admin/teachers` nhận `email`, `full_name`, `temporary_password`; reset nhận `temporary_password`. `POST /auth/change-password` nhận `current_password`, `new_password`. Mật khẩu tạm thời/mới dài 12–72 byte UTF-8. Không trả hoặc ghi log mật khẩu/hash.

Admin chuyển mật khẩu tạm thời cho giảng viên ngoài hệ thống. Tài khoản mới/được reset có `must_change_password=true`. Sau đổi/đặt lại, `credential_version` tăng và JWT cũ không còn hợp lệ. Login trả cờ để frontend chuyển đến màn đổi mật khẩu; đổi xong phải đăng nhập lại.

## Request tạo job

```json
{
  "document_id": "16d4382b-417f-4d44-805f-cf181cf03d12",
  "question_count": 20,
  "ability_distribution": {"trung_binh": 40, "kha": 40, "gioi": 20},
  "question_types": ["MCQ"],
  "exam_profile": "BALANCED",
  "language": "vi"
}
```

`question_count` nhận 1–50. Tổng ba phần trăm phải bằng 100. `question_types` không rỗng, không trùng và chỉ gồm `MCQ`, `TRUE_FALSE`, `ESSAY` ở job mới. `FILL_BLANK` trả 422. `exam_profile` là `BALANCED` hoặc `THEORY`, mặc định `BALANCED`; giá trị khác trả 422. `language` là `vi` hoặc `en`. Tài liệu phải `READY` và thuộc quyền người gửi. Xem [bổ sung đặc tả](../specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md).

Request cung cấp đúng một trong hai trường: `document_id` hoặc `document_ids`. Mảng `document_ids` có 1–20 UUID không trùng; thiếu cả hai, gửi cả hai, mảng rỗng/trùng/quá 20 trả `422`. Ví dụ chọn hai học liệu:

```json
{
  "document_ids": ["00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000002"],
  "question_count": 20,
  "ability_distribution": {"trung_binh": 20, "kha": 60, "gioi": 20},
  "question_types": ["MCQ"],
  "exam_profile": "BALANCED",
  "language": "vi"
}
```

Tất cả học liệu phải còn hoạt động, thuộc người gửi và `READY`. Có nguồn không tồn tại/không thuộc quyền trả `404 DOCUMENT_NOT_FOUND`; có nguồn chưa sẵn sàng trả `409 DOCUMENT_NOT_READY`. Backend không tự bỏ nguồn lỗi khỏi tập đã chọn.

Tập nguồn được sắp theo UUID trước khi tính hash idempotency. Đảo thứ tự `document_ids` không tạo request khác. `document_id=x` và `document_ids=[x]` có cùng cấu hình chuẩn hóa. Replay còn đối chiếu cấu hình cũ sau chuẩn hóa mà không ghi lại request/hash lịch sử. Quyền và trạng thái nguồn vẫn được kiểm tra. Cùng owner/key/cấu hình trả job cũ; đổi tập nguồn hoặc cấu hình khác với cùng key trả `409 IDEMPOTENCY_CONFLICT`.

GET job có `document_ids`. GET đề giữ `document_id` chính để tương thích, thêm `document_ids` và `selected_documents: [{id, title}]`. Mỗi citation có `document_id`, `document_title` lấy từ chunk/tài liệu trong PostgreSQL. Bản sao đề giữ toàn bộ tập nguồn đã chọn. Nguồn được chọn có thể chưa được câu nào trích dẫn; đối chiếu tập đã chọn với các citation để xem bao phủ thực tế.

Xóa mềm hoặc retry-index một nguồn của job `QUEUED`/`RUNNING` trả `409 DOCUMENT_IN_USE`. Sau khi job kết thúc, xóa mềm không làm mất quote hoặc tên nguồn trong đề lịch sử.

## Trạng thái và mã lỗi

| Nhóm | Giá trị |
| --- | --- |
| Tài liệu | `PROCESSING`, `READY`, `EXTRACTION_FAILED`, `ERROR` |
| Job | `QUEUED`, `RUNNING`, `SUCCEEDED`, `PARTIAL_FAILED`, `FAILED`, `CANCELLED` |
| Đề | `DRAFT`, `REVIEWED` |
| Mã lỗi, không phải trạng thái | `PROCESS_INTERRUPTED`, `CONTEXT_NOT_FOUND`, `INDEX_INCONSISTENT`, `MULTI_DOCUMENT_BUDGET_TOO_SMALL`, `DOCUMENT_IN_USE`, `PROVIDER_QUOTA_EXHAUSTED`, `GENERATION_INTERNAL_ERROR`, `EXAM_NOT_REVIEWED`, `IDEMPOTENCY_CONFLICT` |

Phản hồi chi tiết `GET /generation-jobs/{id}` có `progress_percent`, `requested_count`, `valid_count`, `failed_count`, `error_code`, `error_message`, `next_retry_at`, `exam_id`. Các trường cuối có thể `null`. `PUT` và `review` dùng `expected_updated_at` để tránh ghi đè phiên bản mới hơn. Xem [hướng dẫn job](../how-to/run-generation-job.md) khi triển khai.

`GENERATION_INTERNAL_ERROR` cho biết worker gặp lỗi bất ngờ. Khi database còn ghi được, backend giữ số câu đã lưu và chốt `PARTIAL_FAILED`/`FAILED` hoặc `CANCELLED` nếu đã yêu cầu hủy; thông báo không chứa traceback hoặc dữ liệu provider. Lỗi chốt job không được coi là model đã sinh thành công đủ số câu.

GET `/exams/{id}` trả JSON để giảng viên xem đáp án, lời giải, rubric và nguồn khi soát xét. File PDF/DOCX xuất ra chỉ chứa đề thi, không chứa các trường đó; bản hiện tại không có file đáp án hoặc export JSON.
