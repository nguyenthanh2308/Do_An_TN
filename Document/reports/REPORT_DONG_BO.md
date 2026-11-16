# Trạng thái triển khai và nghiệm thu

| Trạng thái | Hiện tại |
| --- | --- |
| Đặc tả | Hệ thống sinh câu hỏi mới từ học liệu đã chọn. Giảng viên duyệt đề trước khi xuất PDF/DOCX. [SRS](../specifications/SRS.md) |
| Triển khai | Chọn nhiều học liệu, kiểm chứng đáp án/Bloom/lời giải và giữ đề DRAFT. Cấu hình đang đo dùng APIVN `deepseek-v4.1-flash` cho sinh/soát xét, Gemini cho embedding. Đã sửa bộ chọn nguồn đa tài liệu, bỏ mục tham khảo/đề mục rời và đối chiếu frame theo đúng packet đã gửi. |
| Kiểm thử | Backend đạt 446 test, 1 bỏ qua và 13 subtests (100% green). |
| Nghiệm thu | **Đạt mốc 10/10 câu thật đúng ma trận** (job `70d8e7c4`, 4 Trung bình / 4 Khá / 2 Giỏi, thời gian 498,52 s, trạng thái SUCCEEDED). Đã giải quyết dứt điểm rò rỉ siêu dữ liệu mục lục/tham khảo, loại bỏ điểm nghẽn đơn ứng viên trên APIVN, và bảo đảm phân tán chunk độc lập tránh trùng lặp nội dung. Đề thi lưu DRAFT chờ giảng viên nghiệm thu chuyên môn. [Benchmark](BENCHMARK_REPORT.md) |

Đọc [audit RAG mới nhất](RAG_QUALITY_AUDIT_20261110.md) để xem lỗi đã sửa và phần còn mở. Xem [bản đối chiếu đầy đủ theo các mốc cũ](history/STATUS_SNAPSHOT_20261110.md) khi cần truy lại AC hoặc bằng chứng.
