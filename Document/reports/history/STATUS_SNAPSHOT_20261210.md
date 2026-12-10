# Trạng thái triển khai và nghiệm thu

> Cập nhật mới nhất: [tối ưu tốc độ 10/12/2026](#cập-nhật-tốc-độ-ngày-10122026). Đã có mẫu 5 câu nhanh hơn; chất lượng học thuật và benchmark 10/15/20 câu trên bản mới chưa đạt/chưa đo.

Các mốc lịch sử trước cập nhật 10/12/2026 được giữ để đối chiếu:

| Trạng thái | Mốc đã ghi nhận |
| --- | --- |
| Đặc tả | Hệ thống sinh câu hỏi mới từ học liệu đã chọn. Giảng viên duyệt đề trước khi xuất PDF/DOCX. [SRS](../../specifications/SRS.md) |
| Triển khai | Chọn nhiều học liệu, kiểm chứng đáp án/Bloom/lời giải và giữ đề DRAFT. Cấu hình đo dùng APIVN `deepseek-v4.1-flash` cho sinh/soát xét, Gemini cho embedding. Bộ lọc nguồn v6 loại đáp án HS trong dòng bảng DOCX và mục tiêu bài học. Tuyến APIVN có thêm tối đa hai vòng cứu slot còn thiếu, dừng khi hai vòng cứu liên tiếp không tiến triển và báo số câu thiếu theo mức năng lực. Với **một học liệu**, bộ chọn nguồn câu Khá ưu tiên quy tắc có điều kiện/kết quả cụ thể và chuyển sang chunk khác khi câu trước dùng cùng chunk không đạt. Sau phép đo 15 câu, thay đổi chọn nguồn này đã được thu hẹp, chưa đo model thật lại ở chế độ nhiều học liệu. |
| Kiểm thử | Backend sau bản sửa cuối đạt **467 passed, 1 skipped, 13 subtests passed**. Lượt model thật mới trên hai giáo án Tuần 9–10 đạt **10/10**; trên bài giảng Pháp luật đạt **15/15** và **20/20**, với 24/24 và 34/34 trích dẫn khớp chính xác chunk. Các lượt thử trước chỉ đạt một phần vẫn được giữ trong [benchmark](../BENCHMARK_REPORT.md) để thấy biến thiên theo nguồn và cấu hình. [Số đo mới](GENERATION_COMPLETENESS_20261119.md) chưa chứng minh tỷ lệ thành công trên mọi đề. |
| Nghiệm thu | **Đạt số lượng ở ba lượt thử mới, chưa chứng minh độ đúng học thuật hoặc sự ổn định.** Soát tay đề 20 câu còn một câu thiếu mốc hiệu lực văn bản và một câu lộ loại vi phạm trong phần dẫn. Đề 15/20 câu mất 14–18 phút, chủ yếu chờ quota API. Giảng viên phải kiểm tra đáp án, nguồn và Bloom; mọi đề QA giữ DRAFT. [Chi tiết](GENERATION_COMPLETENESS_20261119.md) |

Đọc [audit RAG mới nhất](RAG_QUALITY_AUDIT_20261110.md) để xem lỗi đã sửa và phần còn mở. Xem [bản đối chiếu đầy đủ theo các mốc cũ](STATUS_SNAPSHOT_20261110.md) khi cần truy lại AC hoặc bằng chứng.

<!-- latency-20261209-status -->
## Cập nhật tối ưu tốc độ ngày 09/12/2026

Đặc tả về ma trận, owner, học liệu đã chọn và duyệt DRAFT → REVIEWED được giữ nguyên. Chưa nghiệm thu toàn bộ dự án dựa trên các lượt đo này.

| Hạng mục | Đã code | Bằng chứng đã test | Đạt benchmark/chất lượng? |
| --- | --- | --- | --- |
| Xử lý song song, gom nhóm theo năng lực, retry đúng bước, timeout tổng | Có; ngân sách APIVN vẫn 4 RPM/30.000 TPM; nhóm tối đa 4 cơ bản/2 Khá/1 Giỏi | 344 test offline và 24 subtest; khóa giả; không chạy fixture dọn database | Chưa đủ mẫu để kết luận p50/p90/p95 hoặc độ ổn định |
| Trích dẫn thay khung vận dụng dư thừa | Có; mọi citation câu Khá phải trong gói đã gửi; giữ blind/claim review | Test nguồn ngoài packet, sai đáp án, mâu thuẫn lời giải vẫn bị loại | Không suy ra mọi câu đúng từ việc qua validator |
| 5 câu theo ma trận hỗn hợp, phiên bản trung gian | Có | 5/5 sau 261,85 s, 9 lượt provider; mốc trước sửa 4/5 sau 1.241,97 s/32 lượt | Có cải thiện ở mẫu này; nhãn Apply và chất lượng còn cần giảng viên soát |
| 10 câu hỗn hợp sau bỏ frame/chia nhóm | Có | PARTIAL_FAILED 8/10 sau 976,15 s, 39 lượt | **Chưa đạt**, còn thiếu câu và chậm; đo trước bổ sung giới hạn nhóm 4/2/1 |
| 4 câu Khá để chẩn đoán bản giới hạn nhóm nhỏ | Có | Hủy, giữ 1/4 sau 395,05 s, 18 lượt; lượt đầu cả 4 bị đánh giá Understand | **Chưa đạt**; không dùng lượt bị hủy làm thời gian hoàn thành |
| Đối chứng 10 câu cơ bản trên bản cuối | Có; chỉ thay ma trận của job QA, không đổi mặc định hệ thống | SUCCEEDED 10/10 sau 381,73 s, 20 lượt; 10/10 nguồn khớp, đúng owner và hai tài liệu | Đạt số lượng tự động; **chưa đạt học thuật**: có câu lộ đáp án trong stem và dẫn quan niệm chưa rõ |
| 15/20 câu với bản cuối | Thuật toán dùng chung | Chưa đo lại bằng model thật trong phiên này | **Chưa xác nhận** |

Backend đã áp dụng bản cuối; frontend tiếp tục chạy. Các đề thử giữ DRAFT, chưa duyệt/xuất. Không tuyên bố đã chạy lại toàn bộ integration suite hoặc đồ án đã hoàn thiện. Chi tiết cấu hình, SDK, máy đo, từng job, lỗi và các giới hạn nằm trong [benchmark ngày 09/12](BENCHMARK_SNAPSHOT_20261210.md#đo-tốc-độ-apivn-ngày-09122026) và [bằng chứng test](../../evidence/latency-20261209/offline-verification.json).
<!-- /latency-20261209-status -->

<!-- latency-20261210-status -->
## Cập nhật tốc độ ngày 10/12/2026

| Yêu cầu/ticket | Đã chốt đặc tả | Đã code | Bằng chứng đã test | Đạt/chưa đạt và rủi ro mở | File liên quan |
| --- | --- | --- | --- | --- | --- |
| Sửa đúng bản nháp thay vì sinh lại toàn bộ | Giữ đúng ma trận, nguồn/owner và kiểm chứng | Có; một lượt sửa đích/slot Khá trong budget cũ, tối đa hai draft nội bộ/slot | Kiểm thử hủy, foreign evidence, budget, fallback; job thật a771c9a1 dùng đúng một repair call | Đạt wiring; chưa chứng minh mọi câu sửa đúng học thuật | semantic_verifier.py, generation_fallback.py, llm_generator.py, job_runner.py |
| Giảm thời gian hoàn tất, giữ quota | Chung 4 RPM/30k TPM, concurrency 1–3 | Cấu hình local đã áp dụng 3; mẫu/code default vẫn 2 | Cùng nguồn/ma trận/code: 5/5, 446,542 s/19 lượt → 5/5, 272,849 s/14 lượt | Lượt sau nhanh hơn 38,90%; n=1/cấu hình, timeout khác nhau. Câu đầu lưu muộn hơn: 133,647 → 219,888 s | .env local, README.md; comparison.json |
| Hồi quy không phá kiểm chứng/hủy | Không bỏ evidence, answer/Bloom/claim và duplicate gates | Có | 383 passed +24 subtests, 41,73 s; offline khóa giả | Đạt phạm vi chọn lọc; không tuyên bố toàn integration suite | Các test sửa bản nháp và offline-verification.json |
| Nguồn ít nội dung | Chỉ dùng phần giảng giải hợp lệ | Bộ lọc hiện có, audit lại | Chương 09+10 chỉ 7 anchor/104 entries/6 chunk; job người dùng4/5, QA3/5 | Chưa đạt đủ câu trên corpus này; không coi nhanh hơn nhưng ít câu hơn là thành công | sparse-corpus-audit.json |
| Tính đúng và dùng khi thi đóng | Câu hỏi tự chứa dữ kiện, đáp án được nguồn chứng minh, Bloom đúng | Gate tự động vẫn bật | Hai đề đủ5/5, mỗi đề9/9quote khớp/đúng owner; soát tay vẫn thấy kết luận vượt nguồn, dẫn nguồn mơ hồ và Evaluate đáng nghi | **Chưa đạt học thuật**; không tự duyệt/xuất. Cần khắc phục suy luận vượt nguồn và giảng viên chấm | Hai file -quality.json |
| 10/15/20 câu và nghiệm thu toàn hệ thống | Giữ mục tiêu đã chốt | Luồng dùng chung | Chưa benchmark lại các cỡ này trên bản cuối | **Chưa xác nhận**, không tuyên bố dự án hoàn thiện hoặc đạt p95 | BENCHMARK_REPORT.md |

BE đã nạp code mới, FE được giữ nguyên; `.env` local là concurrency 3, không đổi khóa/model/quota. Các đề QA giữ DRAFT. Xem [số liệu và giới hạn đầy đủ](BENCHMARK_SNAPSHOT_20261210.md#tối-ưu-apivn-ngày-10122026) và [bằng chứng](../../evidence/latency-20261210/comparison.json). Báo cáo phân biệt đủ số lượng tự động với đạt nội dung; các kết quả lịch sử ở phiên bản cũ không thay cho benchmark bản hiện tại.
<!-- /latency-20261210-status -->
