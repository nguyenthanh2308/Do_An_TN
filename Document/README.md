# Tài liệu đồ án tốt nghiệp

Hệ thống hỗ trợ giảng viên đại học/cao đẳng sinh **câu hỏi mới** từ học liệu đã tải lên; không dùng ngân hàng câu hỏi có sẵn. SRS v1.4 và kiến trúc v1.3 đã được giảng viên hướng dẫn chốt làm căn cứ triển khai. Trạng thái mã nguồn, kiểm thử và benchmark được theo dõi riêng, không suy ra từ trạng thái phê duyệt đặc tả.

## Chọn tài liệu theo việc cần làm

| Nhu cầu | Mục | Bắt đầu từ |
| --- | --- | --- |
| Học quy trình qua ví dụ | `tutorials/` | [Mô phỏng một đề thi có nguồn](tutorials/first-exam-on-paper.md) |
| Thực hiện một việc kỹ thuật | `how-to/` | [Lập chỉ mục](how-to/index-a-document.md), [job và quota](how-to/run-generation-job.md), [kiểm chứng](how-to/validate-generated-questions.md) |
| Tra hợp đồng và trạng thái | `reference/` | [API](reference/api-contract.md), [dữ liệu](reference/data-model.md), [cấu hình](reference/configuration.md), [đầu ra LLM](reference/question-contract.md) |
| Hiểu thiết kế và giới hạn | `explanation/` | [Ranh giới hệ thống](explanation/system-boundaries-and-architecture.md), [RAG và Bloom](explanation/rag-bloom-and-review.md) |

## Nguồn chuẩn và kết quả triển khai

- [Generation dự phòng Groq, 23/10](GROQ_FALLBACK_REPORT_20261023.md): fallback thật đạt 20/20 trong 247,91 s, Gemini primary đạt 20/20 trong 27,57 s ở một mẫu; chất lượng nguồn/Bloom Groq còn lỗi. [Chuẩn bị demo và quota](how-to/prepare-ai-demo.md) có ảnh quota project/organization ngày 23/10 và script preflight không in secret.
- [Addendum Groq Free Plan](CHANGE_REQUEST_GROQ_FALLBACK_20261023.md) là yêu cầu thay đổi mới của chủ dự án cho generation. Không suy ra GVHD đã phê duyệt lại hoặc benchmark đã đạt; Word baseline chưa gộp addendum.

- [SRS v1.4](SRS.md) là nguồn chuẩn yêu cầu; [bản Word](SRS_v1.4_Dong_Bo.docx).
- [Kiến trúc v1.3](SYSTEM_ARCHITECTURE.md) là nguồn chuẩn phương án kỹ thuật; [bản Word](SYSTEM_ARCHITECTURE_v1.3_Dong_Bo.docx).
- [Kế hoạch 7 phase](IMPLEMENTATION_PLAN.md) và [ma trận truy vết](TRACEABILITY.md) nối yêu cầu với công việc.
- [Báo cáo đối chiếu PHASE 7](REPORT_DONG_BO.md) phân biệt đặc tả, code, test và các AC còn mở.
- [Thử nghiệm OS.pdf 185 trang](OS_PDF_TEST_REPORT_20261023.md): sau sửa, index 180 chunk mất 7 phút 23 giây; ba job thật đều đủ 20 câu. Đã sửa PDF mất dấu, kiểm tra Edge và build; backend đạt 63/63. Nguồn/Bloom vẫn còn lỗi qua soát xét mẫu.
- [Báo cáo độ ổn định 23/10](GENERATION_RELIABILITY_REPORT_20261023.md): bản cuối đã sinh đủ 20 câu kỹ thuật trong ba job QA; soát xét mẫu vẫn phát hiện lỗi nguồn/Bloom.
- [Báo cáo benchmark](BENCHMARK_REPORT.md) ghi số đo thô và điều kiện đo. Với OS.pdf, generation p95 quan sát 42,82 giây trên 3 mẫu vượt mục tiêu 30 giây; chưa đủ điều kiện nghiệm thu NFR/chất lượng. Số đo cũ giữ riêng theo cấu hình.
- [Đề cương gốc](De_Cuong/De_cuong_do_an_v1_Nguyen_Minh_Thanh.docx) xác định phạm vi đề tài.

Khi trang dẫn xuất khác SRS/kiến trúc, dùng hai nguồn chuẩn để sửa trang dẫn xuất; không coi trang dẫn xuất là phê duyệt mới. Bộ tài liệu cũ được giữ tại `../Document_backup_20261017`. Không dùng ngưỡng tối thiểu ba chunks hoặc quota của model khác cho bản hiện hành.
