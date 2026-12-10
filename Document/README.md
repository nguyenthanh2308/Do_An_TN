# Đọc tài liệu từ đâu?

## Ba nơi cần đọc trước

1. [README chính](../README.md): cài đặt và chạy BE/FE để test tay.
2. [Trạng thái đồ án](reports/REPORT_DONG_BO.md): phần đã làm, đã test và việc chưa đạt.
3. [Benchmark hiện tại](reports/BENCHMARK_REPORT.md): số liệu model thật và giới hạn chất lượng.

Dự án chưa được nghiệm thu hoàn tất. Trạng thái SUCCEEDED cho biết đủ số câu qua kiểm tra tự động, không bảo đảm mọi câu đúng học thuật.

## Tra cứu theo việc cần làm

| Bạn cần | Tài liệu |
| --- | --- |
| Tạo và soát đề đầu tiên | [Hướng dẫn đầu tiên](tutorials/first-exam-on-paper.md) · [Test tay](how-to/manual-test.md) |
| Lập chỉ mục, chạy job, soát câu | [Lập chỉ mục](how-to/index-a-document.md) · [Chạy job](how-to/run-generation-job.md) · [Soát câu](how-to/validate-generated-questions.md) |
| Đọc yêu cầu và thiết kế | [SRS](specifications/SRS.md) · [Kiến trúc](specifications/SYSTEM_ARCHITECTURE.md) · [Truy vết AC](specifications/TRACEABILITY.md) · [Đề cương gốc](specifications/De_Cuong/De_cuong_do_an_v1_Nguyen_Minh_Thanh.docx) |
| Tra cứu khi sửa code | [API](reference/api-contract.md) · [Dữ liệu](reference/data-model.md) · [Cấu hình](reference/configuration.md) · [Hợp đồng câu hỏi](reference/question-contract.md) |
| Hiểu RAG và kiểm chứng | [Ranh giới hệ thống](explanation/system-boundaries-and-architecture.md) · [RAG, Bloom và soát xét](explanation/rag-bloom-and-review.md) |
| Xem kế hoạch | [Triển khai](planning/IMPLEMENTATION_PLAN.md) · [Tối ưu tốc độ/chất lượng](planning/GENERATION_SPEED_QUALITY_PLAN_20261109.md) |

## Tài liệu bổ sung và lịch sử

Các thay đổi đặc tả: [đề đóng](specifications/changes/CLOSED_BOOK_EXAM_20261026.md), [cách ra đề và bỏ điền khuyết](specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md), [nhiều học liệu](specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md), [Groq dự phòng](specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md). Markdown ghi phần bổ sung; bản Word là bản nền đối chiếu.

- `reports/` chỉ giữ hai bản tóm tắt hiện tại. [reports/history](reports/history/README.md) giữ báo cáo đầy đủ và các đợt thử cũ.
- `evidence/` giữ dữ liệu đo, test và ảnh theo từng đợt. Chỉ mở khi cần kiểm tra một kết luận trong báo cáo.
- [archive](archive/README.md) giữ bản sao tài liệu cũ; không dùng làm hướng dẫn chạy hiện tại.

Không xóa báo cáo hoặc bằng chứng cũ trong lần tinh gọn này.
