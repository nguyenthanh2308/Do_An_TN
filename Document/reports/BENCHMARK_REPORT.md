# Benchmark hiện tại

Cập nhật 11/12/2026, Asia/Saigon. FAST hiện dùng **50% Trung bình / 30% Khá / 20% Giỏi**; STANDARD giữ ma trận tùy chọn. Bản cuối tạo được 15/15 câu nhưng đề 20 chỉ được **19/20 (PARTIAL_FAILED)**. Cả hai có câu Giỏi, nhưng **chưa đạt đủ 20 câu, chưa cải thiện tốc độ và chưa đạt nghiệm thu chất lượng học thuật**. Tất cả đề thử giữ DRAFT.

## Model thật trên bản cuối v6

| Số câu | Kết quả tự động | TB/Khá/Giỏi | Từ tạo job đến kết thúc | Lượt APIVN | Câu đầu lưu |
| --- | --- | --- | ---: | ---: | ---: |
| 15 | 15/15 | 8/4/3 | 590.210 s (9p50) | 31 (17 sinh/14 chấm) | 97.344 s |
| 20 | 19/20 | 10/5/4 | 838.374 s (13p58) | 44 (27 sinh/17 chấm) | 54.920 s |

Job 15: `f607ddc0-4650-4454-b9be-2709f0bcac86`. Job 20: `d42c2285-33b9-4801-9cc2-5aef92f1b11d`. Cùng hash backend trong hai lượt, đo tuần tự, giữ cache/pacing giữa lượt. Mỗi cỡ **n=1**, không tính p50/p90/p95 cho thời gian job và không gọi đây là bằng chứng ổn định. Tổng thời gian gồm queue, chờ quota, retry và sinh bù.

Lưu được34/35 câu yêu cầu; 34/34 MCQ đã lưu có bốn phương án phân biệt và một khóa; 49/49 trích dẫn khớp nguyên văn, đúng owner và nguồn đã chọn. Đã đọc thủ công đủ 34 câu được lưu của hai đề. Đây là kiểm tra kỹ thuật, không phải tỷ lệ đúng học thuật.

Có 2 sự kiện không có HTTP 200, gồm 2 timeout/lỗi mạng; HTTP 429: 0. Số đếm bao gồm các lần thử lại trong telemetry. Không có dữ liệu hóa đơn để kết luận chi phí thực tế.

## So sánh các mốc, không suy ra nhân quả

| Mốc | 15 câu | 20 câu | Điều kiện khác |
| --- | ---: | ---: | --- |
| FAST cũ 60/40/0 | 448,368 s / 31 lượt | 581,527 s / 38 lượt | Không có Giỏi; ngân sách 4 RPM/30k TPM |
| v5 50/30/20 | 459,596 s / 25 lượt | 620,667 s / 35 lượt | 6 RPM/45k TPM, claim chia 5 câu nhưng tuần tự |
| v6 50/30/20 | 590.210 s / 31 lượt | 838.374 s / 44 lượt | Claim tối đa hai nhóm đồng thời; thêm guard nhãn trách nhiệm |

Cả ba mốc cùng học liệu nhưng khác độ khó/code/ngân sách/thời điểm. Không so sánh mốc không Giỏi như một đối chứng cùng điều kiện. Hai mẫu v6 đều chậm hơn v5: 15 câu tăng khoảng 28,4%, 20 câu tăng khoảng 35,1% và còn partial. Chưa có A/B lặp để quy nguyên nhân riêng cho chạy song song; thời gian còn phụ thuộc ứng viên bị loại và độ trễ provider. Đề 15 v6 mất 590,210 s, có một lượt sinh chạm timeout khoảng 90 s, nhiều lần loại do Bloom/đáp án nhắc lại đề/thiếu tiêu chí đánh giá. Tổng thời gian stage có thể chồng lấn khi chạy song song, không cộng chúng thành wall time.

