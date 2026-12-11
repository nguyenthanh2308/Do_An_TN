# Benchmark hiện tại

Cập nhật 11/12/2026. Đã triển khai chế độ FAST với **60% Trung bình, 40% Khá, 0% Giỏi** theo yêu cầu giảm Bloom vừa phải. STANDARD giữ ma trận tùy chọn. Các gate đáp án, nguồn, Bloom, claim và trùng lặp vẫn bật. Đủ câu theo kiểm tra tự động chưa chứng minh đề đúng học thuật.

## Bốn lượt model thật trên cấu hình cuối

| Số câu | Kết quả tự động | Trung bình/Khá/Giỏi | Tổng thời gian | Câu đầu được lưu | Lượt APIVN |
| --- | --- | --- | ---: | ---: | ---: |
| 5 | 5/5 | 3/2/0 | 80,431 s (1p20) | 79,310 s | 5 |
| 10 | 10/10 | 6/4/0 | 166,564 s (2p47) | 71,996 s | 12 |
| 15 | 15/15 | 9/6/0 | 448,368 s (7p28) | 87,907 s | 31 |
| 20 | 20/20 | 12/8/0 | 581,527 s (9p42) | 110,290 s | 38 |

Đo từ tạo job tới trạng thái kết thúc, bao gồm chờ và sửa/sinh lại. Chỉ **n=1 mỗi cỡ đề**, chưa đủ đánh giá ổn định hoặc p50/p90/p95; các percentile để null. Không gộp các cỡ đề để tính percentile. Bốn lượt chạy tuần tự, giữ cache và trạng thái pacing giữa lượt.

86/86 sự kiện APIVN HTTP 200; tỷ lệ lỗi HTTP/timeout quan sát 0/86, không có 429. Cả bốn job SUCCEEDED, tất cả đề DRAFT; 50/50 MCQ có bốn lựa chọn/một khóa, đúng owner và tài liệu đã chọn; 102/102 trích dẫn khớp nguyên văn. Các số này không phải tỷ lệ đúng kiến thức.

## Môi trường và phạm vi

- Ngày 11/12/2026, Asia/Saigon; API HTTP → worker → database → model thật. Chưa chạy lại toàn E2E giao diện trong lượt này.
- Windows 11 Home Single Language 10.0.26300; Ryzen 5 5600H, 6 nhân/12 luồng, RAM 23,4 GiB; uvicorn một worker.
- Python 3.13.15, httpx 0.28.1; APIVN `deepseek-v4.1-flash` sinh và kiểm chứng, Gemini `gemini-embedding-001` embedding; frontend Next.js 16.4.6.
- MCQ, THEORY, tiếng Việt, một nguồn: “Bài giảng Pháp Luật Đại Cương”, 230 chunk/625.646 ký tự trong DB. Mỗi yêu cầu dùng packet chọn lọc; không gửi toàn bộ 230 chunk mỗi câu. Chưa suy rộng cho mọi môn/dạng câu/nhà cung cấp.
- Ngân sách ứng dụng giữ 4 RPM/30.000 TPM, concurrency 3; không xác nhận đây là quota tài khoản APIVN, không tự tăng hạn mức hoặc đổi gói.

## Thay đổi và nút thắt còn lại

FAST gom kiểm chứng ứng viên của cùng wave thay vì lặp theo từng nhóm, vẫn kiểm chứng đáp án độc lập và claim. Sửa trường metadata TRUE/FALSE không liên quan trong review MCQ khi đã đủ bốn phán định phương án; không áp dụng với đúng/sai, dữ liệu thiếu, UNKNOWN hoặc đáp án sai. Chuẩn hóa lời dẫn nguồn thừa; chặn câu hỏi mục lục và trích đoạn phụ thuộc ngữ cảnh làm anchor duy nhất.

15/20 câu vẫn chậm vì ứng viên thiếu slot, sai schema/Bloom/claim phải sinh lại. Với pacing 4 RPM, 31 lượt cần ít nhất khoảng 420 s và 38 lượt khoảng 540 s mới dispatch lượt cuối, trước thời gian xử lý còn lại. Không thể coi tăng concurrency đơn thuần là giải pháp đủ. Chưa có so sánh nhân quả với STANDARD cùng ma trận, nhiều mẫu và cùng điều kiện.

## Đánh giá thủ công: chưa đạt nghiệm thu học thuật

Đã đọc đủ 50 câu của bốn đề cuối và đối chiếu đoạn nguồn. Vẫn gặp:

- Suy luận vượt nguồn: từ liên hệ thuận suy ra kết quả ngược tất yếu; tự thêm ngưỡng tuổi, hiệu lực quyết định hoặc điều kiện tư cách pháp nhân.
- Câu Apply/Analyze có thể chỉ là nhắc lại dữ kiện/định nghĩa; một số tình huống gần như lặp ví dụ trong nguồn.
- Phương án đúng dài/lộ hơn; câu hỏi phạm vi quá rộng so với đoạn chứng minh; từ “hiện hành/hiện nay” dựa trên nguồn không rõ niên đại.
- Lời giải gọi tên phương án B/C bị lệch sau đảo lựa chọn trong đề 10 và 15 câu. Đã thêm guard giữ thứ tự nếu lời giải chứa chữ phương án, kiểm thử offline sau benchmark. Chưa chạy model lại sau guard; các DRAFT cũ giữ nguyên để đối chiếu.

Không có chấm độc lập của giảng viên/gold labels, không báo tỷ lệ đúng học thuật. **Đạt số lượng trong bốn mẫu; chưa đạt chất lượng học thuật và chưa xác nhận tốc độ ổn định.** Không hạ gate để ép đủ câu.

## Bằng chứng

- [Tổng hợp bốn lượt, ID job, telemetry, cấu hình máy](../../evidence/fast-20261211/moderate-summary.json).
- [Hash code đúng thời điểm bốn lượt model thật](../../evidence/fast-20261211/moderate-benchmark-build.json).
- [Hồi quy offline và hash sau sửa guard](../../evidence/fast-20261211/offline-verification.json): dùng khóa giả, không chạy fixture dọn DB.
- [Soát tay 5 câu](../../evidence/fast-20261211/b639b45f-ecaf-466d-a5e6-819849a6722d-quality.json), [10 câu](../../evidence/fast-20261211/c042e974-673a-4416-a0cd-fd9e07a123d4-quality.json), [15 câu](../../evidence/fast-20261211/4cfd73c5-8529-4484-be12-9c40bab3906c-quality.json), [20 câu](../../evidence/fast-20261211/1d9f7872-a52b-4bf0-be2b-0c4a6b6d0cf2-quality.json).
- [Mốc benchmark trước FAST](BENCHMARK_SNAPSHOT_20261210_FAST_BASELINE.md) và [lịch sử đầy đủ](BENCHMARK_SNAPSHOT_20261210.md).

Các thử nghiệm FAST 100% Trung bình trước khi người dùng chốt giảm vừa phải được giữ trong evidence cùng ngày, gồm cả mẫu lỗi/hủy. Không dùng chúng làm kết quả cấu hình 60/40 cuối. Chi phí thực tế APIVN chưa đối soát hóa đơn; không suy ra từ số lượt gọi.
