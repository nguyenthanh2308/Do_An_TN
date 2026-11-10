# Triển khai job sinh đề và xử lý hạn mức Gemini

Dùng hướng dẫn này khi xây dựng tác vụ sinh đề bất đồng bộ của bản demo một backend instance. Kết quả cần có là job lưu được trạng thái và phần câu hợp lệ qua lỗi tạm thời. Đây là chỉ dẫn triển khai theo phương án kiến trúc, chưa phải mô tả hệ thống đang chạy.

## Điều kiện trước khi làm

Backend dùng FastAPI `BackgroundTasks`, Uvicorn `workers=1` và PostgreSQL cho job/checkpoint. Biết model generation, embedding và quota RPM/TPM/RPD thực tế của project. API key chỉ có ở server. Xem [hợp đồng API](../reference/api-contract.md) và [cấu hình](../reference/configuration.md).

Chọn nhiều học liệu theo [bổ sung ngày 05/11](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md); giữ một worker và cùng cơ chế kiểm tra nguồn/Bloom.

Áp dụng ngoại lệ người dùng cho phép rõ ràng ngày 05/11/2026: chỉ xét đoạn kiến thức trần thuật trong “Gợi ý nghiên cứu”. Tiếp tục loại câu hỏi, phương án MCQ, khóa đáp án và câu trả lời/bài giải mẫu. Không coi thay đổi phạm vi nguồn là phê duyệt học thuật của giảng viên.

## Các bước

1. Xác thực giảng viên và kiểm tra toàn bộ nguồn còn hoạt động, cùng thuộc người gửi, `READY`. Nhận đúng một dạng `document_id` hoặc `document_ids` gồm 1–20 UUID không trùng. Kiểm tra `question_count` 1–50, tổng tỷ lệ bằng 100, loại câu và `Idempotency-Key` dài 8–100 ký tự.
2. Sắp tập nguồn theo UUID rồi tính `request_hash`. Khóa các hàng nguồn và ghi `generation_jobs` ở `QUEUED`, `request_config` cùng `job_documents` trong một giao dịch. Đảo thứ tự nguồn không tạo cấu hình khác; replay cũ được chuẩn hóa khi đối chiếu. Cùng owner/key/cấu hình trả job cũ; khác cấu hình trả `409 IDEMPOTENCY_CONFLICT`.
3. Trả HTTP `202` với `job_id` và `Location` sau khi giao dịch đã commit. Đặt `BackgroundTasks` xử lý job; chỉ một job generation được `RUNNING` tại một thời điểm. Dùng một giới hạn provider chung cho generation và embedding trong cùng tiến trình.
4. Worker kiểm tra lại toàn bộ tập nguồn rồi truy xuất nhiều chủ đề riêng từng tài liệu, lọc đúng owner/document và vùng bài giảng cho phép. Hợp nhất ứng viên; giữ ít nhất một chunk nguyên vẹn mỗi tài liệu trước khi phân bổ phần token còn lại. Không đủ ngân sách thì dừng với `MULTI_DOCUMENT_BUDGET_TOO_SMALL`, không bỏ nguồn hoặc cắt quote.
5. Gom các slot có cùng mức năng lực theo kích thước batch phù hợp. Số lần gọi phụ thuộc context, token đầu ra, lỗi và số câu thiếu; không cố định ba lượt. Kiểm tra quota riêng theo project/model/API trước mỗi lượt, gồm retry, repair và đếm token nếu API đó chịu hạn mức.
6. Với `429` ngắn hạn, `5xx` hoặc lỗi mạng tạm thời, thử lại tối đa ba lần sau lượt đầu. Chờ 2, 8 và 32 giây cộng jitter 0–1 giây; nếu provider cho `Retry-After` dài hơn thì dùng mốc dài hơn. Không retry tự động với `401`, `403` hoặc model không tồn tại.
7. Kiểm tra từng câu theo schema, slot, bằng chứng, review ngữ nghĩa và trùng lặp. Giữ phần đạt. Lỗi cục bộ/schema có tối đa một lượt repair mỗi batch. Worker hoãn slot bị verdict ngữ nghĩa loại sang lượt bổ sung với `SEMANTIC_REPAIR_DEFERRED`. Model chọn mã chứng cứ; backend giải mã và kiểm tra quote/offset trước khi lưu.
8. Sau mỗi batch, lưu câu hợp lệ và checkpoint trong giao dịch ngắn. Giữ toàn bộ tập nguồn trong `exam_documents`; mỗi citation chỉ nhận chunk của nguồn đã chọn. Cache vector kiểm trùng; không nhận câu nếu bước kiểm trùng không xác minh được. Không giữ giao dịch mở khi chờ provider.
9. Sau lượt đầu, thực hiện tối đa một lượt sinh bổ sung cho slot chưa được chấp nhận, ưu tiên chủ điểm nguồn chưa dùng. Không cộng lặp số thất bại khi thử lại cùng slot. Đặt `SUCCEEDED` khi đủ câu qua kiểm tra kỹ thuật, `PARTIAL_FAILED` khi có một phần, `FAILED` khi không có câu. Nội dung và Bloom vẫn chờ giảng viên soát xét ở DRAFT.
10. Phân biệt giới hạn theo phút và quota ngày; `RESOURCE_EXHAUSTED` đơn lẻ chưa đủ để kết luận hết quota ngày. Hết quota ngày ghi `PROVIDER_QUOTA_EXHAUSTED` và giữ cả câu đã hợp lệ trước khi lượt repair gặp lỗi. Không tự chuyển sang API trả phí hay model local.

