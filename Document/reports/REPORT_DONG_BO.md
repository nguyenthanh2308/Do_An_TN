# Trạng thái đồ án

Cập nhật 11/12/2026. **Chưa nghiệm thu hoàn tất**. Mẫu cuối 15 câu đạt 15/15; mẫu 20 câu chỉ đạt **19/20, PARTIAL_FAILED**, thiếu một Khá. Hai đề có lần lượt 3/4 câu gắn nhãn Giỏi; còn lỗi suy luận/Bloom qua soát tay và chưa đạt mục tiêu thời gian.

## Phân biệt đặc tả, code, test và benchmark

| Yêu cầu | Đã chốt yêu cầu | Đã code | Bằng chứng test | Kết luận / rủi ro |
| --- | --- | --- | --- | --- |
| FAST có câu Giỏi, giảm Bloom vừa phải | 50% Trung bình / 30% Khá / 20% Giỏi; STANDARD tùy chọn | Schema, worker và UI thống nhất ma trận | 15: 8/4/3; đề yêu cầu 20 lưu 10/5/4 thay vì 10/6/4 | 15 đạt số lượng/phân bố, 20 chưa đủ một Khá; Bloom học thuật chưa đạt nghiệm thu |
| Tạo đủ câu | Giữ mọi gate, thiếu thì sinh bù | Gom wave, salvage JSON kín, sửa từng slot | 15/15 và 19/20, toàn bộ DRAFT | 15 đạt số lượng, 20 chưa đạt; chưa chứng minh ổn định/mọi môn |
| Tối ưu thời gian 15/20 | Không đổi model/gói; giữ kiểm chứng | Claim tối đa 5 câu, hai nhóm đồng thời; quota wake-up, token-fit | 15: 590.210 s/31 lượt; 20: 838.374 s/44 lượt | Không cải thiện trong hai mẫu cuối; NFR1.2 p95 <30 s chưa đạt |
| Suy luận, đáp án, nguồn, Bloom | Không đảo nhân quả/tự thêm ngưỡng; Giỏi cần lập luận/tiêu chí | Hợp đồng suy luận dùng chung, blind review và claim giữ bật | Đọc đủ 34 câu đã lưu, 49/49 quote khớp, nguồn/owner đúng | Còn lộ đáp án phân loại, suy luận mạnh hơn nguồn, Bloom chưa chắc; chưa đạt học thuật |
| Đáp án khớp lời giải sau đảo | Giữ ý nghĩa chữ và thứ tự phương án | Guard chữ/số thứ tự, kiểm tra khóa mâu thuẫn | Hồi quy offline và đề thật; từng câu trong quality JSON | Đã code/test, không bảo đảm mọi cách diễn đạt; DRAFT cũ giữ nguyên |
| Hủy/lỗi trong review song song | Không nhận câu chưa kiểm chứng; không chạy nhóm mới sau lỗi dừng | Chặn stop chung, thu hồi task, telemetry không đếm trùng | Mock lỗi 401, valid peer, cancellation, overlap tối đa 2; nằm trong 441 test | Đạt các ca được mô phỏng; không gọi là đủ AC toàn hệ thống |
| Nghiệm thu toàn hệ thống | [SRS](../specifications/SRS.md), [kiến trúc](../specifications/SYSTEM_ARCHITECTURE.md), [truy vết](../specifications/TRACEABILITY.md) | Có tài khoản, upload/index, nhiều nguồn, sinh/soát/duyệt/xuất | Phiên này kiểm thử API-worker-DB-provider, không UI E2E | Chưa đo lại đủ AC, index/retrieval/CRUD và chấm độc lập |

[Hồi quy cuối](../evidence/reasoning-20261211/offline-verification-final.json): 441 passed, 24 subtests; khóa giả, không fixture dọn DB. TypeScript đã đạt với UI 50/30/20; chưa build lại production trên bản cuối. 5/10 câu có số đo v3 cùng ma trận nhưng hash/ngân sách khác, chưa thử lại trên v6.

## Việc cần giải quyết tiếp

1. Chặn các biến thể lộ nhãn đáp án và kết luận vượt nguồn; tách kiến thức định nghĩa khỏi yêu cầu đánh giá thật. Kiểm chứng cùng model vẫn để lọt lỗi.
2. Giảng viên chấm đáp án/Bloom/phương án nhiễu theo rubric và gold labels. Không suy độ đúng từ HTTP 200, SUCCEEDED hoặc quote đúng.
3. Đo lặp cùng điều kiện sau khi giảm ứng viên sai; phân biệt độ trễ provider, retry và pacing. Không tự tăng billing hoặc đổi tuyến model.
4. Chạy lại toàn UI E2E và đối chiếu AC/NFR; các chỉ tiêu học thuật và p95 20 câu <30 s vẫn mở.

## Đọc tiếp

- [Hướng dẫn chạy BE/FE](../../README.md) · [luồng job và FAST](../how-to/run-generation-job.md).
- [Benchmark hiện tại](BENCHMARK_REPORT.md): thời gian, lỗi, chất lượng, môi trường và evidence.
- [Lịch sử](history/README.md). Không xóa tài liệu hay dữ liệu cũ.
