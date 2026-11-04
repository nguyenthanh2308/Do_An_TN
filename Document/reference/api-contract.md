# Tra cứu nhanh hợp đồng API dự kiến

Đối tượng: người triển khai frontend, backend và kiểm thử. Các endpoint dưới đây lấy từ [kiến trúc v1.3 mục 6](../specifications/SYSTEM_ARCHITECTURE.md) và [SRS v1.4 mục 6](../specifications/SRS.md). Trang này tóm tắt hợp đồng thiết kế, không thay cho OpenAPI của bản đang chạy. Tra schema thực tế tại `http://localhost:8000/openapi.json` hoặc Swagger `/docs`; ghi nhận chênh lệch thay vì coi tài liệu này là bằng chứng kiểm thử API.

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

## Trạng thái và mã lỗi

| Nhóm | Giá trị |
| --- | --- |
| Tài liệu | `PROCESSING`, `READY`, `EXTRACTION_FAILED`, `ERROR` |
| Job | `QUEUED`, `RUNNING`, `SUCCEEDED`, `PARTIAL_FAILED`, `FAILED`, `CANCELLED` |
| Đề | `DRAFT`, `REVIEWED` |
| Mã lỗi, không phải trạng thái | `PROCESS_INTERRUPTED`, `CONTEXT_NOT_FOUND`, `INDEX_INCONSISTENT`, `PROVIDER_QUOTA_EXHAUSTED`, `GENERATION_INTERNAL_ERROR`, `EXAM_NOT_REVIEWED`, `IDEMPOTENCY_CONFLICT` |

Phản hồi chi tiết `GET /generation-jobs/{id}` dự kiến có `progress_percent`, `requested_count`, `valid_count`, `failed_count`, `error_code`, `error_message`, `next_retry_at`, `exam_id`. Các trường cuối có thể `null`. `PUT` và `review` dùng `expected_updated_at` để tránh ghi đè phiên bản mới hơn. Xem [hướng dẫn job](../how-to/run-generation-job.md) khi triển khai.

`GENERATION_INTERNAL_ERROR` cho biết worker gặp lỗi bất ngờ. Khi database còn ghi được, backend giữ số câu đã lưu và chốt `PARTIAL_FAILED`/`FAILED` hoặc `CANCELLED` nếu đã yêu cầu hủy; thông báo không chứa traceback hoặc dữ liệu provider. Lỗi chốt job không được coi là model đã sinh thành công đủ số câu.

GET `/exams/{id}` trả JSON để giảng viên xem đáp án, lời giải, rubric và nguồn khi soát xét. File PDF/DOCX xuất ra chỉ chứa đề thi, không chứa các trường đó; bản hiện tại không có file đáp án hoặc export JSON.
