# Báo cáo benchmark PHASE 7 — 22/10/2026

## Kết luận đo lường

Chưa đạt điều kiện nghiệm thu benchmark toàn hệ thống. Hai phép đo 30 mẫu trên API đọc và retrieval của một tài liệu QA cho kết quả dưới ngưỡng thời gian SRS trong cấu hình đã thử. Bài thử sinh 20 câu kết thúc `PARTIAL_FAILED` (1 câu hợp lệ trên 20 câu yêu cầu). Chưa đo lập chỉ mục tài liệu 50 trang; chưa có 30 job đa dạng và rubric đánh giá của giảng viên. Không suy rộng từ một smoke test hoặc một tài liệu một chunk.

## Cấu hình và nguồn số liệu

| Mục | Giá trị đã xác minh |
| --- | --- |
| Ngày đo | 22/10/2026, múi giờ Asia/Saigon |
| Máy | Windows 11 Home Single Language; AMD Ryzen 5 5600H; RAM 23,4 GiB; Radeon RX 5500M và AMD Radeon Graphics |
| Backend | Python 3.13.15; FastAPI, một tiến trình; PostgreSQL 18 database QA `do_an_tn_test`; ChromaDB 1.5.9 |
| Frontend | Next.js 16.4.2; `npm run build` thành công ngày đo |
| Generation | `gemini-3.5-flash-lite`; Gemini Developer API Free Tier, tài khoản không bật Billing theo xác nhận của chủ dự án |
| Embedding | `gemini-embedding-001`, vector 768 chiều đã xác minh bằng request thật |
| Adapter gọi model | HTTP REST qua `httpx` 0.28.1; `google-genai` 2.32.0 có cài nhưng không phải adapter đang được code dùng |
| Tải đo | Tuần tự, một client/một tài khoản QA; không có kiểm thử nhiều người dùng đồng thời |
| Dữ liệu | Tài liệu TXT QA ngắn, một chunk; không đại diện học liệu 50 trang hoặc nhiều môn học |

Ảnh [hạn mức thực tế của project](evidence/gemini-free-tier-quota-2026-10-22.png) do chủ dự án cung cấp cho thấy `Gemini 3.5 Flash Lite`: 15 RPM, 250K TPM, 500 RPD; `Gemini Embedding 1`: 100 RPM, 30K TPM, 1K RPD tại thời điểm chụp. Các giá trị này là cấu hình hiển thị, không phải kết quả đo ngưỡng thực tế bằng bài thử 429. Các biểu đồ `Gemini 3.8 Flash` thuộc model khác và không được áp dụng cho generation đang dùng. Quota có thể thay đổi; đối chiếu lại trong AI Studio trước mỗi đợt thử.

## Kết quả thô theo NFR

Percentile tính theo nội suy tuyến tính trên toàn bộ thời gian quan sát, không loại mẫu lỗi. Với một mẫu, p50/p90/p95 chỉ là cùng một giá trị quan sát, không đủ kết luận phân vị quần thể. Các JSON bằng chứng chỉ chứa thời gian, mã trạng thái, bộ đếm và mã lỗi; không chứa API key hoặc nội dung học liệu.

| SRS | Phép đo và mẫu số | p50 | p90 | p95 | Lỗi / 429 | Kết luận |
| --- | --- | ---: | ---: | ---: | --- | --- |
| NFR1.1 index 50 trang < 60 s | Chưa có tệp 50 trang phù hợp và chưa chạy đo | — | — | — | — | **Chưa kiểm chứng** |
| NFR1.2 20 câu terminal < 30 s | 1 job, 20 câu yêu cầu, kết thúc `PARTIAL_FAILED`; 1 hợp lệ, 15 bị từ chối, 4 slot model không trả (bộ đếm cũ chưa ghi phần thiếu) | 15.130,17 ms | 15.130,17 ms | 15.130,17 ms | 1/1 job không thành công; không quan sát 429 | **Không đạt đầu ra; chưa đủ mẫu để kết luận p95** |
| NFR1.3 retrieval toàn bộ đề < 2 s | 30 lượt `BroadRetriever` cùng một tài liệu một chunk; mỗi lượt 2 query, 1 candidate | 1.692,65 ms | 1.786,03 ms | 1.829,73 ms | 0/30; 0 lần 429 | **Đạt trên mẫu QA hẹp; chưa kết luận cho nhiều chương/tài liệu** |
| NFR1.4 CRUD < 500 ms | 30 GET `/api/v1/documents`, tuần tự, một admin QA | 50,90 ms | 61,50 ms | 126,09 ms | 0/30; 0 lần 429 | **Đạt trên endpoint và tải đo này** |

Embedding query chiếm phần lớn thời gian retrieval; p95 của tổng thời gian embedding trong mỗi lượt xấp xỉ 1.761,2 ms. Số query là 2/lượt và số candidate là 1/lượt. Không dùng kết quả này để khẳng định truy xuất nhiều chương đạt p95 < 2 s.

Tệp số đo: [CRUD 30 mẫu](evidence/phase7-crud-30.json), [retrieval 30 mẫu](evidence/phase7-retrieval-30.json), [generation 20 câu 1 mẫu](evidence/phase7-generation-20q-1.json). Script tái chạy: [`../scripts/benchmark_nfr.py`](../scripts/benchmark_nfr.py). Script không chọn model trả phí, không tự đổi model khi gặp 429 và từ chối ghi đè file kết quả cũ. Để đo chỉ tiêu index, truyền đúng số tệp PDF 50 trang khác nhau qua `--index-files`; không dùng bản sao trùng hash. Để nghiệm thu generation, cần ít nhất 30 job theo SRS §9.7; ghi cả job lỗi và partial.

## Kiểm tra chất lượng câu hỏi

Một luồng E2E Free Tier khác sinh thành công 1 câu, trích dẫn đúng chuỗi trong chunk, giảng viên có thể duyệt và tải bản đề PDF/DOCX. Điều này kiểm tra hợp đồng kỹ thuật và khả năng thao tác, không chứng minh đáp án hoặc Bloom đúng. Chưa có bộ học liệu đa môn, gold labels cho context precision/recall hoặc phiếu chấm thủ công của giảng viên. Vì vậy NFR2.1–NFR2.6 đều **chưa kiểm chứng**; tỷ lệ 95%/90%/85% trong SRS vẫn là mục tiêu, không phải kết quả.

## Giới hạn và việc còn mở

- Bài thử 20 câu được đo **trước** khi sửa bộ đếm slot thiếu. File kết quả gốc giữ nguyên 1 hợp lệ + 15 thất bại; 4 slot không được model trả về. Mã nguồn hiện đã đếm 4 slot này là thất bại, nhưng chưa chạy lại job thật nên không ghi là đã khắc phục kết quả generation.
- Chưa có bài thử trực tiếp cho quota 429/ngày. Bộ test mô phỏng 429 xác nhận `Retry-After` và không chuyển model; biểu đồ AI Studio không thay thế bài thử lỗi E2E.
- Chưa đo 50 trang, 30 job, nhiều người dùng, nhiều môn học hoặc đánh giá nội dung do giảng viên chấm. Không tuyên bố đạt toàn bộ PHASE 7/NFR.
