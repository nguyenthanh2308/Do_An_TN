# Thử nghiệm giáo trình OS.pdf 185 trang — 23/10/2026

Dành cho người triển khai và giảng viên đối chiếu khả năng xử lý học liệu dài. Kết quả: tài liệu đã lập chỉ mục thành công sau sửa; ba job thật đều lưu đủ 20 câu và xuất được bản đề. Chưa đạt nghiệm thu chất lượng nguồn/Bloom hoặc benchmark toàn hệ thống.

## Dữ liệu và điều kiện đo

- Nguồn: `C:\Users\MSI\Documents\HDH\OS.pdf`, giữ nguyên bản gốc. 185 trang, 4.907.306 byte, không mã hóa; SHA-256 `53f094c99293745131ec94d76da3a59c418a18ce9abd5f18a3c156a4ac321231`.
- Bóc tách được 386.629 ký tự, 305.832 ký tự không trắng; trang 8/58/162 không trích xuất được text. Không suy ra mọi hình/bảng hoặc chữ trong ảnh đều được hiểu; không dùng OCR.
- Cấu hình chia đoạn 800 token mục tiêu/150 token overlap, đếm theo heuristic của dự án: 180 chunk, tổng 140.669 token ước lượng có tính phần overlap. Không coi đây là số token provider đã xác nhận.
- Máy đo: Windows 11, Ryzen 5 5600H, RAM 23,4 GiB, Radeon RX 5500M. Python 3.13.15, PostgreSQL 18, Chroma 1.5.9, Next.js 16.4.2.
- Adapter thật: REST qua `httpx` 0.28.1; có `google-genai` 2.32.0 nhưng không dùng SDK này để gửi request. Generation `gemini-3.5-flash-lite`; embedding `gemini-embedding-001`, 768 chiều. Chủ dự án đã xác nhận chỉ Free Tier, chưa bật Billing; không chuyển model hoặc API trả phí.
- API QA cổng 8001, DB `do_an_tn_test`, Chroma/uploads/cache QA riêng; pytest dùng `do_an_tn_phase7_tests`. Một client tuần tự. Frontend QA cổng 3000 kết nối 8001 bằng biến môi trường của tiến trình, không đổi `.env` production.
- Thời gian index: từ trước POST/retry đến polling thấy READY/ERROR, polling 3 giây. Generation: trước POST đến thấy trạng thái terminal, bao gồm retrieval, quota, retry; chưa trừ thời gian polling. Không gộp hai phiên bản thành cùng một mẫu benchmark.

## Lỗi tái hiện và thay đổi đã kiểm chứng

| Lỗi/ticket | Bằng chứng trước sửa | Sửa và bằng chứng sau sửa |
| --- | --- | --- |
| OS-01: embedding tuần tự mất tiến độ | Lượt đầu lỗi HTTP 429 tại request 45 sau 45,80 s. 44 lượt thành công trước đó không được checkpoint; transaction rollback làm mất các chunk/vectors chưa hoàn tất. | Gọi synchronous `batchEmbedContents` theo nhóm 8, cache vector theo hash nội dung/model/dimension; lưu manifest chunk trước khi gọi provider và commit sau mỗi lô. Test lỗi lô thứ hai rồi retry giữ nguyên UUID và bỏ qua 8 vector đã có. |
| OS-02: chặn API khi trích xuất PDF | Max response polling quan sát 11.973,18 ms ở baseline. | Đưa đọc file, extraction và chunking sang thread; max response polling lượt mới 1.331,61 ms. Có cải thiện nhưng chưa đạt mục tiêu CRUD 500 ms khi đang extraction. Đây là maximum, không phải p95. |
| OS-03: truy xuất dễ bỏ cuối sách | Planner cũ lấy vài mẫu đầu và dừng trước phần cuối; không phân bổ context theo chương. | Nhận diện 7 chương, query tiêu đề tài liệu + từng chương; lọc owner/document và các chunk đủ điều kiện trước vector query, giữ cosine ranking trong chương. Chọn context round-robin chương trong budget; các đề thật có nguồn thuộc cả 7 chương. |
| OS-04: lẫn câu hỏi có sẵn | Sách có mục lục và phần câu hỏi ôn tập ở cuối các chương. Danh mục nguồn cũ không loại chúng. | Phân tích trên toàn tài liệu để mask mục lục/ôn tập qua ranh giới chunk; giữ nguyên text/offset lưu trữ. 154/180 chunk có ít nhất một vùng lý thuyết cho phép; 26 bị loại hoàn toàn. Mọi nguồn của 60 câu thật đều nằm trong vùng được phép. |
| OS-05: PDF mất dấu | PDF trả HTTP 200 và đúng magic bytes nhưng ảnh render thiếu hàng loạt chữ tiếng Việt; tiêu đề có `<...>` còn bị hiểu là markup. | Nhúng DejaVu Sans regular/bold/oblique/bold-oblique kèm giấy phép; escape tiêu đề và normalize NFC chỉ ở bản xuất. Test tái hiện thất bại trước sửa, đạt sau sửa. Cả ba PDF tải lại giữ đủ tiêu đề và 20 stem; xem toàn bộ 3 trang của đề mẫu đầu không thấy mất dấu/cắt chữ. |

