# Báo cáo đối chiếu SRS — kiến trúc — triển khai (23/10/2026)

## Trạng thái theo bằng chứng

| Lớp | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Đã chốt đặc tả | Có | SRS v1.4, kiến trúc v1.3 và kế hoạch đã được giảng viên hướng dẫn chốt |
| Đã code | Backend/Frontend và bản sửa độ ổn định sinh đề đã có | Kiểm tra từng câu/slot, bảo toàn câu tốt, một lượt bổ sung, mã chứng cứ, cache embedding theo job |
| Đã test | 51/51 backend; ba job bản cuối qua API thật đều đủ 20 câu; Edge mở đề và chứng cứ | [Báo cáo sửa lỗi](GENERATION_RELIABILITY_REPORT_20261023.md), [JUnit](evidence/generation-reliability-20261023/pytest-51.xml) |
| Đã đạt benchmark | Chưa | Generation p95 quan sát 33,83 s > 30 s; n=3 chưa đủ 30 job; thiếu bài đo 50 trang |
| Đã đạt chất lượng nội dung/Bloom | Chưa | Soát xét mẫu còn nguồn không hỗ trợ đáp án và nhãn Bloom chưa phù hợp; chưa có rubric giảng viên |

Không tuyên bố đồ án hoàn thiện hoặc toàn bộ PHASE 7 đã đạt. Bản báo cáo trước cập nhật được giữ tại [evidence](evidence/generation-reliability-20261023/sync-report-before-20261023.md).

## Thay đổi sau lỗi sinh 20 câu

Baseline ngày 23/10 tái hiện chỉ 2/20 câu: một câu điền khuyết sai làm mất cả batch; các batch khác có thể chỉ trả một câu. Bản sửa giữ các câu hợp lệ, kiểm tra tương quan slot và sinh bổ sung đúng phần còn thiếu. Model chọn mã đoạn trích; backend lấy quote/offset nguyên văn rồi kiểm tra nghiêm ngặt. API chi tiết đề vẫn giữ cấu trúc nguồn đã chốt.

Tài liệu cũ một chunk tăng lên 15/20 sau sửa bước đầu; không ép đủ câu bằng cách bỏ kiểm tra trùng. Học liệu QA mới 6 chunk có ba lượt v1 18/18/19 câu, ba lượt v2 20/20/20 và ba lượt bản cuối v3 20/20/20. Tất cả lượt thử được giữ riêng theo phiên bản. Xem [số đo và giới hạn](BENCHMARK_REPORT.md).

## Đối chiếu AC và bằng chứng

| Yêu cầu/ticket | Bằng chứng test | Đạt/chưa đạt | File liên quan, rủi ro còn mở |
| --- | --- | --- | --- |
| P7-T1 AC1 — suite tự động, báo nhánh chưa phủ | 51/51 mặc định ngày 23/10; 40/40 đảo module ở bản trước ngày 22/10 | Một phần | [tests](../backend/tests/); chưa kiểm tra toàn bộ 51 test theo mọi thứ tự hoặc mọi nhánh UI |
| P7-T1 AC2 — rubric giảng viên cho đáp án/Bloom | Agent đọc đề QA và ghi các lỗi nguồn/Bloom; chưa có phiếu giảng viên | Chưa đạt | [Quan sát](evidence/generation-reliability-20261023/manual-observations.json); đúng chuỗi nguồn không chứng minh đúng ngữ nghĩa |
| P7-T2 AC1/AC2 — phân vị, mẫu số, lỗi, không chọn lọc | Báo đủ 11 lượt thật đợt sửa, gồm các lượt partial; ba mẫu bản cuối p95 33,83 s | Một phần | [BENCHMARK_REPORT](BENCHMARK_REPORT.md); chưa đủ 30 job, 50 trang, nhiều môn |
| Sinh đề theo slot và nguồn RAG | Ba job bản cuối: 20/20 câu, 5 mỗi loại, năng lực 8/8/4; 73 nguồn khớp chuỗi | Đạt kỹ thuật trên QA | [raw v3](evidence/generation-reliability-20261023/rich-v3-3.json); nguồn hỗ trợ đáp án/Bloom thực tế chưa đạt |
| Bảo toàn batch, slot thiếu, quota, kiểm trùng | 11 test mới: một câu sai không mất câu tốt; sửa slot thiếu; không nhận sai dạng; quota lúc repair vẫn giữ câu; cache; lỗi kiểm trùng không bị bỏ qua | Đạt trong regression | [test_generation_reliability](../backend/tests/test_generation_reliability.py); quota 429 vẫn là mô phỏng, chưa thử chạm quota ngày thật |
| Admin cấp tài khoản, đổi mật khẩu, owner, idempotency | Test cũ tiếp tục đạt trong bộ 51; E2E ngày 22/10 đã chạy luồng cấp tài khoản | Đạt trong các ca đã thử | [auth](../backend/tests/test_auth_and_rbac.py), [owner](../backend/tests/test_owner_isolation.py); chưa triển khai mạng/HTTPS |
| Một chunk, scan, index lỗi, không context, restart/hủy, nguồn xóa mềm | Các test tương ứng tiếp tục đạt trong bộ 51 | Đạt trong test | Hủy ngay khi provider đang chờ và UI soft-delete chưa có E2E riêng |
| DRAFT/REVIEWED và PDF/DOCX bản đề | Mỗi job bản cuối: DRAFT export 409; thao tác REVIEWED bằng tài khoản QA; tải hai định dạng 200 | Đạt luồng kỹ thuật | [đề mẫu QA](evidence/generation-reliability-20261023/sample-20-questions.pdf); REVIEWED trong bài test không phải giảng viên thẩm định nội dung |
| Frontend hiển thị đề nhiều câu | Edge: 20 thẻ câu, 20 mục nguồn; mở nguồn; có nút PDF/DOCX | Đạt ca xem đề | [UI evidence](evidence/generation-reliability-20261023/browser-v3.json); chưa tự động click hết các module |

## Việc còn mở trước nghiệm thu

1. Câu 16/20 của đề mẫu cuối có quote tồn tại nhưng không hỗ trợ nội dung được hỏi. Câu 10/19 có nhãn Bloom chưa phù hợp. Cần đánh giá và sửa nội dung theo rubric giảng viên; không dùng số câu kỹ thuật đạt để tính tỷ lệ đúng nội dung.
2. Mục tiêu sinh 20 câu dưới 30 giây chưa đạt: ba job bản cuối khoảng 33,75–33,84 giây, tính cả polling và retry. Chưa đủ 30 job để nghiệm thu p95.
3. Chưa đo PDF 50 trang, chưa có nhiều học liệu/môn học và gold labels cho context precision/recall. Các số đo CRUD/retrieval cũ chỉ áp dụng cấu hình đã công bố.
4. Hạn mức Free Tier theo ảnh project ngày 22/10; chưa thử dồn tải xác minh 429 thật. Không tự chuyển sang API trả phí.

SRS/kiến trúc và hai bản Word nguồn không bị đổi trong đợt sửa này. Trang [hợp đồng câu hỏi](reference/question-contract.md) giải thích adapter mã chứng cứ và dữ liệu chuẩn hóa; không thay hợp đồng API trả cho frontend. Không dùng Git, không xóa dữ liệu/tài liệu cũ. Test sử dụng các database QA riêng.
