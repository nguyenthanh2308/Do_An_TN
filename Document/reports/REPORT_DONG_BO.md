# Trạng thái đồ án

Cập nhật 10/12/2026. **Dự án chưa nghiệm thu hoàn tất**: đã tạo đủ đề ở một số lượt thử, nhưng độ đúng học thuật và tốc độ ổn định còn chưa đạt.

## Đã làm được

Hệ thống có FastAPI, Next.js và PostgreSQL; quản lý tài khoản, tải học liệu, lập chỉ mục, chọn nhiều tài liệu và tạo đề. Giảng viên xem câu hỏi, đáp án, nguồn, duyệt DRAFT → REVIEWED rồi xuất PDF/DOCX. Đặc tả gốc và các thay đổi được giữ trong [SRS](../specifications/SRS.md), [kiến trúc](../specifications/SYSTEM_ARCHITECTURE.md) và [yêu cầu bổ sung](../specifications/changes).

## Đặc tả, triển khai và kiểm chứng

| Yêu cầu | Đã chốt đặc tả | Đã code | Đã test | Đạt benchmark/nghiệm thu? |
| --- | --- | --- | --- | --- |
| Sinh câu mới theo ma trận từ các học liệu đã chọn | Có | Có; giữ owner, packet nguồn, offsets và kiểm tra trùng | Hồi quy chọn lọc 383 test +24 subtest; có các job model thật | Chưa bảo đảm đủ câu/đúng trên mọi nguồn |
| Giảm sinh lại khi câu Khá sai Bloom | Giữ nguyên kiểm chứng đáp án/nguồn/Bloom | Giữ tối đa hai draft nội bộ/slot, sửa đích một lần rồi quay lại chọn nguồn | Test hủy, foreign evidence, budget; một job thật dùng đúng một repair call | Đạt wiring; chưa chứng minh câu sửa luôn đúng học thuật |
| Giảm thời gian, giữ ngân sách API | Chung 4 RPM/30k TPM; concurrency 1–3 | Local dùng 3, code/mẫu vẫn mặc định 2 | Cùng nguồn: 5/5, 446,542 s/19 lượt → 5/5, 272,849 s/14 lượt | Lượt sau nhanh hơn 38,90%; n=1/cấu hình, câu đầu xuất hiện muộn hơn |
| Câu hỏi tự chứa dữ kiện, đáp án được nguồn chứng minh, Bloom đúng | Có | Gate tự động vẫn bật | Soát tay hai đề 5 câu phát hiện suy luận vượt nguồn, dẫn nguồn mơ hồ và Evaluate đáng nghi | **Chưa đạt học thuật**; đề QA giữ DRAFT |
| Đủ đề 10/15/20 câu và tốc độ ổn định trên bản cuối | Giữ mục tiêu đã chốt | Luồng dùng chung | Chưa benchmark lại các cỡ này trên bản cuối | **Chưa xác nhận**, chưa có p50/p90/p95 đại diện |
| Toàn bộ AC của hệ thống | Theo [ma trận truy vết](../specifications/TRACEABILITY.md) | Có các chức năng đã ghi nhận | Các phép thử nằm ở nhiều phiên bản, không thay cho nghiệm thu bản hiện tại | **Chưa hoàn tất nghiệm thu** |

Bộ 383 test là hồi quy offline chọn lọc, dùng khóa giả; không tuyên bố đã chạy lại toàn integration suite. BE/FE đã được dừng theo yêu cầu người dùng sau lượt đo để tự khởi động lại.

## Việc cần ưu tiên

1. Chặn kết luận vượt nguồn và tình huống thiếu dữ kiện quyết định; xử lý câu còn dẫn tới tài liệu không in trên đề.
2. Kiểm tra lại Bloom, câu lộ kết luận và ví dụ bị lặp. Giảng viên chấm câu hỏi trước khi duyệt.
3. Đo lại 10/15/20 câu trên nguồn đủ phong phú, giữ cả mẫu lỗi; đo thời gian thấy câu đầu và tổng thời gian.
4. Đối chiếu đủ AC/NFR trên bản cuối. Không suy ra nghiệm thu từ HTTP 200 hoặc trạng thái SUCCEEDED.

## Đọc tiếp khi cần

- [Chạy BE/FE](../../README.md) và [test tay](../how-to/manual-test.md).
- [Benchmark hiện tại](BENCHMARK_REPORT.md): số liệu, môi trường và giới hạn.
- [Lịch sử kiểm thử](history/README.md): báo cáo đầy đủ và các mốc cũ.
- [Snapshot trạng thái trước khi tinh gọn](history/STATUS_SNAPSHOT_20261210.md): giữ nguyên nội dung, chỉ cập nhật đường dẫn.