Batching dùng endpoint đồng bộ của cùng model, không dùng dịch vụ batch bất đồng bộ trả phí. API của Google mô tả [batchEmbedContents](https://ai.google.dev/api/embeddings); giấy phép font được lưu cùng [font nguồn](https://dejavu-fonts.github.io/License.html). Gộp HTTP không loại bỏ quota token/đầu vào.

## Số đo thực tế

### Lập chỉ mục: n=1 mỗi phiên bản

| Phiên bản | Kết quả | Thời gian quan sát | HTTP provider | Lỗi |
| --- | --- | ---: | ---: | --- |
| Baseline | ERROR, chưa hoàn tất | 45,80 s | 45 embedContent | 1 HTTP 429; 1/1 tài liệu lỗi |
| Sau sửa | READY, 180/180 chunk/vector | 442,51 s, khoảng 7 phút 23 giây | 23 batchEmbedContents, 180 đầu vào | 0/23 HTTP lỗi; 0/1 tài liệu lỗi |

Upload/retry trả 202 sau 116,70 ms ở baseline và 56,91 ms ở bản sửa. Có một probe batch riêng 2 chunk trả 200, đúng 2 vector 768 chiều; probe không được trộn với phép đo index. Không công bố p50/p90/p95 index từ một mẫu như kết quả nghiệm thu. Đây là bài thử 185 trang, không thay thế bài đo 50 trang theo NFR1.1.

Ngân sách điều phối embedding mặc định: 8 đầu vào/lô, 80 đầu vào/phút và 24.000 token ước lượng/phút; ước lượng dùng heuristic ký tự với hệ số 1,25 để chừa dư địa. Đây là hạn mức phía ứng dụng, không phải quota Google đã xác nhận và không bảo đảm tránh 429 khi project còn client khác. Lượt index này không có 429; quota ngày thật chưa bị thử đến cạn. Counter theo tiến trình, không điều phối phân tán nhiều worker.

### Sinh đề: n=3, cùng tài liệu READY

Cấu hình mỗi job: 20 câu, 4 dạng MCQ/TRUE_FALSE/FILL_BLANK/ESSAY; năng lực 40/40/20. Mỗi đề lưu 5 câu mỗi dạng, năng lực 8/8/4.

| Job | Trạng thái | Câu lưu / lỗi | Thời gian | Lượt generation | Nguồn khớp / hợp lệ theo mask |
| --- | --- | --- | ---: | ---: | --- |
| 1 | SUCCEEDED | 20/0 | 34,14 s | 4 | 27/27 |
| 2 | SUCCEEDED | 20/0 | 43,79 s | 5, có một retry 429 | 33/33 |
| 3 | SUCCEEDED | 20/0 | 27,63 s | 4 | 45/45 |

p50 **34,14 s**, p90 **41,86 s**, p95 **42,82 s**, nội suy tuyến tính trên 3 mẫu; không đủ tối thiểu 30 job để nghiệm thu. Ngưỡng NFR1.2 p95 < 30 s **không đạt trên mẫu này**. Không bỏ job chậm/quota khỏi thống kê.

Generation provider: 13 HTTP generateContent, trong đó 1 HTTP 429 `GenerateContentInputTokensPerModelPerMinute-FreeTier`, provider yêu cầu chờ 15 s và retry đã thành công. Tỷ lệ HTTP lỗi generation là 1/13 = 7,69%, tỷ lệ job lỗi terminal 0/3. Cùng giai đoạn có 20 HTTP batchEmbedContents đều thành công; tổng provider là 33 HTTP với 1 lỗi = 3,03%. Các tỷ lệ này khác mẫu số và không được gọi chung là “tỷ lệ lỗi hệ thống”.

105 trích dẫn của 60 câu đều khớp đúng substring và vùng lý thuyết được phép, có nguồn từ cả 7 chương, phạm vi trang của các chunk nguồn 21–184. Đây không phải chứng minh bao phủ mọi chủ đề hoặc mọi trang. Kiểm tra nhãn enum/Bloom mapping đạt không có nghĩa thao tác tư duy thực tế đúng Bloom.

### Kiểm tra ứng dụng và xuất file

- DRAFT export PDF trả 409 trong cả 3 lượt; sau thao tác duyệt QA, PDF/DOCX trả 200. REVIEWED trong bài thử chỉ kiểm tra luồng kỹ thuật, **không phải giảng viên duyệt nội dung**.
- Bản PDF trước sửa font được giữ nguyên làm bằng chứng lỗi; PDF tải lại sau sửa lần lượt 76.696/76.437/76.797 byte, mỗi đề 3 trang, kiểm tra đầy đủ tiêu đề và 20 stem. Không sinh lại câu hỏi để kiểm tra export.
- Edge QA mở đúng đề đầu từ OS.pdf, có 20 question cards, 20 panel nguồn, mở được trích dẫn; nút PDF/DOCX bật ở REVIEWED; tài khoản giảng viên không có menu quản trị. Không coi đây là E2E lặp lại mọi module tài khoản/upload.
- `npm run build` exit 0, TypeScript hoàn tất; không có script lint độc lập được chạy trong lượt này.
- Backend mặc định: **63/63 test** trong 36,40 s, không lỗi/skip; đảo thứ tự module cũng **63/63** trong 35,12 s. Đây là hai thứ tự module, không chứng minh mọi hoán vị/nhánh đều đã phủ. Ca scan cũ vẫn đạt; JUnit lưu riêng.

## Soát xét nội dung: chưa đạt

Agent đã đọc stem, đáp án và toàn bộ nguồn của đề thứ nhất. Ví dụ lỗi, theo số câu trong file:

| Câu | Vấn đề | Vì sao chưa được chấp nhận |
| --- | --- | --- |
| 11 | Nguồn không hỗ trợ đáp án | Câu hỏi cần `choosing=false` trong Bakery, nhưng quote nói về mô hình bộ nhớ của bộ vi xử lý. |
| 15 | Nguồn chưa đủ | Điền `bus` cho trace trên mainboard; quote chỉ liệt kê thành phần chipset. |
| 17 | Nguồn không hỗ trợ giải pháp | Đáp án khuyến nghị timed sleep nhưng quote chỉ nói ví dụ luồng định kỳ lưu tài liệu. |
| 10 | Nhãn Analyze chưa phù hợp | TRUE_FALSE nhắc lại định nghĩa bộ lập lịch, không có thao tác phân tích. |
| 11 | Nhãn Apply chưa phù hợp | Điền giá trị trong một quy tắc có sẵn là nhớ lại, chưa phải vận dụng vào tình huống mới. |
| 19 | Nhãn Evaluate chưa phù hợp | Điền “Linux” từ số liệu nguyên văn vẫn là nhớ lại dù stem thêm lời dẫn “đánh giá”. |

Các quan sát là ví dụ lỗi, không phải tỷ lệ lỗi toàn bộ 60 câu. Chưa có phiếu rubric giảng viên/gold labels, chưa đo context precision/recall; không công bố tỷ lệ chính xác nội dung. Dữ liệu nguồn còn có header/footer và tham chiếu hình/bảng nên cần cải thiện lọc ngữ cảnh, kiểm chứng ngữ nghĩa và đánh giá thủ công trước nghiệm thu.

## Yêu cầu/ticket và trạng thái

| Yêu cầu/ticket | Bằng chứng test | Đạt/chưa đạt | File liên quan và rủi ro mở |
| --- | --- | --- | --- |
| P2-T1/P2-T2/P2-T3: học liệu dài, chunk/index, retry | OS.pdf READY; 180 vectors; test lỗi lô 2 và resume giữ UUID | Đạt trên mẫu; chưa benchmark chung | `ingestion.py`, `ai_client.py`; token count vẫn ước lượng, chưa xác minh trần input/tokenizer theo model cho mọi chunk |
| RAG rộng từ đầu; không dùng ngân hàng có sẵn | Query 7 chương; mask toàn tài liệu; 105 nguồn đạt chuỗi/vùng | Đạt kỹ thuật trên mẫu | `source_policy.py`, `planner.py`, `retriever.py`, `budget.py`; detector heading là heuristic, chưa bảo đảm mọi định dạng sách |
| P4: sinh theo ma trận/nguồn | 3 job 20/20; 5 mỗi dạng; 8/8/4; giữ retry quota thật | Đạt số lượng/cấu trúc, chưa đạt ngữ nghĩa | `llm_generator.py`, `job_runner.py`, `verifier.py`; nguồn/Bloom còn lỗi như trên |
| P5-T2: PDF/DOCX, chỉ bản đề, REVIEWED | 409 trước duyệt, 200 sau duyệt; test sentinel chống lộ đáp án; PDF Unicode kiểm tra text và render | Đạt các ca đã thử | `exporter.py`, `app/assets/fonts/`; DOCX kiểm tra tải/chữ ký và test cũ, chưa render Word riêng trong lượt này |
| P6: xem đề/chứng cứ trong FE | Edge đúng exam ID của OS.pdf; build exit 0 | Đạt ca xem/xuất trên QA | `frontend/src/app/page.tsx`; chưa E2E lặp toàn bộ thao tác UI |
| P7-T1: regression | 63/63 mặc định; JUnit | Đạt bộ ca hiện có, không đồng nghĩa phủ mọi nhánh | `tests/test_large_document_pipeline.py` bổ sung 12 ca; kiểm thử đảo module lưu riêng |
| P7-T2/NFR | Index 442,51 s n=1; generation p95 42,82 s n=3, giữ 429 | Chưa đạt nghiệm thu | Thiếu bài 50 trang chuẩn, 30 job đa môn, rubric giảng viên; không nới mục tiêu để gọi là đạt |

Đặc tả đã chốt: không đổi. Đã code: có các bản sửa trên. Đã test: có số đo và artifact nêu rõ. Đã đạt benchmark/chất lượng toàn đồ án: **chưa**.

## Bằng chứng và cách xem lại

Tất cả nằm trong [evidence/os-pdf-20261023](../../evidence/os-pdf-20261023): metadata preflight; baseline/optimized ingestion; telemetry đã bỏ payload/key; kết quả 3 job; quan sát thủ công; JUnit; ảnh Edge; ảnh PDF trước/sau font; bản đề mẫu PDF/DOCX. Không đưa bản trích xuất toàn bộ giáo trình, browser profile, token đăng nhập hoặc cache vector vào evidence của dự án.

- [Kết quả sinh đề](../../evidence/os-pdf-20261023/generation-results.json).
- [PDF mẫu sau sửa font](../../evidence/os-pdf-20261023/sample-1-exam-unicode.pdf), [DOCX mẫu](../../evidence/os-pdf-20261023/sample-1-exam.docx): chỉ dùng để kiểm tra kỹ thuật, chưa được giảng viên phê duyệt nội dung.
- [JUnit mặc định](../../evidence/os-pdf-20261023/pytest-63.xml), [kiểm thử đảo module](../../evidence/os-pdf-20261023/pytest-63-reverse-modules.xml).
- [Quan sát thủ công](../../evidence/os-pdf-20261023/manual-observations.json), [UI](../../evidence/os-pdf-20261023/browser.json).

Không dùng Git. Không xóa dữ liệu/tài liệu cũ. Bản gốc PDF được kiểm tra checksum trước và sau. Cache là dữ liệu dẫn xuất; chưa bổ sung chính sách TTL/xóa cache khi xóa học liệu trong đợt này.
