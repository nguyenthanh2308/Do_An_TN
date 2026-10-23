# Báo cáo đối chiếu SRS — kiến trúc — triển khai (22/10/2026)

## Trạng thái theo từng lớp bằng chứng

| Lớp | Trạng thái | Căn cứ |
| --- | --- | --- |
| Đã chốt đặc tả | **Có** | [SRS v1.4](SRS.md), [kiến trúc v1.3](SYSTEM_ARCHITECTURE.md), [kế hoạch](IMPLEMENTATION_PLAN.md) được giảng viên hướng dẫn chốt làm căn cứ triển khai. |
| Đã code | **Backend và frontend có mã nguồn; PHASE 7 còn việc mở** | FastAPI/Next.js; script [`../scripts/benchmark_nfr.py`](../scripts/benchmark_nfr.py); sửa adapter Gemini và bộ đếm câu thiếu. |
| Đã test | **40/40 test backend đạt ở hai thứ tự module; một luồng browser-origin E2E thật đạt** | `pytest` trên database riêng `do_an_tn_phase7_tests`; Next.js build; E2E trên `do_an_tn_test`. Các nhánh chưa phủ liệt kê dưới đây. |
| Đã đạt benchmark | **Chưa** | [Báo cáo benchmark](BENCHMARK_REPORT.md): 20 câu `PARTIAL_FAILED`; chưa đo 50 trang, tối thiểu 30 job và rubric giảng viên. |

Không tuyên bố đồ án hoàn thiện hoặc toàn bộ PHASE 7 đạt AC. Bảng mã băm của báo cáo đồng bộ cũ là dấu vết lịch sử, không còn xác nhận nội dung hiện hành sau khi mã nguồn/tài liệu được cập nhật.

## Luồng tích hợp đã quan sát

Trên backend `127.0.0.1:8000` và giao diện Next.js chạy cùng nhau, với database QA tách biệt và Gemini Developer API Free Tier thật: admin đăng nhập và tạo giảng viên (201); giảng viên đăng nhập bị chặn bởi yêu cầu đổi mật khẩu, đổi mật khẩu (200), tải TXT (202), tài liệu chuyển `READY` với một chunk, tạo job sinh 1 câu mới `SUCCEEDED`, xem câu và trích dẫn khớp đúng substring của chunk. Xuất khi đề `DRAFT` bị chặn (409); sau khi giảng viên duyệt `REVIEWED`, tải PDF (200, 2.168 byte) và DOCX (200, 36.935 byte). Đây là kiểm chứng một luồng QA, không phải kiểm định chất lượng nội dung hoặc hiệu năng 20 câu. Không tạo file đáp án riêng.

Model generation thực gọi là `gemini-3.5-flash-lite`, embedding là `gemini-embedding-001` 768 chiều. Lỗi 404 của default generation cũ đã được khắc phục bằng model đã thử hoạt động. API key truyền trong header server-side, không gắn vào URL; frontend không nhận key. Ảnh [quota Free Tier](evidence/gemini-free-tier-quota-2026-10-22.png) cho riêng 3.5 Flash Lite là 15 RPM/250K TPM/500 RPD; không lấy giới hạn của 3.8 Flash để áp cho 3.5.

## Đối chiếu AC PHASE 7 và ca lỗi SRS

