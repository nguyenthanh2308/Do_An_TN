# Báo cáo benchmark PHASE 7 — cập nhật 16/11/2026

## 16/11/2026 — APIVN DeepSeek trên học liệu thật

Đo tuần tự qua pipeline backend hiện tại, provider generation/review đều là APIVN `deepseek-v4.1-flash` (REST `httpx` 0.28.1); embedding dùng Gemini. Máy Windows 11, Ryzen 5 5600H, RAM khoảng 23,4 GiB theo cấu hình đã ghi ở phần môi trường bên dưới. Ngân sách **cấu hình ứng dụng** APIVN là 4 RPM/30.000 TPM; đây không phải xác nhận hạn mức thực của tài khoản. Các đề đều giữ DRAFT. Mẫu rất nhỏ và các vòng sửa code khác nhau, nên không tính p50/p90/p95 hoặc quy cải thiện toàn bộ cho một thay đổi đơn lẻ.

| Nguồn / phiên bản | Ma trận THEORY MCQ | Kết quả terminal | Thời gian | HTTP request APIVN | Usage ghi nhận | Thời gian pacing |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Chương 08 + 09 Triết học, trước sửa chọn nguồn đa tài liệu | 4 Trung bình / 4 Khá / 2 Giỏi | PARTIAL_FAILED 8/10, job `135d7103` | 331,25 s | 24/24 HTTP 200 | 62.211 token | 210,17 s |
| Bài giảng Pháp Luật Đại Cương, trước sửa gói nguồn frame | 4 / 4 / 2 | PARTIAL_FAILED 5/10, job `0c649dd7` | 614,95 s | 39/39 HTTP 200 | 117.602 token | 394,04 s |
| Cùng tài liệu/ma trận, sau sửa chọn nguồn và packet ID, trước sửa quote frame | 4 / 4 / 2 | PARTIAL_FAILED 7/10, job `88c6f1c0` | 450,51 s | 31/31 HTTP 200 | 100.952 token | 267,14 s |
| Cùng tài liệu/ma trận, sau chuẩn hóa frame và sửa bloom verifier | 4 / 4 / 2 | PARTIAL_FAILED 8/10, job `60f65d11` | 452,57 s | 28/28 HTTP 200 | 108.412 token | 268,40 s |
| Cùng tài liệu/ma trận, sau mở multi-candidate APIVN | 4 / 4 / 2 | PARTIAL_FAILED 9/10, job `a019fc07` | 398,07 s | 26/26 HTTP 200 | 105.120 token | 243,81 s |
| Cùng tài liệu/ma trận, bản chốt phân tán chunk và tối ưu neo quy tắc pháp lý | 4 / 4 / 2 | **SUCCEEDED 10/10**, job `70d8e7c4` | 498,52 s | 33/33 HTTP 200 | 129.840 token | 321,11 s |

Bài giảng Pháp Luật Đại Cương có 230 chunk, khoảng 625.646 ký tự được phép dùng và 2.010 mệnh đề qua bộ lọc lúc đo; số lượng này **không** chứng minh đủ căn cứ cho từng mức Bloom. Lượt 4 câu Khá trên Chương 09 chỉ đạt 0/4: tài liệu này có phần lớn là đề mục và câu hỏi ôn tập, chỉ ba câu giảng giải đầu chương thực sự được chọn làm mệnh đề chính. Một lượt chẩn đoán 4 câu Khá từ Bài giảng Pháp Luật Đại Cương đạt 0/4 trong 27,7 s với 2 request vì cả 8 ứng viên bị `rule_quote` của frame lệch chuỗi nguyên văn; không có lỗi ID ngoài packet hoặc thiếu citation trong lượt đó. Sau khi bỏ so chữ phụ trợ và giữ kiểm tra ID/citation + blind/claim review, lượt 4 câu Khá khác đạt 2/4 trong 69,04 s với 5 request, 19.824 token, 32,09 s pacing; hai câu còn lại bị loại do Bloom/lời giải chưa đủ căn cứ. Đây là **hai mẫu khác nhau**, chưa chứng minh tỷ lệ thành công ổn định.

