# Mục lục tài liệu đồ án

Bắt đầu ở [README chạy backend/frontend](../README.md) nếu cần mở hệ thống để test tay.
Hệ thống phục vụ giảng viên, sinh câu hỏi mới từ học liệu và không dùng ngân hàng câu hỏi.

## Hướng dẫn theo Diataxis

- `tutorials/`: học quy trình qua [một đề thi trên giấy](tutorials/first-exam-on-paper.md).
- `how-to/`: [test tay](how-to/manual-test.md), [chuẩn bị demo](how-to/prepare-ai-demo.md), [lập chỉ mục](how-to/index-a-document.md), [job và quota](how-to/run-generation-job.md), [kiểm chứng câu hỏi](how-to/validate-generated-questions.md).
- `reference/`: tra [API](reference/api-contract.md), [dữ liệu](reference/data-model.md), [cấu hình](reference/configuration.md), [hợp đồng câu hỏi](reference/question-contract.md).
- `explanation/`: hiểu [ranh giới và kiến trúc](explanation/system-boundaries-and-architecture.md), [RAG, Bloom và soát xét](explanation/rag-bloom-and-review.md).

## Đặc tả và hồ sơ triển khai

Các hồ sơ dưới đây được tách khỏi hướng dẫn sử dụng vì có mục đích phê duyệt, truy vết hoặc ghi nhận kết quả.

- `specifications/`: [SRS v1.4](specifications/SRS.md), [kiến trúc v1.3](specifications/SYSTEM_ARCHITECTURE.md), [ma trận đối chiếu](specifications/TRACEABILITY.md).
- Bản Word baseline: [SRS](specifications/SRS_v1.4_Dong_Bo.docx), [kiến trúc](specifications/SYSTEM_ARCHITECTURE_v1.3_Dong_Bo.docx).
- [Đề cương gốc](specifications/De_Cuong/De_cuong_do_an_v1_Nguyen_Minh_Thanh.docx) xác định phạm vi đề tài.
- `specifications/changes/`: [bổ sung Groq generation dự phòng](specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md), [đề thi không sử dụng tài liệu](specifications/changes/CLOSED_BOOK_EXAM_20261026.md), [cách ra đề theo môn và ngừng sinh điền khuyết](specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md).
- `planning/`: [kế hoạch triển khai 7 phase](planning/IMPLEMENTATION_PLAN.md).
- `reports/`: [đồng bộ và AC còn mở](reports/REPORT_DONG_BO.md), [benchmark](reports/BENCHMARK_REPORT.md), [cách ra đề theo môn](reports/EXAM_PROFILE_QUALITY_REPORT_20261026.md), [đề thi không tài liệu](reports/CLOSED_BOOK_QUALITY_REPORT_20261026.md), [độ ổn định generation](reports/GENERATION_RELIABILITY_REPORT_20261023.md), [OS.pdf 185 trang](reports/OS_PDF_TEST_REPORT_20261023.md), [Groq fallback](reports/GROQ_FALLBACK_REPORT_20261023.md).
- `evidence/`: số liệu thô, JUnit, ảnh quota/UI và file đề QA. Chia theo đợt thử nghiệm; các file đề QA không phải đề đã được giảng viên nghiệm thu.
- `archive/`: [các bản tài liệu cũ và bản đồ chuyển đường dẫn](archive/README.md).

## Thứ tự sử dụng nguồn

1. Đọc đề cương, SRS và kiến trúc baseline khi xác định phạm vi hoặc yêu cầu.
2. Đọc kèm change request cho thay đổi mới. Bổ sung Groq và quy tắc đề thi không tài liệu chưa được gộp vào hai bản Word baseline.
3. Dùng kế hoạch để xác định công việc; dùng báo cáo và evidence để xác nhận việc đã làm.
4. Dùng README/how-to để vận hành. Các trang mô tả phương án thiết kế không thay cho kết quả kiểm thử.
5. Không dùng archive hoặc snapshot `before-*` làm đặc tả hiện hành.

Đặc tả baseline đã chốt, mã nguồn đã triển khai, kiểm thử đã chạy và benchmark đã đạt là bốn trạng thái riêng.
Lần regression đã ghi nhận 77/77 backend tests. Chất lượng nguồn/Bloom và benchmark vẫn còn mục chưa đạt.
Việc sắp xếp thư mục không thay đổi yêu cầu, không phê duyệt lại baseline và không bổ sung kết quả test chức năng.

## Quy tắc cập nhật

- Giữ bốn nhóm Diataxis theo mục đích đọc; không đặt báo cáo test vào tutorial.
- Đặt báo cáo mới trong `reports/`; đặt bằng chứng kèm theo trong `evidence/<dot-thu>/`.
- Không sửa số liệu lịch sử để thay bằng lượt thử tốt hơn.
- Khi đổi vị trí tài liệu, sửa liên kết ở tài liệu hiện hành. Snapshot lịch sử được giữ nguyên.
- Không đưa `.env`, token, API key, browser profile, database hoặc vector cache vào hồ sơ.