| Yêu cầu/ticket | Bằng chứng kiểm thử | Đạt/chưa đạt | File liên quan và rủi ro còn mở |
| --- | --- | --- | --- |
| P7-T1 AC1 — suite tự động, không phụ thuộc thứ tự | 40/40 `pytest` thứ tự mặc định và 40/40 đảo thứ tự module, trên DB pytest riêng; không dùng quota Gemini thật | **Một phần** | [`../backend/tests/`](../backend/tests/) bao phủ các ca đã viết; chưa chứng minh mọi tổ hợp thứ tự hoặc các nhánh bên dưới. |
| P7-T1 AC2 — rubric giảng viên kiểm tra đáp án/Bloom | Unit test cố ý cho thấy evidence đúng chuỗi vẫn có thể mang đáp án sai | **Chưa đạt** | [`../backend/tests/test_phase7_regression.py`](../backend/tests/test_phase7_regression.py); chưa có phiếu chấm thủ công/gold labels từ giảng viên. |
| P7-T2 AC1 — script p50/p90/p95 và 429 | Script có 4 mode index/generation/retrieval/CRUD, lưu mẫu số, phân vị, lỗi, HTTP 429, metadata model/adapter | **Một phần** | [`../scripts/benchmark_nfr.py`](../scripts/benchmark_nfr.py); index 50 trang và 30 job chưa chạy. |
| P7-T2 AC2 — kết quả kèm lỗi, không chọn lọc mẫu | Báo cả job 20 câu `PARTIAL_FAILED`, số liệu thô cho CRUD/retrieval và điều kiện đo | **Một phần** | [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md); chưa đủ mẫu để kết luận NFR1.1/1.2/2.x. |
| Admin cấp tài khoản → buộc đổi mật khẩu | Browser-origin E2E thật; test auth/RBAC | **Đạt trên QA** | [`../backend/tests/test_auth_and_rbac.py`](../backend/tests/test_auth_and_rbac.py); chưa thử triển khai mạng/HTTPS. |
| Upload, một chunk, nhiều chương, scan không text | E2E một chunk; unit/integration cho ba nhánh; scan vào `EXTRACTION_FAILED` | **Đạt trong test** | [`../backend/tests/test_phase2_ingestion.py`](../backend/tests/test_phase2_ingestion.py); không có OCR theo phạm vi. |
| Index thiếu/hỏng, không có context phù hợp, token budget | Test `INDEX_INCONSISTENT`, `CONTEXT_NOT_FOUND`, bộ chọn context động | **Đạt trong test** | [`../backend/tests/test_phase3_rag_retrieval.py`](../backend/tests/test_phase3_rag_retrieval.py); chưa benchmark context nhiều chương. |
| 429, quota ngày, Retry-After; JSON sai | HTTP fake 429 và JSON/schema sai kiểm tra retry/repair và không đổi model | **Đạt ở adapter mô phỏng; chưa có 429 E2E thật** | [`../backend/tests/test_phase7_regression.py`](../backend/tests/test_phase7_regression.py); chưa xác minh giới hạn thực bằng request dồn tải. |
| Nguồn sai, nguồn đúng nhưng đáp án sai | Test bác trích dẫn không có trong chunk; tự căn chỉnh offset khi quote nguyên văn; test cho thấy đáp án sai vẫn qua kiểm chứng chuỗi | **Đạt kiểm tra kỹ thuật; chưa đạt kiểm chứng sư phạm** | [`../backend/app/services/verifier.py`](../backend/app/services/verifier.py); bắt buộc giảng viên duyệt, rubric chất lượng còn mở. |
| Job sinh một phần, bộ đếm, hủy, restart | Job 20 câu thật `PARTIAL_FAILED` 1/20; test hủy QUEUED/RUNNING và `PROCESS_INTERRUPTED`; sửa đếm 4 slot model bỏ sót, 40 test lại đạt | **Một phần** | [`../backend/app/services/job_runner.py`](../backend/app/services/job_runner.py); job lịch sử giữ nguyên bộ đếm cũ; chưa chạy lại 20 câu sau sửa hoặc kiểm tra hủy E2E khi đang gọi provider. |
| Sai owner/idempotency | Integration test trả 404 cho tài nguyên owner khác; cùng key/cùng payload giữ job, key khác payload 409 | **Đạt trong test** | [`../backend/tests/test_owner_isolation.py`](../backend/tests/test_owner_isolation.py), [`../backend/tests/test_phase4_phase5.py`](../backend/tests/test_phase4_phase5.py). |
| Nguồn xóa mềm vẫn truy vết được | Integration test tạo đề, xóa mềm tài liệu (204), GET tài liệu 404 nhưng GET đề vẫn trả evidence_quote gốc | **Đạt trong test; chưa kiểm tra UI E2E riêng** | [`../backend/tests/test_phase4_phase5.py`](../backend/tests/test_phase4_phase5.py); cần xác nhận giao diện vẫn hiển thị nguồn sau soft delete. |
| DRAFT/REVIEWED, xuất bản đề | E2E thật DRAFT 409, REVIEWED PDF/DOCX 200; test không xuất JSON | **Đạt trên QA** | [`../backend/tests/test_phase4_phase5.py`](../backend/tests/test_phase4_phase5.py); chưa kiểm thủ công bố cục bản đề nhiều trang. |
| Frontend/Backend tích hợp | Browser-origin API và trạng thái giao diện xác nhận; `npm run build` thành công | **Một phần** | Chưa có bộ E2E tự động chạy lại toàn bộ thao tác UI bằng click sau thay đổi backend. |

## Các khác biệt cần xử lý trước nghiệm thu

1. Bài thử 20 câu thất bại về số lượng: 1 câu hợp lệ, 15 câu bị loại và 4 slot không được model trả. Bộ đếm đã sửa trong code nhưng chưa kiểm chứng lại bằng job Free Tier thật. Không dùng thời gian 15,13 giây của job partial để tuyên bố NFR1.2 đạt.
2. P7-T1 AC2, NFR2.1–NFR2.6 cần giảng viên đánh giá đáp án, nhãn Bloom, độ liên quan và gold labels; bộ kiểm tra cấu trúc/evidence không thay thế đánh giá này.
3. Chưa đo index PDF 50 trang, chưa có ít nhất 30 job đa dạng như SRS §9.7; kết quả 30 lượt retrieval chỉ là một chunk, 30 lượt CRUD chỉ là GET tuần tự một người dùng.
4. Chưa kiểm tra UI E2E cho soft-deleted source, hủy khi provider đang chờ, và tải đồng thời. Các lỗi 429/JSON sai đã được kiểm tra bằng fake provider, chưa bằng lỗi quota thật của project.
5. Free Tier là điều kiện vận hành hiện tại; hạn mức ảnh chụp không bảo đảm tốc độ hoặc khả dụng về sau. Không tự chuyển sang API trả phí.

Các file dữ liệu E2E và tài liệu cũ được giữ nguyên; `do_an_tn_phase7_tests` dùng riêng cho pytest. Không dùng Git trong đợt làm việc này.