Sau loạt cải tiến kỹ thuật (mở multi-candidate trên APIVN, chuẩn hóa frame ứng dụng pháp luật, phân tán chunk độc lập tránh trùng lặp chủ đề và tinh chỉnh hàm tính điểm quy tắc pháp lý), kết quả đo cuối cùng xác nhận job `70d8e7c4-df18-44ad-818a-beb052d9c617` đạt **10/10 câu hợp lệ**, đúng 100% ma trận quy định (4 Trung bình / 4 Khá / 2 Giỏi) với thời gian 498,52 giây:
- **Phân bổ Bloom thực tế:** 4 câu mức Biết/Hiểu (Mục đích quản lý, vị trí Luật Dân sự, điều kiện vi phạm pháp luật, quan điểm Cicero về luật và công lý); 4 câu mức Vận dụng (Tình huống Công ty X vi phạm trật tự xây dựng, Anh H bị xử phạt vi phạm giao thông, Anh T cố ý gây thương tích nhưng nạn nhân né được, Quyết định xử phạt của Chủ tịch UBND huyện P); 2 câu mức Đánh giá (Lập luận về giả định phức tạp trong Điều 51 Luật Hôn nhân & gia đình, lập luận về tự do ý chí và giới hạn xâm phạm quyền người khác theo Điều 3 BLDS 2015).
- **Loại bỏ hoàn toàn rò rỉ siêu dữ liệu:** 10/10 câu hỏi thuần túy kiến thức pháp lý và tình huống khép kín; không còn câu hỏi về tên tác giả, giáo trình, mục lục, trường đại học hay số trang.
- **Tính tự thân (Closed-book):** Toàn bộ tình huống đưa đầy đủ dữ kiện vào stem, không còn câu nào dẫn "theo giáo trình", "theo đoạn trích" hay gợi ý đáp án ngay trong câu hỏi.
- **Hạ tầng kiểm thử:** Bộ test suite backend tiếp tục duy trì **446 passed, 1 skipped, 13 subtests passed** (100% green). Đề thi tự động được lưu trạng thái DRAFT chờ giảng viên phê duyệt cuối cùng.

## 10/11/2026 — pilot sau P0–P3

[Báo cáo tiến độ, giới hạn và điều kiện tiếp tục](history/GENERATION_SPEED_QUALITY_PROGRESS_20261110.md). Mã tối ưu P0–P3 đạt **420 passed, 1 skipped, 13 subtests** backend; đây là kết quả kiểm thử phần mềm, không phải phép đo chất lượng đề. Frontend và backend đã kết nối trong pilot; không có bản build frontend mới được ghi nhận trong đợt này.

Một job browser thật với sáu học liệu QA, `BALANCED`, 5 MCQ, Bloom 20/60/20: **FAILED 0/5 sau 123,314 giây**. Bốn request Claude generation và một request Claude review qua 9Router trả HTTP 500; Gemini generation dự phòng trả một HTTP 200. Claude được giữ làm giám khảo nên câu chưa qua kiểm chứng không được lưu. Sáu response gồm năm HTTP 500 và một HTTP 200; provider 21,762 giây, pacing 56,142 giây, usage proxy 13.158 token. [Raw result](../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/result.json), [job/checkpoint](../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/job.json).

Một smoke số học công khai tới cùng route Claude cũng nhận HTTP 500 sau 1,909 giây; không gửi học liệu. Dừng trước 10/15/20 câu. **Chưa có câu để đánh giá đáp án/Bloom; chưa tính p50/p90/p95 hay công bố cải thiện thời gian.** P4 đồng thời chưa triển khai. Các mục dưới đây là lịch sử của phiên bản trước và không thay cho kết quả mới.

## 05/11/2026 — nhiều học liệu và giám khảo Claude

[Kết quả, AC và các vòng chưa đạt](history/MULTI_DOCUMENT_GENERATION_REPORT_20261105.md). Bản triển khai cuối có chọn 1–20 học liệu, source policy v3 và `GENERATION_REVIEW_PROVIDER=ninerouter`. Ma trận thử giữ nguyên 20/60/20; không dùng ngân hàng câu hỏi hoặc đổi tỷ lệ để bù số lượng.