v3 cùng ma trận 50/30/20 đã đo 5/5 trong 161,104 s/12 lượt và 10/10 trong 423,550 s/18 lượt (ngân sách 4 RPM/30k TPM, hash cũ). Chưa chạy lại 5/10 trên v6; không gắn số đo v3 cho bản cuối. Các lượt chẩn đoán hủy 6/10, v4 chậm 809,980 s/15 câu và toàn bộ phép thử trung gian được giữ trong evidence, không tính là benchmark thành công v6.

## Những thay đổi đã code và kiểm thử

- Gom sinh FAST tối đa 4 câu cơ bản / 3 Khá / 2 Giỏi, còn chịu `APIVN_BATCH_SIZE`; kiểm chứng đáp án/Bloom theo wave.
- Claim chia tối đa 5 câu; tối đa hai nhóm đồng thời, cùng semaphore provider. Gặp lỗi dừng thì không dispatch nhóm sau; giữ phần đã kiểm chứng đầy đủ, thu hồi task con khi hủy. Không bỏ gate để đủ câu.
- Tính packet review bằng ước lượng token có dự phòng thay vì tách dư vì byte tiếng Việt; khi usage thật giải phóng phần token đặt dư, đánh thức tác vụ chờ để xét lại quota, không bỏ giới hạn RPM.
- Chỉ cứu các đối tượng JSON đã đóng hoàn chỉnh khi output bị cắt; vẫn chạy schema, nguồn, đáp án, Bloom và claim. Không nhận đối tượng dang dở.
- Ràng buộc suy luận dùng chung các môn: không đảo nhân quả, không biến thuận lợi thành điều kiện đủ, không tự thêm ngưỡng/hiệu lực/hậu quả; câu Giỏi yêu cầu đánh giá lập luận theo tiêu chí. Giữ thứ tự phương án khi lời giải gọi chữ hoặc số thứ tự và kiểm tra khóa mâu thuẫn.
- Tách tiền đề năng lực trách nhiệm hợp lệ khỏi nhãn đáp án lộ trong bài phân loại. Guard đã cải thiện một số biến thể nhưng chưa bao hết cách diễn đạt; xem lỗi còn lọt bên dưới.

Yêu cầu `thinking=disabled`, `reasoning_effort=low` đã gửi tới APIVN; response vẫn có `reasoning_content`. Chỉ lưu số ký tự để chẩn đoán, không lưu/in nội dung suy nghĩ. **Không xác nhận gateway đã tắt reasoning và không chứng minh tham số này tăng tốc.** Phép replay thêm prompt phản ví dụ không chặn thêm lỗi trong mẫu thử nên không đưa vào production.

## Đánh giá học thuật còn mở

Đã đối chiếu đủ 34 câu được lưu với trích đoạn, chưa có giảng viên/gold labels chấm độc lập. Trong đề 15 v6:

- Câu 9: nhãn xử phạt hành chính nằm ngay trong tình huống, làm lộ loại đáp án dù lưu Apply; guard còn bỏ sót cách viết này.
- Câu 10: lời giải biến các bước được nguồn mô tả đồng thời thành thứ tự bắt buộc trước/sau.
- Câu 13: từ việc có nhiều tiêu chí phân loại suy ra không thể phân loại bằng một tiêu chí duy nhất, kết luận mạnh hơn bằng chứng.
- Một số định nghĩa mới chỉ là mô tả nhập môn; câu Giỏi có tiêu chí nhưng thực chất có thể chỉ áp dụng/hiểu một quy tắc; phương án nhiễu còn dễ loại.

