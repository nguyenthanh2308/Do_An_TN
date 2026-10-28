# Đối chiếu SRS và kiến trúc đã chốt triển khai

Ngày đồng bộ nội bộ: 16/10/2026; cập nhật bản Markdown ngày 22/10/2026. Hai bản đã được giảng viên hướng dẫn chốt để triển khai; chưa có kết quả triển khai hoặc benchmark hoàn tất.

| Nội dung | [SRS v1.4](SRS.md) | [Kiến trúc v1.3](SYSTEM_ARCHITECTURE.md) |
| --- | --- | --- |
| Giảng viên đại học/cao đẳng; đa cấp học là hướng phát triển | Mục 1, 9.1 | Mục 1, 8.2 |
| Chỉ sinh câu hỏi mới từ học liệu; không dùng ngân hàng câu hỏi | REQ-SCP-01 | Mục 1.2, 5 |
| Giữ chunking và nguồn trích dẫn; không yêu cầu tối thiểu 3 chunks | REQ-RAG-01/06/07, REQ-IDX-01 | Mục 3, 4.1–4.2 |
| Truy xuất rộng từ đầu theo chủ đề trên toàn tài liệu được chọn | REQ-RAG-03..06 | Mục 4.2 |
| Model cấu hình và kiểm tra hạn mức Free Tier thực tế | REQ-GEM-01..04 | Mục 2.3, 4.4 |
| `BackgroundTasks`, một tiến trình và tối đa một job sinh đề | REQ-JOB-01/02 | Mục 2, 4.4 |
| Sau restart báo job bị gián đoạn; giảng viên chủ động thử lại | REQ-JOB-06 | Mục 3.4, 4.4 |
| DRAFT/REVIEWED; giảng viên kiểm chứng câu hỏi và căn cứ | F4/F5, REQ-GEN-01..04 | Mục 4.3, 6 |
| Chỉ xuất bản đề thi PDF/DOCX đã REVIEWED; đáp án xem nội bộ | F5, UC05, REQ-GEN-04 | Mục 4.3, 6.1 |
| Đề thi không tài liệu: câu hỏi tự đủ dữ kiện, nguồn chỉ cho giảng viên | [Bổ sung 26/10/2026](changes/CLOSED_BOOK_EXAM_20261026.md), REQ-CB-01..06 | Prompt → Pydantic → duyệt → xuất; chưa gộp Word baseline |
| Admin cấp/đặt lại tài khoản giảng viên; không tự đăng ký | F6, UC07/08 | Mục 3.1 users, 6.1 |
| Mục tiêu hiệu năng chỉ là mục tiêu thực nghiệm; tải lớn thuộc hướng phát triển | NFR1..NFR5, REQ-EVAL-01..04 | Mục 4.6, 7 |

[Đề cương gốc](De_Cuong/De_cuong_do_an_v1_Nguyen_Minh_Thanh.docx) xác định phạm vi đề tài. Báo cáo tổng quan học thuật lưu trong hồ sơ gốc là tài liệu tham khảo và chưa được hiệu chỉnh toàn bộ ở lần đồng bộ này. Khi tài liệu cũ nêu quota, model hoặc cơ chế job khác, dùng hợp đồng của SRS v1.4 và kiến trúc v1.3 trong thư mục này (đã được giảng viên hướng dẫn chốt để triển khai). Ma trận này không thay thế cho kết quả kiểm thử và nghiệm thu thực tế.