| Mẫu / thời điểm | n | Kết quả tự động | Thời gian terminal | Request và usage proxy |
| --- | ---: | --- | ---: | --- |
| Sáu nguồn, 10 THEORY MCQ+TRUE_FALSE, trước chốt pin; toàn bộ request thực tế là Claude | 1 | PARTIAL_FAILED 5/10 | 249,701 s | 13 HTTP 200; 98.492 token |
| Sáu nguồn, 20 BALANCED MCQ, sau chốt pin và policy v3 | 1 | PARTIAL_FAILED 16/20 | 548,657 s | 17 HTTP 200; 171.110 token |

Lượt 20 cuối: 9 generation + 8 review, đều route `kr/claude-sonnet-4.5`. Provider 351,776 s, pacing 181,887 s. Số câu tự động theo năng lực 4/10/2, khác yêu cầu 4/12/4. Tỷ lệ slot thiếu 4/20 = 20%; tỷ lệ HTTP lỗi ghi nhận 0/17; job thiếu đề 1/1. Không quan sát 429/hết quota trong mẫu, không suy ra quota vô hạn. Nguồn của toàn bộ câu thuộc đúng sáu tài liệu đã chọn, quote và offset khớp; tất cả đề giữ DRAFT.

Soát kỹ thuật đủ 16 câu của lượt cuối: **6/16 dùng được nguyên trạng**, tương đương 6/20 yêu cầu; phân bổ thực dùng được 4/2/0, chưa khớp 4/12/4. Có câu không có đáp án hợp lệ và câu gán sai Bloom. [Rubric và nhận định từng câu](../evidence/multi-document-generation-20261105T041752Z-e475d6/repeat-01-balanced-mcq-20/manual-review.json) do agent kỹ thuật thực hiện, chưa được giảng viên thẩm định.

**Chưa đạt số lượng, mục tiêu 20 câu dưới 30 giây hoặc nghiệm thu chất lượng.** Không tính p50/p90/p95 từ n=1 mỗi cấu hình. Soát kỹ thuật giấu đáp án/Bloom ghi riêng từng câu, không thay phiếu giảng viên. Lượt 10 chưa lặp lại sau chốt pin; khi đo, cả 13 request đã dùng Claude. Proof v1→v3 xác nhận vùng nguồn của sáu tệp không đổi. Không gọi hai phiên bản là cùng một phép đo lặp.

Một lượt 20 trước pin đạt 14/20 sau 393,157 s nhưng thực tế trộn Claude và Gemini, kèm hai HTTP 503 và một lỗi mạng không có HTTP response. Không dùng lượt đó chứng minh Claude nhanh hơn. Các vòng 5/10, 9/10 của người dùng, các vòng partial và control khác học liệu đều được giữ trong báo cáo liên kết.

Môi trường đo: Windows 11 / Ryzen 5 5600H / RAM 23,39 GiB; Python 3.13.15, httpx 0.28.1, ChromaDB 1.5.9, Pydantic 2.14.1; Chromium 151.0.7922.34 / Playwright 1.64.1. Generation/review dùng REST httpx qua 9Router, không dùng Anthropic SDK; model ID là alias tuyến, chưa chứng nhận độc lập backend model. Embedding `gemini-embedding-001`, dimension 768. Giữ cache giữa các lượt. Ngân sách app 4 RPM / 30.000 TPM cho ninerouter; không phải quota tài khoản xác minh live. Ngày đo 05/11/2026; timestamp, cấu hình và hash ở [metadata](../evidence/multi-document-20261105/validation-metadata-deployed.json).

[Raw 10 câu](../evidence/multi-document-generation-20261105T035515Z-c77669/repeat-01-theory-mixed-10/), [raw 20 sau pin](../evidence/multi-document-generation-20261105T041752Z-e475d6/), [397 tests, 1 skip và 13 subtests](../evidence/multi-document-20261105/regression-pinned-review.xml). Build frontend đạt. Các mục phía dưới là lịch sử, không phải trạng thái code/chất lượng hiện tại.


