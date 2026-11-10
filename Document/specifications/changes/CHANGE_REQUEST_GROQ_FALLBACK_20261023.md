# Bổ sung generation dự phòng Groq — 23/10/2026

Loại tài liệu: tham chiếu thay đổi. Đối tượng: người triển khai và người đối chiếu đặc tả.

Người dùng yêu cầu bổ sung Groq trong hội thoại ngày 23/10/2026. Thay đổi này mở rộng điều kiện “chỉ Gemini” ở REQ-SCP-06 và kiến trúc §2.1, nhưng giữ ràng buộc không trả phí. Đây là yêu cầu thay đổi của chủ dự án, **không phải bằng chứng GVHD đã phê duyệt lại SRS/kiến trúc hoặc nghiệm thu chất lượng**. Hai bản Word baseline chưa chứa bổ sung này.

## Phạm vi

- Generation chính: `gemini-3.5-flash-lite` qua Gemini Developer API Free Tier.
- Generation dự phòng: `openai/gpt-oss-120b` qua GroqCloud Free Plan, do người dùng xác nhận chưa bật Billing.
- Embedding: vẫn `gemini-embedding-001`, 768 chiều. Không đổi model/vector space khi generation failover.
- Không huấn luyện model, không tải model local, không tích hợp ngân hàng câu hỏi.
- Không chọn service tier trả phí, không tạo hoặc xoay key/account để vượt quota.

## Yêu cầu bổ sung và tiêu chí kiểm tra

| ID | Quy tắc | Bằng chứng cần có |
| --- | --- | --- |
| REQ-FB-01 | Khóa chỉ ở backend `.env`; thiếu Groq key thì không gọi Groq | Test key trống giữ lỗi primary; scan evidence không có secret |
| REQ-FB-02 | Chỉ chuyển khi lỗi vận hành Gemini: quota, rate-limit sau retry, network, provider/model/quyền không khả dụng hoặc request vượt ngân sách | Test primary quota → Groq; không chuyển vô hạn khi JSON/schema sai |
| REQ-FB-03 | Chỉ gửi slot chưa được chấp nhận; bảo toàn kết quả hợp lệ của cả hai provider khi provider sau lỗi | Test primary partial và Groq lỗi ở nhóm sau; kết quả đã lưu không bị thay thế |
| REQ-FB-04 | Mọi kết quả phải qua cùng Pydantic, evidence/owner và kiểm tra trùng | Unknown evidence bị từ chối; strict JSON không thay kiểm chứng ngữ nghĩa |
| REQ-FB-05 | Tối đa một repair trong mỗi batch gốc, chia sẻ giữa Gemini và Groq | Không dùng fallback để reset ngân sách repair; retry transport tính riêng |
| REQ-FB-06 | Groq dùng context gọn, giữ nguyên quote/offset, 1–2 slot/request; không gửi nguyên context lớn của Gemini | Kiểm tra budget và tokenizer; quote quá lớn bị từ chối, không cắt âm thầm |
| REQ-FB-07 | Điều phối từng provider dưới ngân sách ứng dụng; tôn trọng `retry-after`; dừng/chờ khi tất cả hết quota | Test rolling minute/oversize/429; không tự nâng cấp thanh toán |
| REQ-FB-08 | Lưu provider/model thực tế, slot và usage/HTTP metadata không nhạy cảm trong checkpoint | `provider_events`, `question_provenance`; `provider_model` là model thực tế hoặc `mixed` nếu nhiều model |
| REQ-FB-09 | Báo riêng số đo và lỗi của từng provider/cấu hình; không suy luận chất lượng từ tên hoặc số tham số model | Báo cáo fallback có cả baseline bị hủy và bản tối ưu; đánh giá nội dung thủ công riêng |

## Thực thi hiện tại

`generation_fallback.py` điều phối Gemini → Groq, không retry lại các câu đã đạt. Khi gặp tín hiệu quota ngày, circuit breaker bảo thủ giữ provider trong cooldown 24 giờ. Lỗi tạm sau retry giữ cooldown 60 giây. Các trạng thái này nằm trong RAM, không phải đồng hồ reset quota chính thức; restart làm mất counter/cooldown. Quota thật vẫn do provider quyết định.

`provider_model` khi QUEUED vẫn thể hiện model primary dự kiến. Sau checkpoint có câu được lưu, trường này nhận model thực tế hoặc `mixed`. Model của từng slot được giữ trong `checkpoint_json.question_provenance`. Không thêm bảng hoặc đổi hợp đồng API đề thi/xuất file.

Có một provider request tại một thời điểm trong một tiến trình. Pacing/circuit breaker không điều phối nhiều worker hoặc các ứng dụng khác dùng chung project/tổ chức. Hủy được xác nhận ở ranh giới batch; chưa bảo đảm hủy tức thì khi generator đang chờ quota hoặc request đang bay.

## Liên quan

- [Cấu hình](../../reference/configuration.md).
- [Chuẩn bị demo](../../how-to/prepare-ai-demo.md).
- [Kết quả kiểm thử và đánh giá](../../reports/history/GROQ_FALLBACK_REPORT_20261023.md).
