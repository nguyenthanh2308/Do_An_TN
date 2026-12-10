# Benchmark hiện tại

Cập nhật 10/12/2026. Trang này ghi kết quả mới và giới hạn của chúng. [Toàn bộ các lượt đo trước](history/BENCHMARK_SNAPSHOT_20261210.md) được giữ trong lịch sử.

## Kết quả mới nhất

Cùng Bài giảng Pháp Luật Đại Cương, 5 MCQ, THEORY, phân bố Trung bình/Khá/Giỏi 2/2/1:

| Cấu hình | Kết quả tự động | Thời gian | Lượt gọi APIVN | Timeout |
| --- | --- | ---: | ---: | ---: |
| Hai nhóm song song | 5/5 | 446,542 s | 19 | 2 |
| Ba nhóm song song | 5/5 | 272,849 s | 14 | 1 |

Lượt sau nhanh hơn 38,90%, ít hơn 26,32% lượt gọi. Hai lượt có cùng nguồn, kế hoạch nguồn ban đầu và code. Tuy nhiên mỗi cấu hình chỉ có một mẫu, số timeout khác nhau và cơ chế sửa bản nháp chỉ chạy ở lượt sau. Chưa thể quy toàn bộ chênh lệch cho concurrency hoặc kết luận tốc độ ổn định. Chưa có p50/p90/p95 đại diện.

Câu đầu được lưu sau 133,647 s với hai nhóm và 219,888 s với ba nhóm. Worker chờ cả wave trước khi lưu, nên tổng thời gian giảm ở mẫu này nhưng thời gian thấy câu đầu tăng.

## Môi trường và phạm vi

- Ngày đo: 10/12/2026, Asia/Saigon; API HTTP, worker, database và model thật. Không phải E2E giao diện trong phiên này.
- Máy: Windows 11 build 10.0.26300, Ryzen 5 5600H, 6 nhân/12 luồng, RAM 23,4 GiB; uvicorn một worker, frontend cùng máy.
- Python 3.13.15, REST qua httpx 0.28.1; APIVN `deepseek-v4.1-flash` sinh/soát xét, Gemini `gemini-embedding-001` cho embedding.
- Ngân sách ứng dụng giữ 4 RPM/30.000 TPM; không phải xác nhận quota tài khoản APIVN. Cấu hình local dùng concurrency 3, mặc định code/file mẫu vẫn 2, cho phép 1–3.
- Giữ cache embedding giữa hai lượt. Các sự kiện trên chỉ tính APIVN, không gồm Gemini embedding. Không tăng hạn mức hay đổi gói thanh toán.

Lượt hai nhóm có 17 HTTP 200 và hai timeout không có response: 2/19 sự kiện (10,53%). Lượt ba nhóm có 13 HTTP 200 và một timeout: 1/14 (7,14%). Không ghi nhận HTTP 429; usage/chi phí request timeout chưa biết. Thời gian request và chờ quota có thể chồng lấp, không cộng để suy ra wall time.

## Chất lượng và phần chưa đạt

Cả hai đề đủ ma trận, mỗi MCQ có bốn lựa chọn/một khóa. Mỗi đề có 9/9 trích dẫn khớp nguyên văn, đúng owner và học liệu đã chọn. Đây là kiểm tra cấu trúc và nguồn, không chứng minh đáp án đúng.

Soát tay vẫn thấy cách dẫn tới nguồn không in trên đề, câu kết luận hiệu lực hợp đồng vượt quá trích đoạn, và câu Evaluate lặp ví dụ/định nghĩa. Cùng model sinh và kiểm chứng còn để lọt lỗi. **Chưa đạt chất lượng học thuật; các đề QA giữ DRAFT.** Chưa có giảng viên chấm hoặc xác nhận tính cập nhật pháp luật.

Chưa benchmark lại 10/15/20 câu trên bản cuối, chưa đạt nghiệm thu hiệu năng/chất lượng toàn hệ thống. Không dùng kết quả đủ câu ở phiên bản cũ để khẳng định bản hiện tại đã đạt.

Hai chương Triết học 09+10 cũng chưa tạo đủ: job người dùng 4/5 sau 634,629 s; QA bản sửa đầu 3/5 sau 557,305 s, cùng 29 lượt gọi. Lượt nhanh hơn nhưng ít câu hơn này không được tính là cải thiện. Audit toàn bộ sáu chunk chỉ có bảy anchor hợp lệ trong 104 entries, phần lớn nói về lịch sử/ý nghĩa lý thuyết.

## Bằng chứng để kiểm tra

| Nội dung | File |
| --- | --- |
| So sánh hai cấu hình và ID job | [comparison.json](../evidence/latency-20261210/comparison.json) |
| Hồi quy chọn lọc: 383 test +24 subtest, 41,73 s; khóa giả | [offline-verification.json](../evidence/latency-20261210/offline-verification.json) |
| Soát tay đề hai nhóm | [quality.json](../evidence/latency-20261210/033f675c-216a-4111-ac13-0ad89baa55ae-quality.json) |
| Soát tay đề ba nhóm | [quality.json](../evidence/latency-20261210/a771c9a1-e327-47ab-927b-9d39eecfdd11-quality.json) |
| Corpus ít nội dung | [sparse-corpus-audit.json](../evidence/latency-20261210/sparse-corpus-audit.json) |
| Đủ cấu hình, từng job, telemetry và các phép đo lịch sử | [Bản đầy đủ đến 10/12](history/BENCHMARK_SNAPSHOT_20261210.md) |

Bộ hồi quy trên không bao gồm toàn bộ integration suite có fixture dọn database. Các bằng chứng thô được giữ theo ngày trong `Document/evidence`; không cần đọc chúng để chạy dự án.