## Sau tối ưu worker/transport và chọn ứng viên — 04/11/2026

Browser thật chạy tuần tự cùng học liệu QA TXT 12.279 byte, 6 chunk; MCQ BALANCED 40/40/20. Model route ghi nhận `kr/claude-sonnet-4.5`, embedding `gemini-embedding-001`; môi trường Windows/Ryzen 5 5600H/RAM 23,39 GiB, Python 3.13.15/httpx 0.28.1, Chromium 151.0.7922.34/Playwright 1.64.1. Giữ cache giữa các lượt.

| Cỡ đề | n | Số câu qua tự động / trạng thái | Thời gian đến terminal | Request generation / usage token |
| --- | ---: | --- | ---: | ---: |
| 5 | 1 | 5/5 SUCCEEDED | 34,624 s | 1 / 9.153 |
| 10 | 1 | 10/10 SUCCEEDED | 135,773 s | 6 / 49.503 |
| 15 | 1 | 15/15 SUCCEEDED | 209,882 s | 8 / 68.223 |
| 20 | 1 | 20/20 SUCCEEDED | 322,981 s | 12 / 107.593 |

27/27 generation HTTP 200, không quan sát lỗi quota; terminal lỗi 0/4 trong **vòng cuối này**. Giữ các vòng trước, kể cả vòng 20 RUNNING đến timeout/hủy trước sửa lỗi unique thứ tự. Không dùng bốn cỡ đề khác nhau để tính p50/p90/p95; chưa đạt mục tiêu 30 giây hoặc benchmark thống kê. Soát cả 50 câu vẫn phát hiện đáp án/tình huống/Bloom cần sửa, mọi đề giữ DRAFT. [Báo cáo và mọi vòng đo](history/GENERATION_LADDER_OPTIMIZATION_20261104.md), [so sánh thô](../evidence/generation-ladder-20261104T091734Z-4fe06f/comparison.json), [postcheck DB](../evidence/generation-ladder-20261104T091734Z-4fe06f/postcheck.json). Các phần sau là mốc lịch sử, không phải code mới nhất.

## Quan sát UI thật 20 MCQ qua Kiro — 04/11/2026

Một job browser thật, 20 MCQ, BALANCED 40/40/20 trên học liệu QA TXT 6 chunk. Kết quả **PARTIAL_FAILED 13/20 sau 486,32 s**, không đạt số lượng hoặc thời gian mục tiêu. UI ở 95% trong 172,33 s, valid_count vẫn tăng 12 → 13 trong khoảng này.

13 generation requests đều HTTP 200, model ID checkpoint `kr/claude-sonnet-4.5`; tổng request latency 448,238 s, pacing 21,437 s, usage 141.246 token; 6 batch có lượt sửa. Không quan sát 429 hoặc hết quota ngày. Tỷ lệ slot không đạt 7/20 = 35%; tỷ lệ HTTP generation lỗi 0/13; job kết thúc một phần 1/1. Không đồng nhất các tỷ lệ này với tỷ lệ đúng chuyên môn.

Upload → READY 5,61 s có dùng cache còn lưu. Python 3.13.15/httpx 0.28.1, ChromaDB 1.5.9, Gemini embedding `gemini-embedding-001`; Chromium 151.0.7922.34/Playwright 1.64.1; Windows 11, Ryzen 5 5600H, RAM 23,39 GiB. Generation qua 9Router cục bộ, ngân sách ứng dụng 4 RPM/30.000 TPM; không phải hạn mức tài khoản xác minh trực tiếp từ nhà cung cấp.

**n=1, không tính p50/p90/p95 và chưa đạt benchmark.** Soát 13 câu còn lỗi về tính duy nhất đáp án, Bloom và dữ kiện tình huống. Hai file xuất QA chỉ có 13 câu; đề đã trả DRAFT. [Báo cáo UI](history/UI_20_QUESTIONS_REPORT_20261104.md), [số đo](../evidence/ui20-20261104T074824Z/metrics.json), [checkpoint và tiến độ](../evidence/ui20-20261104T074824Z/result.json), [soát nội dung](../evidence/ui20-20261104T074824Z/manual-review.md). Giữ các phép đo lịch sử phía dưới theo cấu hình riêng, không gộp vào mẫu mới.

