# Bắt đầu đọc tài liệu đồ án

Hệ thống sinh câu hỏi mới từ học liệu giảng viên chọn. Giảng viên xem đáp án và chứng cứ, duyệt đề rồi xuất PDF hoặc DOCX cho thí sinh.

| Bạn muốn | Mở tài liệu |
| --- | --- |
| Chạy và thử lần đầu | [Chạy backend và frontend](../README.md) · [Tạo đề đầu tiên](tutorials/first-exam-on-paper.md) |
| Xem tiến độ và việc còn mở | [Trạng thái triển khai](reports/REPORT_DONG_BO.md) · [Audit RAG](reports/RAG_QUALITY_AUDIT_20261110.md) · [Benchmark](reports/BENCHMARK_REPORT.md) |
| Đọc yêu cầu và thiết kế | [Đề cương gốc](specifications/De_Cuong/De_cuong_do_an_v1_Nguyen_Minh_Thanh.docx) · [SRS](specifications/SRS.md) · [Kiến trúc](specifications/SYSTEM_ARCHITECTURE.md) · [Ma trận truy vết](specifications/TRACEABILITY.md) |
| Làm một thao tác | [Test tay](how-to/manual-test.md) · [Lập chỉ mục](how-to/index-a-document.md) · [Chạy job](how-to/run-generation-job.md) · [Soát câu hỏi](how-to/validate-generated-questions.md) |
| Tra cứu khi viết code | [API](reference/api-contract.md) · [Dữ liệu](reference/data-model.md) · [Cấu hình](reference/configuration.md) · [Hợp đồng câu hỏi](reference/question-contract.md) |
| Hiểu cách hệ thống hoạt động | [Ranh giới](explanation/system-boundaries-and-architecture.md) · [RAG, Bloom và soát xét](explanation/rag-bloom-and-review.md) |

## Đặc tả bổ sung

- [Groq làm tuyến sinh dự phòng tùy chọn](specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md).
- [Đề thi không sử dụng tài liệu](specifications/changes/CLOSED_BOOK_EXAM_20261026.md).
- [Cách ra đề theo môn và bỏ câu điền khuyết](specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md).
- [Sinh đề từ nhiều học liệu](specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md).

Các bổ sung trên đang nằm trong Markdown. Bản Word vẫn là bản nền để đối chiếu.

## Kế hoạch và lịch sử

- [Kế hoạch triển khai](planning/IMPLEMENTATION_PLAN.md) và [kế hoạch tối ưu sinh đề](planning/GENERATION_SPEED_QUALITY_PLAN_20261109.md).
- [Báo cáo các đợt thử](reports/history/README.md) và [bản lưu tài liệu cũ](archive/README.md). Dữ liệu thô nằm trong thư mục evidence.
