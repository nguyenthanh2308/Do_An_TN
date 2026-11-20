# Trạng thái triển khai và nghiệm thu

| Trạng thái | Hiện tại |
| --- | --- |
| Đặc tả | Hệ thống sinh câu hỏi mới từ học liệu đã chọn. Giảng viên duyệt đề trước khi xuất PDF/DOCX. [SRS](../specifications/SRS.md) |
| Triển khai | Chọn nhiều học liệu, kiểm chứng đáp án/Bloom/lời giải và giữ đề DRAFT. Cấu hình đo dùng APIVN `deepseek-v4.1-flash` cho sinh/soát xét, Gemini cho embedding. Bộ lọc nguồn v6 loại đáp án HS trong dòng bảng DOCX và mục tiêu bài học. Tuyến APIVN có thêm tối đa hai vòng cứu slot còn thiếu, dừng khi hai vòng cứu liên tiếp không tiến triển và báo số câu thiếu theo mức năng lực. Với **một học liệu**, bộ chọn nguồn câu Khá ưu tiên quy tắc có điều kiện/kết quả cụ thể và chuyển sang chunk khác khi câu trước dùng cùng chunk không đạt. Sau phép đo 15 câu, thay đổi chọn nguồn này đã được thu hẹp, chưa đo model thật lại ở chế độ nhiều học liệu. |
| Kiểm thử | Backend sau bản sửa cuối đạt **467 passed, 1 skipped, 13 subtests passed**. Lượt model thật mới trên hai giáo án Tuần 9–10 đạt **10/10**; trên bài giảng Pháp luật đạt **15/15** và **20/20**, với 24/24 và 34/34 trích dẫn khớp chính xác chunk. Các lượt thử trước chỉ đạt một phần vẫn được giữ trong [benchmark](BENCHMARK_REPORT.md) để thấy biến thiên theo nguồn và cấu hình. [Số đo mới](GENERATION_COMPLETENESS_20261119.md) chưa chứng minh tỷ lệ thành công trên mọi đề. |
| Nghiệm thu | **Đạt số lượng ở ba lượt thử mới, chưa chứng minh độ đúng học thuật hoặc sự ổn định.** Soát tay đề 20 câu còn một câu thiếu mốc hiệu lực văn bản và một câu lộ loại vi phạm trong phần dẫn. Đề 15/20 câu mất 14–18 phút, chủ yếu chờ quota API. Giảng viên phải kiểm tra đáp án, nguồn và Bloom; mọi đề QA giữ DRAFT. [Chi tiết](GENERATION_COMPLETENESS_20261119.md) |

Đọc [audit RAG mới nhất](RAG_QUALITY_AUDIT_20261110.md) để xem lỗi đã sửa và phần còn mở. Xem [bản đối chiếu đầy đủ theo các mốc cũ](history/STATUS_SNAPSHOT_20261110.md) khi cần truy lại AC hoặc bằng chứng.