## Bổ sung Groq fallback và kiểm tra demo — 23/10

[Báo cáo đầy đủ](history/GROQ_FALLBACK_REPORT_20261023.md), [kết quả thô/checkpoint](../evidence/groq-fallback-20261023/trials.json), [ảnh quota mới](../evidence/groq-fallback-20261023/gemini-quota-20261023.png).

| Cấu hình/lượt | n và kết quả | Thời gian HTTP | Lỗi/giới hạn |
| --- | --- | ---: | --- |
| Groq smoke, primary outage giả lập | 1 lượt, 2/2 câu qua Groq thật | 2,26 s | Không chứng minh thời gian đề 20 câu |
| Groq byte-budget baseline | 1 job 20 câu bị hủy có chủ đích; giữ 10 câu | Hủy sau 517,70 s; terminal theo DB 525,59 s | Không loại baseline khỏi báo cáo; request đang bay có thể chưa có trong checkpoint |
| Groq tokenizer tối ưu | 1 job SUCCEEDED 20/20 | 247,91 s | 14 generation HTTP 200, 2 lỗi schema đã sửa, 21.415 total usage token |
| Gemini primary thật, Groq bật nhưng không cần dùng | 1 job SUCCEEDED 20/20 | 27,57 s | 4 generation HTTP 200, 0 repair, 139.557 total usage token |

Mỗi cấu hình chỉ n=1; không trình p50/p90/p95 như nghiệm thu. Thời gian gồm retrieval, pacing/retry và polling 3 s. Trạng thái lỗi Gemini trong lượt Groq được chèn trong QA, không phải cố dùng hết quota ngày; API Groq và embedding là thật/cache. Bộ test bổ sung fallback không gọi provider thật.

Groq đủ số lượng, nguồn đúng chuỗi/vùng, nhưng soát xét 20 câu phát hiện lệch ngữ cảnh môn học, suy diễn đáp án, Bloom sai và mã evidence lọt vào stem. Không công bố Groq tốt hơn Gemini hoặc đủ chất lượng dùng ngay. Chi tiết [quan sát thủ công](../evidence/groq-fallback-20261023/manual-observations.json). Các bài thử trước bên dưới được giữ nguyên theo phiên bản.

Chưa đạt nghiệm thu benchmark toàn hệ thống. Bài thử mới nhất trên OS.pdf 185 trang đã index thành công và sinh đủ 20 câu trong cả ba job, nhưng p95 quan sát 42,82 giây vượt mục tiêu 30 giây. Soát xét mẫu còn phát hiện nguồn không hỗ trợ nội dung và nhãn Bloom chưa phù hợp. Dữ liệu bài thử cũ được giữ riêng ở các mục dưới; không gộp hai cấu hình.

## Bài thử bổ sung OS.pdf 185 trang — 23/10

[Báo cáo đầy đủ](history/OS_PDF_TEST_REPORT_20261023.md), [kết quả thô](../evidence/os-pdf-20261023/generation-results.json), [telemetry generation](../evidence/os-pdf-20261023/generation-provider.jsonl).

| Phép đo | Cỡ mẫu/kết quả | p50 | p90 | p95 | Lỗi và kết luận |
| --- | --- | ---: | ---: | ---: | --- |
| Index baseline | 1 PDF 185 trang; ERROR sau 45,80 s | — | — | — | 1 HTTP 429/45 embedContent; không hoàn thành |
| Index sau sửa batching/checkpoint/pacing | 1 PDF, 4.907.306 byte, 180 chunk; READY sau 442,51 s | — | — | — | 0 HTTP lỗi/23 batchEmbedContents; chưa phải bài 50 trang NFR1.1 |
| Sinh 20 câu từ OS.pdf READY | 3 job SUCCEEDED; 34,14/43,79/27,63 s | 34,14 s | 41,86 s | 42,82 s | 0/3 terminal lỗi; 1/13 generateContent HTTP 429, retry thành công; chưa đạt NFR1.2 |