## Hủy và khởi động lại

Job `QUEUED` bị hủy chuyển `CANCELLED`; tác vụ nền phải đọc lại trạng thái trước khi chạy. Job `RUNNING` ghi `cancel_requested_at`; sau khi thấy cờ hủy, không gửi yêu cầu mới hoặc lưu kết quả của yêu cầu đang bay. Không hứa hủy được request Gemini đã nhận.

Khi một học liệu thuộc job `QUEUED`/`RUNNING`, từ chối xóa mềm và retry-index bằng `409 DOCUMENT_IN_USE`, kể cả nguồn phụ. Sau khi job kết thúc, giữ quote và tên nguồn cho đề lịch sử khi tài liệu được xóa mềm.

Khi backend restart, xử lý cờ hủy trước. Đối chiếu `QUEUED`/`RUNNING` còn dang dở với dữ liệu đã lưu: đủ câu thì `SUCCEEDED`; có một phần thì `PARTIAL_FAILED`; không có câu thì `FAILED`. Job chưa đủ kết quả nhận `PROCESS_INTERRUPTED`. Không tự chạy lại job cũ; giảng viên tạo job mới cho phần thiếu.

## Kiểm tra kết quả

Thử cùng `Idempotency-Key` hai lần với cùng body và một lần với body khác. Mô phỏng `429`, hết quota ngày, hủy khi `QUEUED`/`RUNNING`, restart sau một batch và lỗi sau khi đã trả `202`. Kiểm tra số câu hợp lệ luôn khớp hàng đã lưu. `PROCESS_INTERRUPTED` phải nằm ở `error_code`, không xuất hiện như trạng thái job.

Thử đảo thứ tự `document_ids`, replay request một nguồn cũ, nguồn trùng/khác owner/chưa READY, xóa nguồn phụ khi job còn hoạt động và ngân sách không giữ đủ các file. Đối chiếu `selected_documents` với `sources[].document_id`, tên tài liệu và offset gốc. Báo riêng các nguồn chưa có citation; đủ số câu không bảo đảm đủ bao phủ hoặc đúng nội dung. Không dùng câu hỏi có sẵn làm nguồn sinh bù.

Ghi phiên bản chính sách và vùng nguồn thực tế của mỗi lượt. Kiểm tra đoạn trần thuật được phép trong “Gợi ý nghiên cứu”, đồng thời xác nhận câu hỏi/phương án/đáp án mẫu vẫn bị loại. Giữ lượt dùng chính sách cũ để đối chiếu; không gắn nhãn chính sách mới cho checkpoint từ backend chưa nạp thay đổi.

Giải thích đánh đổi một tiến trình ở [kiến trúc hệ thống](../explanation/system-boundaries-and-architecture.md).