Đề yêu cầu 20 câu thiếu target slot Khá 16: ứng viên nhận phán định Understand thay vì Apply/Analyze; hệ thống không đổi nhãn để ép đủ. Sau khi chốt partial, 19 câu được đánh số liên tục, nên câu số 16 trên đề là Giỏi, không phải target slot còn thiếu. Câu 14 của đề partial vẫn nhắc lại nghĩa vụ thanh toán đã cho; câu 17 dùng “ảnh hưởng” trong tình huống nhưng kết luận theo “xâm phạm”, cần làm rõ. Nhận xét từng câu nằm trong hai tệp quality bên dưới. Nhãn Giỏi/Evaluate do hệ thống lưu **không đồng nghĩa** đã đạt Bloom theo đánh giá độc lập. Không sửa các DRAFT cũ để che lỗi.

## Đối chiếu yêu cầu và giới hạn phép đo

- SRS NFR1.2: 20 câu **p95 < 30 giây**, từ POST tới terminal. Các mẫu quan sát đều lâu hơn 30 giây; **chưa đạt mục tiêu**, n=1 không ước lượng được p95 đại diện. Đây là mục tiêu thực nghiệm còn chờ GVHD chốt ngưỡng nghiệm thu, không phải SLA; không sửa ngưỡng để khớp kết quả.
- NFR2.1/2.4/2.6: nguồn hỗ trợ ≥95%, Bloom ≥85%, đáp án ≥95% cần rubric/gold labels và giảng viên. Quote khớp không chứng minh các chỉ tiêu này; **chưa xác nhận đạt**.
- Chưa đo lại toàn bộ CRUD/index/retrieval, precision/recall và AC của hệ thống; phiên này là HTTP API → worker → PostgreSQL → provider, **không phải UI E2E**.
- Một corpus “Bài giảng Pháp Luật Đại Cương”, 230 chunk / 625.646 ký tự; MCQ/THEORY/tiếng Việt. Prompt dùng chung nhưng chưa benchmark đại diện mọi môn, TF, essay hoặc nhiều nguồn trên bản cuối.
- Windows 11 10.0.26300; Ryzen 5 5600H, 6 nhân/12 luồng; RAM 23,4 GiB. Python 3.13.15, httpx 0.28.1; Next 16.4.6; một worker backend. Frontend tắt trong lượt v6.
- APIVN `deepseek-v4.1-flash` sinh/kiểm chứng, Gemini `gemini-embedding-001` embedding. Ngân sách **ứng dụng** 6 RPM/45.000 TPM, concurrency 3, không phải quota tài khoản xác nhận. Mặc định code/mẫu giữ 4/30k và concurrency 2.

## Bằng chứng

- [Tổng hợp, percentile request, môi trường và hash từng mốc](../evidence/reasoning-20261211/summary.json). Percentile request không phải percentile job.
- [15 câu: telemetry](../evidence/reasoning-20261211/f607ddc0-4650-4454-b9be-2709f0bcac86.json) · [soát đủ 15 câu](../evidence/reasoning-20261211/f607ddc0-4650-4454-b9be-2709f0bcac86-quality.json).
- [20 câu: telemetry](../evidence/reasoning-20261211/d42c2285-33b9-4801-9cc2-5aef92f1b11d.json) · [soát đủ19 câu đã lưu](../evidence/reasoning-20261211/d42c2285-33b9-4801-9cc2-5aef92f1b11d-quality.json).
- [Hồi quy offline](../evidence/reasoning-20261211/offline-verification-final.json): **441 passed, 24 subtests passed**, khóa giả, không fixture dọn DB; TypeScript `tsc --noEmit --incremental false` đạt với UI 50/30/20. Không chạy lại production build trên bản cuối.
- [Replay phản ví dụ không được áp dụng](../evidence/reasoning-20261211/adversarial-comparison.json) · [nhật ký các phép thử](../evidence/reasoning-20261211/experiment-log.json).
- [Mốc FAST 60/40 không có Giỏi](history/BENCHMARK_SNAPSHOT_20261211_FAST60_40.md) · [mốc trước FAST](history/BENCHMARK_SNAPSHOT_20261210_FAST_BASELINE.md).