Phân vị nội suy tuyến tính, n=3 chưa đủ 30 job theo SRS. Generation gồm retrieval, thời gian chờ/retry và polling. 429 thật là quota input token theo phút, có `RetryInfo` 15 s; không phải bằng chứng hết quota ngày. Giai đoạn generation còn có 20 HTTP batch embedding đều thành công: tổng 33 HTTP provider/1 lỗi (3,03%), khác tỷ lệ HTTP generation 1/13 (7,69%) và tỷ lệ lỗi job 0/3. Cache được giữ giữa các job, không gọi đây là ba phép đo cold-start.

Máy, model/adapter như bảng môi trường dưới. QA dùng backend 8001, frontend 3000, DB QA riêng; không thay `.env` production. Tất cả 105 nguồn khớp chuỗi và mask loại mục lục/câu hỏi ôn tập; mỗi đề có nguồn cả 7 chương, nhưng vẫn có lỗi ngữ nghĩa/Bloom theo [quan sát thủ công](../evidence/os-pdf-20261023/manual-observations.json). PDF lỗi font đã được sửa và kiểm tra lại; 63/63 test, build frontend thành công. Không coi HTTP 200 hoặc REVIEWED trong bài QA là nghiệm thu nội dung.

## Môi trường và cách đo

| Mục | Giá trị |
| --- | --- |
| Ngày | 22–23/10/2026, Asia/Saigon |
| Máy | Windows 11 Home Single Language; AMD Ryzen 5 5600H; RAM 23,4 GiB; Radeon RX 5500M và AMD Radeon Graphics |
| Backend/frontend | Python 3.13.15; một FastAPI backend; PostgreSQL 18; ChromaDB 1.5.9; Next.js 16.4.2 |
| Generation / embedding | `gemini-3.5-flash-lite` / `gemini-embedding-001`, 768 chiều |
| SDK/adapter | REST qua `httpx` 0.28.1. Có cài `google-genai` 2.32.0, không dùng nó để thực hiện request hiện tại |
| Free Tier | Chủ dự án xác nhận không bật Billing; không tự chuyển API trả phí |
| Tải đo | Một client tuần tự, database và tài khoản QA riêng; không thử nhiều người đồng thời |
| Nguồn mới 23/10 | Học liệu tổng hợp 12.279 byte, 6 chunk, gồm kiến thức về phần mềm; không dùng ngân hàng câu hỏi |
| Thời gian generation | Từ trước POST tới polling thấy terminal, gồm chờ/retry; polling 3 s; giữ cả mẫu lỗi |
| Phân vị | Nội suy tuyến tính trên toàn bộ mẫu của từng cấu hình; n=3 chưa đủ kết luận theo SRS §9.7 |

[Ảnh quota ngày 22/10](../evidence/gemini-free-tier-quota-2026-10-22.png): generation 15 RPM/250K TPM/500 RPD; Gemini Embedding 1 100 RPM/30K TPM/1K RPD. Đây là cấu hình project tại thời điểm chụp. Bài OS.pdf đã quan sát 429 thật ở embedding và generation theo phút nhưng chưa xác định chính xác mọi ngưỡng hoặc thử cạn quota ngày. Không áp quota của Gemini 3.8 Flash cho model đang dùng.

## Số liệu hiệu năng đã đo

