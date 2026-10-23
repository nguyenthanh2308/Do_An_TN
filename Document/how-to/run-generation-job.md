# Triển khai job sinh đề và xử lý hạn mức Gemini

Dùng hướng dẫn này khi xây dựng tác vụ sinh đề bất đồng bộ của bản demo một backend instance. Kết quả cần có là job lưu được trạng thái và phần câu hợp lệ qua lỗi tạm thời. Đây là chỉ dẫn triển khai theo phương án kiến trúc, chưa phải mô tả hệ thống đang chạy.

## Điều kiện trước khi làm

Backend dùng FastAPI `BackgroundTasks`, Uvicorn `workers=1` và PostgreSQL cho job/checkpoint. Biết model generation, embedding và quota RPM/TPM/RPD thực tế của project. API key chỉ có ở server. Xem [hợp đồng API](../reference/api-contract.md) và [cấu hình](../reference/configuration.md).

## Các bước

1. Xác thực giảng viên, quyền với tài liệu và trạng thái `READY`. Kiểm tra `question_count` 1–50, tổng tỷ lệ ba mức bằng 100, danh sách loại câu hợp lệ và `Idempotency-Key` dài 8–100 ký tự.
2. Tạo `request_hash` từ cấu hình chuẩn hóa. Trong giao dịch, ghi `generation_jobs` ở `QUEUED` cùng `request_config` bất biến và kế hoạch slot. Cùng owner/key/payload thì trả job cũ; cùng key với payload khác trả `409 IDEMPOTENCY_CONFLICT`.
3. Trả HTTP `202` với `job_id` và `Location` sau khi giao dịch đã commit. Đặt `BackgroundTasks` xử lý job; chỉ một job generation được `RUNNING` tại một thời điểm. Dùng một giới hạn provider chung cho generation và embedding trong cùng tiến trình.
4. Lập kế hoạch chủ đề từ tên, chương/mục và các đoạn đại diện. Từ lượt đầu, truy vấn **toàn bộ** chunks của tài liệu theo nhiều chủ đề, với lọc `owner_id` và `document_id`. Với tài liệu ngắn hơn candidate_k, xét tất cả chunks. Chọn context theo ngân sách token của từng nhóm câu.
5. Gom các slot có cùng mức năng lực theo kích thước batch phù hợp. Số lần gọi phụ thuộc context, token đầu ra, lỗi và số câu thiếu; không cố định ba lượt. Kiểm tra quota riêng theo project/model/API trước mỗi lượt, gồm retry, repair và đếm token nếu API đó chịu hạn mức.
6. Với `429` ngắn hạn, `5xx` hoặc lỗi mạng tạm thời, thử lại tối đa ba lần sau lượt đầu. Chờ 2, 8 và 32 giây cộng jitter 0–1 giây; nếu provider cho `Retry-After` dài hơn thì dùng mốc dài hơn. Không retry tự động với `401`, `403` hoặc model không tồn tại.
7. Kiểm tra từng câu theo schema, slot, bằng chứng và trùng lặp. Giữ câu đã đạt; không loại cả nhóm vì một câu sai. Chỉ gửi lại slot lỗi/thiếu trong tối đa một lượt repair mỗi batch và tăng `repair_count`. Với adapter hiện hành, model chọn mã chứng cứ và backend giải mã quote/offset trước kiểm tra.
8. Sau mỗi batch, lưu câu hợp lệ và checkpoint trong giao dịch ngắn, kể cả khi batch không thêm được câu. Cache vector kiểm trùng trong từng job. Nếu không gọi được embedding để xác minh trùng, không âm thầm chấp nhận câu. Không giữ giao dịch mở khi chờ Gemini.
9. Sau lượt đầu, thực hiện tối đa một lượt sinh bổ sung cho slot chưa được chấp nhận, ưu tiên chủ điểm nguồn chưa dùng. Không cộng lặp số thất bại khi thử lại cùng slot. Đặt `SUCCEEDED` khi đủ câu qua kiểm tra kỹ thuật, `PARTIAL_FAILED` khi có một phần, `FAILED` khi không có câu. Nội dung và Bloom vẫn chờ giảng viên soát xét ở DRAFT.
10. Phân biệt giới hạn theo phút và quota ngày; `RESOURCE_EXHAUSTED` đơn lẻ chưa đủ để kết luận hết quota ngày. Hết quota ngày ghi `PROVIDER_QUOTA_EXHAUSTED` và giữ cả câu đã hợp lệ trước khi lượt repair gặp lỗi. Không tự chuyển sang API trả phí hay model local.

## Hủy và khởi động lại

Job `QUEUED` bị hủy chuyển `CANCELLED`; tác vụ nền phải đọc lại trạng thái trước khi chạy. Job `RUNNING` ghi `cancel_requested_at`; sau khi thấy cờ hủy, không gửi yêu cầu mới hoặc lưu kết quả của yêu cầu đang bay. Không hứa hủy được request Gemini đã nhận.

Khi backend restart, xử lý cờ hủy trước. Đối chiếu `QUEUED`/`RUNNING` còn dang dở với dữ liệu đã lưu: đủ câu thì `SUCCEEDED`; có một phần thì `PARTIAL_FAILED`; không có câu thì `FAILED`. Job chưa đủ kết quả nhận `PROCESS_INTERRUPTED`. Không tự chạy lại job cũ; giảng viên tạo job mới cho phần thiếu.

## Kiểm tra kết quả

Thử cùng `Idempotency-Key` hai lần với cùng body và một lần với body khác. Mô phỏng `429`, hết quota ngày, hủy khi `QUEUED`/`RUNNING`, restart sau một batch và lỗi sau khi đã trả `202`. Kiểm tra số câu hợp lệ luôn khớp hàng đã lưu. `PROCESS_INTERRUPTED` phải nằm ở `error_code`, không xuất hiện như trạng thái job.

Giải thích đánh đổi một tiến trình ở [kiến trúc hệ thống](../explanation/system-boundaries-and-architecture.md).
