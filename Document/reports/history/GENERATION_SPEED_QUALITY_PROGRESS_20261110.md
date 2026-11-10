# Tiến độ tối ưu sinh đề — 10/11/2026

Kế hoạch [P0–P5](../../planning/GENERATION_SPEED_QUALITY_PLAN_20261109.md) đang triển khai. Bản mã đã thay đổi ở P0–P3, nhưng **chưa chứng minh tăng tốc hoặc tăng độ đúng** trên học liệu thật. Pilot đầu tiên bị lỗi tuyến Claude qua 9Router, nên dừng trước các cỡ đề tiếp theo. Giữ nguyên mục tiêu và cách đo trong [SRS](../../specifications/SRS.md).

| Phần | Đã code | Đã test | Kết luận hiện tại |
| --- | --- | --- | --- |
| P0: phép đo | Tách queue, retrieval, lập kế hoạch, dựng prompt, request sinh/kiểm chứng, pacing, hậu kiểm, checkpoint và thời gian POST→terminal; request lỗi mạng và job hủy/lỗi retrieval vẫn có metadata an toàn | Test backend và đường lỗi | Có thể phân tích thời gian từ checkpoint; chưa tạo số đo chất lượng |
| P1: chọn căn cứ | Nối tiền đề giữa hai đoạn trong cùng chunk khi có dấu nối lập luận rõ; giữ ID/offset; không ép Analyze chỉ theo số quote | Test phản ví dụ trùng tên môn, phạm vi nguồn và hồi quy | Heuristic có thể bỏ sót quan hệ không ghi từ nối; chưa xác nhận tăng chất lượng |
| P2: token/batch | JSON gọn; chỉ gửi evidence đã lên kế hoạch; batch ban đầu quá budget chia nhỏ; repair thử giảm phần tùy chọn trước khi báo lỗi; phản hồi hết token bị loại và thử cap đầy đủ | Test bảo toàn quote, slot, peer và ngân sách | Chưa đo giảm token/thời gian trên lượt model thành công; repair nhiều slot quá budget vẫn có thể dừng |
| P3: kiểm chứng | Bắt nhãn đáp án MCQ mâu thuẫn ghi rõ trước khi gọi Claude; chia review vượt budget; giữ peer đã duyệt và dừng generation khi judge lỗi | **420 passed, 1 skipped, 13 subtests** cho backend cuối, gồm test stop propagation; rà độc lập 99 test liên quan | Không thay Claude bằng Groq; cùng Claude vẫn có thể bỏ lọt sai chuyên môn/Bloom |
| P4: đồng thời | Chưa triển khai | Chưa thử | Để sau khi P1–P3 có bằng chứng chất lượng và provider ổn định; không tăng quota ứng dụng chỉ để nhanh hơn |
| P5: pilot/benchmark | Harness BE+FE hiện có | Một job 5 câu thất bại như dưới đây; 10/15/20 và mẫu 30 job chưa chạy | Chưa đạt benchmark; chưa có số liệu để tính p50/p90/p95 hoặc tỷ lệ đáp án/Bloom |

## Pilot 5 câu qua giao diện

Ngày 10/11/2026, dùng sáu bản sao QA của cùng bộ học liệu (tổng 19 chunk), profile `BALANCED`, 5 MCQ, ma trận 20/60/20. Job kết thúc **FAILED, 0/5 câu sau 123,314 giây**, mã `SEMANTIC_REVIEW_PROVIDER_ERROR`. [Kết quả browser](../../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/result.json), [checkpoint](../../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/job.json).

- Bốn request generation qua 9Router `kr/claude-sonnet-4.5` trả HTTP 500. Gemini `gemini-3.5-flash-lite` dự phòng trả một HTTP 200; request Claude kiểm chứng câu đó trả HTTP 500. Hệ thống không lưu câu chưa được kiểm chứng. Tổng sáu HTTP response: năm 500, một 200; không quan sát 429 hoặc phản hồi bị cắt.
- Tổng thời gian request provider 21,762 giây; chờ pacing 56,142 giây; usage proxy ghi 13.158 token. Checkpoint ghi queue 0,085 giây và POST→terminal 121,974 giây; harness browser đo 123,314 giây. Hai đồng hồ có điểm bắt đầu/kết thúc khác nhau, không cộng các giai đoạn thành tổng giả.
- Giao diện gửi đúng cấu hình và Idempotency-Key; owner, danh sách nguồn của đề QA và cổng xuất DRAFT được xác nhận. Các phép kiểm trên từng câu/citation trong `result.json` là `false` vì không có câu nào để kiểm, **không phải bằng chứng lẫn nguồn**. BE/FE và PostgreSQL vẫn hoạt động sau job.
- Một request số học công khai, rất ngắn tới cùng route Claude cũng nhận HTTP 500 sau 1,909 giây. Đây là quan sát hỗ trợ chẩn đoán tuyến 9Router/Claude đang lỗi; không chứng minh nguyên nhân gốc ở tài khoản, quota hay dịch vụ phía sau. Không gửi học liệu trong smoke và không lưu raw response.

Pilot dừng trước 10/15/20 câu để tránh lặp các request khi tuyến kiểm chứng trả lỗi. Không có câu nào để giảng viên hoặc agent chấm đáp án/Bloom. Một job lỗi không thể dùng để tính p95, so sánh chất lượng hoặc kết luận tối ưu P1–P3 thất bại/thành công. Dữ liệu cũ và đề QA DRAFT được giữ; không bật API trả phí, không xuất khóa, prompt hoặc nội dung nguồn ra log báo cáo.

## Điều kiện tiếp tục

1. Kiểm tra trạng thái tài khoản/route Kiro trong 9Router và xác nhận lại bằng một smoke ngắn trả HTTP 200; không suy ra credit còn là route đang chạy được.
2. Chạy lại cùng cấu hình 5 câu, rà từng câu/nguồn/Bloom. Nếu ổn mới mở rộng 10 → 15 → 20, giữ tất cả job lỗi trong mẫu số.
3. So sánh với mốc 05/11 theo đúng cấu hình và version; pilot tối thiểu ba lượt/cỡ chỉ để phát hiện hồi quy. Theo SRS cần mẫu lớn hơn và rubric giảng viên để nghiệm thu. Chỉ cân nhắc P4 sau khi có bằng chứng P1–P3 không làm giảm chất lượng.

Các kết quả cũ vẫn ở [báo cáo 05/11](MULTI_DOCUMENT_GENERATION_REPORT_20261105.md). Không đánh dấu toàn đồ án hoàn thành từ kết quả kỹ thuật này.