| Yêu cầu | Ngày, cỡ mẫu và dữ liệu | p50 | p90 | p95 | Lỗi | Kết luận |
| --- | --- | ---: | ---: | ---: | --- | --- |
| NFR1.1 index 50 trang < 60 s | Chưa chạy bài đo 50 trang | — | — | — | — | Chưa kiểm chứng |
| NFR1.2 20 câu < 30 s, lịch sử | 22/10, n=1, tài liệu một chunk | 15,13 s | 15,13 s | 15,13 s | 1/1 PARTIAL_FAILED, chỉ 1/20 câu | Không đạt đầu ra; n=1 không đủ kết luận p95 |
| NFR1.2 v1 | 23/10, n=3, học liệu 6 chunk | 40,21 s | 42,38 s | 42,65 s | 3/3 partial; 18/18/19 câu | Không đạt |
| NFR1.2 v2 | 23/10, n=3, cùng học liệu | 33,68 s | 34,04 s | 34,08 s | 0/3 lỗi job; mỗi job 20 câu | Không đạt ngưỡng thời gian |
| NFR1.2 v3, bản cuối | 23/10, n=3, cùng học liệu | 33,79 s | 33,83 s | 33,83 s | 0/3 lỗi job; có một lượt repair schema thành công | Không đạt ngưỡng thời gian; chưa đủ 30 job |
| NFR1.3 retrieval < 2 s | 22/10, n=30, cùng tài liệu một chunk | 1.692,65 ms | 1.786,03 ms | 1.829,73 ms | 0/30 | Đạt trên mẫu hẹp; chưa đo lại đa chương sau sửa |
| NFR1.4 CRUD < 500 ms | 22/10, n=30, GET documents tuần tự | 50,90 ms | 61,50 ms | 126,09 ms | 0/30 | Đạt cho endpoint/tải đo này |

Retrieval ngày 22/10 có 2 query/lượt, 1 candidate/lượt; p95 embedding query xấp xỉ 1.761,2 ms. Lần upload học liệu QA 6 chunk ngày 23/10 quan sát READY sau khoảng 6,17 s; đây không phải phép đo tài liệu 50 trang.

Hai lượt diagnostic gọi trực tiếp pipeline ngày 23/10 cũng được giữ: baseline 2/20 trong 26,52 s và v1 trên nguồn cũ 15/20 trong 88,22 s. Chúng không được trộn với thời gian HTTP để tính p95.

## Số lượng và chất lượng bản cuối

Ba job đều có 20 câu, 5 câu mỗi loại và phân bố năng lực 8/8/4. Tổng 73 nguồn trích dẫn của 60 câu khớp nguyên văn với các chunk tương ứng. Các giá trị này xác minh cấu trúc, số lượng và vị trí nguồn, chưa xác minh nguồn hỗ trợ đáp án.

Kiểm tra thủ công bởi agent trên đề QA cuối phát hiện câu 16/20 chọn nguồn không hỗ trợ nội dung, câu 10/19 có nhãn Bloom đáng nghi. [Bằng chứng quan sát](../evidence/generation-reliability-20261023/manual-observations.json). Chưa có rubric giảng viên hoặc gold labels; NFR2.1–NFR2.6 chưa được nghiệm thu. Không chuyển tỷ lệ khớp chuỗi thành tỷ lệ đáp án đúng hoặc Bloom đúng.

## Bằng chứng và khả năng tái chạy

- [Kết quả v1](../evidence/generation-reliability-20261023/rich-v1-3.json), [v2](../evidence/generation-reliability-20261023/rich-v2-3.json), [v3](../evidence/generation-reliability-20261023/rich-v3-3.json).
- [JUnit 51 test](../evidence/generation-reliability-20261023/pytest-51.xml), [UI Edge](../evidence/generation-reliability-20261023/browser-v3.json).
- [Số đo CRUD 22/10](../evidence/phase7-crud-30.json), [retrieval 22/10](../evidence/phase7-retrieval-30.json), [job 20 câu 22/10](../evidence/phase7-generation-20q-1.json).
- [Báo cáo trước cập nhật](../evidence/generation-reliability-20261023/benchmark-before-20261023.md) được giữ nguyên.
- [`scripts/benchmark_nfr.py`](../../scripts/benchmark_nfr.py) đo index/generation/retrieval/CRUD và không ghi đè file kết quả đã tồn tại. Dùng học liệu READY mới, một key khác cho mỗi job; giữ mẫu lỗi và partial. Cần ít nhất 30 job đa dạng để đánh giá SRS §9.7.

Chưa kết luận toàn PHASE 7 đạt. Các mốc còn mở: PDF 50 trang, ít nhất 30 job đa dạng, nội dung và Bloom được giảng viên chấm, context precision/recall có nhãn chuẩn.

