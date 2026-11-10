# Bắt đầu đọc tài liệu đồ án

**Nếu chỉ có 10 phút, hãy đọc trang này và [báo cáo trạng thái](reports/REPORT_DONG_BO.md).** Bạn chưa cần mở toàn bộ tệp trong `Document/`.

## Đồ án đang làm gì?

Giảng viên tải đề cương, bài giảng hoặc giáo trình lên hệ thống. Backend chia học liệu thành các đoạn, lập chỉ mục và truy xuất đoạn phù hợp để model sinh **câu hỏi mới**. Provider mặc định là Gemini, Groq là tuyến dự phòng tùy chọn; cấu hình máy thử chọn Kiro qua 9Router cho generation và Gemini cho embedding. Xem [tiến độ tối ưu sinh đề mới nhất](reports/GENERATION_SPEED_QUALITY_PROGRESS_20261110.md) và [kết quả chất lượng nhiều học liệu trước đó](reports/MULTI_DOCUMENT_GENERATION_REPORT_20261105.md). Hệ thống không lấy câu từ ngân hàng câu hỏi có sẵn.

Giảng viên chọn một hoặc nhiều học liệu READY của mình, số câu, mức Bloom, dạng câu và cách ra đề. `BALANCED` phù hợp môn có vận dụng hoặc bài tập; `THEORY` phù hợp môn thiên về khái niệm, sự kiện và lập luận. Job mới không sinh câu điền khuyết. Giảng viên kiểm tra câu, đáp án và chứng cứ rồi mới duyệt. File PDF/DOCX xuất ra là **bản đề thi cho thí sinh**, không kèm đáp án hoặc trích dẫn.

## Tôi nên đọc gì tiếp?

| Mục đích | Đọc theo thứ tự |
| --- | --- |
| Hiểu hệ thống ở mức tổng quan | [Ranh giới và kiến trúc](explanation/system-boundaries-and-architecture.md) → [RAG, Bloom và soát xét](explanation/rag-bloom-and-review.md) |
| Chạy và thử hệ thống | [README chạy BE/FE](../README.md) → [một đề đầu tiên](tutorials/first-exam-on-paper.md) → [checklist test tay](how-to/manual-test.md) |
| Đối chiếu yêu cầu chính thức | [Đề cương gốc](specifications/De_Cuong/De_cuong_do_an_v1_Nguyen_Minh_Thanh.docx) → [SRS v1.4](specifications/SRS.md) → [các thay đổi mới](#các-thay-đổi-sau-bản-srs-gốc) |
| Xem đã làm đến đâu | [Báo cáo đồng bộ](reports/REPORT_DONG_BO.md) → [tiến độ tối ưu ngày 10/11](reports/GENERATION_SPEED_QUALITY_PROGRESS_20261110.md) → [benchmark](reports/BENCHMARK_REPORT.md) |
| Tra cứu khi code | [API](reference/api-contract.md), [dữ liệu](reference/data-model.md), [cấu hình](reference/configuration.md), [hợp đồng câu hỏi](reference/question-contract.md) |

## Các thay đổi sau bản SRS gốc

SRS v1.4 và kiến trúc v1.3 là bản nền đã chốt. Khi đọc chúng, áp dụng thêm bốn bổ sung sau theo thứ tự thời gian:

1. [Groq làm model sinh dự phòng](specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md).
2. [Đề thi không được sử dụng tài liệu](specifications/changes/CLOSED_BOOK_EXAM_20261026.md).
3. [Cách ra đề theo môn và bỏ điền khuyết](specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md).
4. [Một đề từ nhiều học liệu và chính sách đoạn giảng giải](specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md).

Các bổ sung chưa được gộp vào bản Word [SRS](specifications/SRS_v1.4_Dong_Bo.docx) và [kiến trúc](specifications/SYSTEM_ARCHITECTURE_v1.3_Dong_Bo.docx). Đừng hiểu câu chữ cũ trong Word là trạng thái triển khai mới nhất.

## Những thư mục còn lại dùng khi nào?

- `how-to/`: thao tác cụ thể như [chuẩn bị demo](how-to/prepare-ai-demo.md), [lập chỉ mục](how-to/index-a-document.md), [chạy job](how-to/run-generation-job.md), [soát câu hỏi](how-to/validate-generated-questions.md).
- `specifications/`: yêu cầu, [kiến trúc chi tiết](specifications/SYSTEM_ARCHITECTURE.md) và [ma trận truy vết](specifications/TRACEABILITY.md).
- `planning/`: [kế hoạch triển khai](planning/IMPLEMENTATION_PLAN.md) và [kế hoạch tối ưu sinh đề](planning/GENERATION_SPEED_QUALITY_PLAN_20261109.md); dùng để xem việc dự kiến, không dùng làm bằng chứng đã hoàn thành.
- `reports/`: kết quả từng đợt thử. Chỉ mở báo cáo cũ khi cần truy nguyên lỗi hoặc số liệu.
- `evidence/`: dữ liệu thô, JUnit và ảnh/test fixture. Không cần đọc theo thứ tự.
- `archive/`: [tài liệu cũ](archive/README.md), chỉ để đối chiếu lịch sử.

**Phân biệt bốn trạng thái:** đã chốt đặc tả, đã code, đã test, đã đạt benchmark. Một trạng thái không tự chứng minh trạng thái tiếp theo.
