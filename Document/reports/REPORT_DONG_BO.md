# Trạng thái triển khai và nghiệm thu

| Trạng thái | Hiện tại |
| --- | --- |
| Đặc tả | Hệ thống sinh câu hỏi mới từ học liệu đã chọn. Giảng viên duyệt đề trước khi xuất PDF/DOCX. [SRS](../specifications/SRS.md) |
| Triển khai | Chọn nhiều học liệu, kiểm chứng đáp án độc lập, kiểm tra nguồn và kiểm chứng lời giải theo cấu hình. Nếu còn thiếu 1–2 câu sau lượt sinh bù thường, backend thử thêm từng slot. Cấu hình máy thử dùng Gemini cho sinh câu và embedding. |
| Kiểm thử | Backend đạt 431 test, 1 bỏ qua và 13 subtests. Bộ hồi quy dùng provider giả lập cho các ca kiểm chứng và sinh bù. |
| Nghiệm thu | Chưa xác nhận tạo đủ 10 câu với Gemini thật sau thay đổi mới. Chưa có p95 cho đề 20 câu hoặc đánh giá chuyên môn đủ mẫu. [Benchmark](BENCHMARK_REPORT.md) |

Đọc [audit RAG mới nhất](RAG_QUALITY_AUDIT_20261110.md) để xem lỗi đã sửa và phần còn mở. Xem [bản đối chiếu đầy đủ theo các mốc cũ](history/STATUS_SNAPSHOT_20261110.md) khi cần truy lại AC hoặc bằng chứng.