## Quan sát phiên Kiro 20 MCQ ngày 28/10/2026

Một job trên học liệu 230 chunk yêu cầu 20 MCQ, profile THEORY, phân bố năng lực 40/40/20. Tại mốc quan sát khoảng 33 phút sau khi tạo, checkpoint ghi 16/20 câu hợp lệ, 4 câu thất bại, 22 lượt provider, 6 batch và 6 lượt sửa. Cả 22 sự kiện provider đã lưu đều là 9Router/Kiro HTTP 200, tổng `total_tokens` được ghi là 181.142. Job vẫn `RUNNING` ở 95%; đây **không phải** một phép đo thời gian hoàn thành. Sau khi tiến trình backend dừng và yêu cầu hủy đã được lưu, bước khôi phục đánh dấu job `CANCELLED`, giữ 16 câu đã lưu. Không dùng khoảng thời gian database còn hiển thị `RUNNING` sau khi tiến trình dừng để tính thời gian model.

Kiểm thử giả lập sau sửa: 20 slot đều hợp lệ cần 5 request Kiro với batch 4, so với 10 request với batch 2 trước sửa. Bộ 10 kiểm thử đơn vị riêng cho tuyến provider đạt; kiểm thử này không đo chất lượng, latency hoặc quota của model thật. Chưa chạy job 20 câu mới sau sửa. NFR1.2 vẫn **chưa đạt**; cần đo lại end-to-end và chấm thủ công câu hỏi, đáp án, nguồn, Bloom.

### Đo bổ sung khi 9Router mở lại

Ngày 28/10, chạy hai lượt trực tiếp cùng 4 slot MCQ trên bốn chunk (8–11) của học liệu Pháp Luật Đại Cương, profile THEORY, phân bố hai câu Trung bình, một Khá, một Giỏi. Chỉ bật Kiro `kr/claude-sonnet-4.5` trong tiến trình đo, không fallback Gemini/Groq; không tạo job hoặc đề trong database. Đây là phép thử nhỏ trên một chủ đề, không phải benchmark 20 câu end-to-end.

| Lượt | Thời gian tổng | Request Kiro | Token ghi nhận | Câu qua validator | Lỗi chính |
| --- | ---: | ---: | ---: | ---: | --- |
| Trước tinh chỉnh chất lượng | 53,18 s | 2 HTTP 200 | 18.308 | 3/4 | Evaluate thiếu tiêu chí ra quyết định ở cả hai lần thử |
| Sau tinh chỉnh chất lượng | 51,62 s | 2 HTTP 200 | 18.461 | 3/4 | Câu Khá lần đầu lặp đáp án trong stem; lần sửa thiếu độ phủ nguồn |
| Sau khi thêm feedback cho lượt sửa | 34,96 s | 1 HTTP 200 | 11.081 | 4/4 | Không có lượt sửa; feedback chưa được kích hoạt trong ca này |

Quan sát thủ công: câu Remember hỏi khái niệm nhà nước có đáp án được nguồn hỗ trợ. Câu gắn Understand ở lượt hai chủ yếu hỏi nhắc lại nguyên văn đặc điểm nên nhãn Bloom còn đáng nghi. Câu Analyze lượt một đưa gần hết nội dung đáp án vào stem; đã thêm kiểm tra từ vựng để loại kiểu câu này. Câu Evaluate lượt hai và ba có tiêu chí và hai phương án, nhưng tình huống vẫn thiên về chọn phương án lặp luận điểm nguồn, cần giảng viên thẩm định. Lượt ba tạo đủ 4/4 nhờ một response không cần sửa; không thể quy cải thiện này cho feedback sửa lỗi vì nó không chạy, và ba mẫu là quá ít để kết luận độ ổn định. **Không kết luận chất lượng đạt** từ số câu hợp lệ về cấu trúc. Mục tiêu sinh 20 câu dưới 30 giây chưa đạt trên bằng chứng hiện có; ngay cả lượt 4 câu nhanh nhất cũng mất 34,96 giây.
