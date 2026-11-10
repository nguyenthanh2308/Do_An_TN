# Kiểm thử toàn bộ luồng giao diện yêu cầu 20 câu — 04/11/2026

**Kết quả: giao diện đi qua được luồng tài khoản → upload → sinh đề → soát nguồn → duyệt QA → tải tệp. Mục tiêu tạo đủ 20 câu không đạt: job kết thúc `PARTIAL_FAILED`, giữ 13 câu, thiếu 7 câu, sau 486,32 giây (8 phút 6 giây). Nội dung cũng chưa đạt để dùng thi thật.**

## Mẫu thử và môi trường

- Ngày giờ Asia/Saigon: job từ **14:48:36 đến 14:56:39 ngày 04/11/2026**. Thời gian đo qua browser có thêm độ trễ polling; 486,32 giây tính từ nhấn tạo tới browser nhận terminal.
- Chromium 151.0.7922.34, Playwright **1.64.1**, browser headless thật chạy frontend Next.js tại `http://localhost:3000`; FastAPI tại `http://localhost:8000/api/v1`. Không mock response generation, embedding hoặc UI API.
- Windows 11; AMD Ryzen 5 5600H, 12 logical processors, RAM 23,39 GiB; Python 3.13.15, httpx 0.28.1, ChromaDB 1.5.9. Adapter generation là REST qua httpx.
- Model ID được gateway/checkpoint ghi nhận: `kr/claude-sonnet-4.5`; embedding `gemini-embedding-001`. Dùng cấu hình provider hiện có, không bật trả phí. Ngân sách nội bộ 9Router: 4 RPM, 30.000 TPM; đây là cấu hình pacing của ứng dụng, không phải quota tài khoản được nhà cung cấp xác nhận.
- Tạo admin QA mới để bootstrap; **admin cấp teacher qua giao diện**, teacher đổi mật khẩu qua giao diện. Mật khẩu ngẫu nhiên chỉ giữ trong bộ nhớ; không ghi trace/HAR hoặc Authorization header.
- Upload toàn bộ `backend/tests/fixtures/software_engineering_lesson_vi.txt`: học liệu kiến thức kỹ thuật phần mềm, không chứa ngân hàng câu hỏi. Upload → READY **5,61 giây**, 6 chunk, cấu hình 800 token/chunk và overlap 150 token. Cache embedding có sẵn được giữ; không gọi đây là cold start.
- Gửi **20 MCQ, BALANCED, Bloom 40/40/20**, tương ứng 8 trung bình, 8 khá, 4 giỏi. Đây không phải phép thử trên PDF dài hoặc các DOCX Triết học.

Job: `d0a9f0f1-f4cb-4538-84ee-eb1cf84c4817`; document: `83a4e028-cfc9-4e87-8e3c-2b3b93cce078`; exam: `f71a0a02-9384-481e-bbeb-e7f64a9533ad`.

## Đối chiếu luồng đã chạy

| Yêu cầu / bước | Bằng chứng test | Đạt / chưa đạt | File liên quan / giới hạn |
| --- | --- | --- | --- |
| Admin đăng nhập, cấp teacher; đổi mật khẩu lần đầu | Các check `admin_created_teacher`, `mandatory_password_gate`, `changed_password`, `teacher_admin_menu_hidden` đều true; không có tự đăng ký | Đạt mẫu này | [result.json](../../evidence/ui20-20261104T074824Z/result.json); không reset tài khoản người dùng |
| Upload → index → READY | Tệp mới được nhận HTTP 202, UI READY sau 5,61 s, SQL có 6 chunk | Đạt mẫu TXT này | [Ảnh READY](../../evidence/ui20-20261104T074824Z/01-document-ready.png); không đo lại PDF 200 trang |
| Cấu hình 20 MCQ, tổng tỷ lệ phải 100%, Idempotency-Key | Thử tổng 105% khóa nút; trả 100% gửi request đúng 20/40/40/20 và có header | Đạt | [Ảnh cấu hình](../../evidence/ui20-20261104T074824Z/02-configure-20.png), `submitted_config` trong result |
| Poll, refresh và terminal | Reload cùng tab khôi phục đúng job; UI kết thúc ở 100%, `PARTIAL_FAILED`, số đếm 20 = 13 + 7; không có page error hoặc HTTP lỗi frontend API trong lượt chạy | Đạt theo dõi và bảo toàn kết quả; phản hồi giai đoạn còn yếu | [Ảnh terminal](../../evidence/ui20-20261104T074824Z/03-job-terminal.png), mốc tiến độ trong result |
| Sinh đủ 20 câu theo ma trận | Chỉ 13 câu được lưu: trung bình 8/8, khá 5/8, giỏi 0/4 | **Chưa đạt** | [exam.json](../../evidence/ui20-20261104T074824Z/exam.json), [metrics.json](../../evidence/ui20-20261104T074824Z/metrics.json) |
| Cấu trúc MCQ và liên kết nguồn | 13 thẻ; mỗi câu 4 phương án, 1 cờ đúng; mọi chunk thuộc document đã chọn và quote khớp `[start:end]`; mở được cả 13 panel nguồn | Đạt kỹ thuật | Không chứng minh đáp án duy nhất về ngữ nghĩa hoặc Bloom đúng |
| Đề thi không dùng học liệu | Bộ lọc cấu trúc không phát hiện vi phạm; đọc thủ công vẫn thấy câu thiếu quy ước hoặc nhắc “cơ chế đã mô tả” không xác định rõ | **Chưa đạt nội dung hoàn toàn** | [Soát từng câu](../../evidence/ui20-20261104T074824Z/manual-review.md) |
| DRAFT khóa xuất, duyệt QA mở hai nút tải | DRAFT không hiện nút tải; REVIEWED QA tải được cả hai file | Đạt chức năng | Chỉ duyệt tạm bản QA để thử xuất, không xác nhận đạt học thuật |
| Tệp đề PDF/DOCX | PDF hợp lệ 3 trang; DOCX mở được bằng parser; cả hai đủ **13 câu đã lưu**, đánh số 1–13 đúng thứ tự, đầy đủ stem và A–D; không có lời giải hoặc heading đáp án/nguồn; DOCX không có markup highlight đáp án | Đạt cho bản 13 câu; **không phải đề 20 câu** | [export-checks.json](../../evidence/ui20-20261104T074824Z/export-checks.json); PDF đã render và xem cả 3 trang; chưa render Word riêng |
| Chỉnh sửa phần dẫn | Phép thử bổ sung qua browser thay nội dung thật, PUT 200, đọc lại stem khớp, trạng thái DRAFT và nút xuất ẩn | Đạt | [actual-edit-checks.json](../../evidence/ui20-20261104T074824Z/actual-edit-checks.json); đề QA cuối cùng giữ DRAFT |

Lượt chuẩn bị đầu `ui20-20261104T074701Z` dừng do locator của script không tìm đúng select. Chưa tạo job generation ở lượt đó. Đã sửa locator và giữ bằng chứng riêng; không tính đó là lỗi sản phẩm hoặc loại một job sinh đề thất bại khỏi mẫu.

## Vì sao chậm và thiếu câu trong lượt này?

| Số đo | Giá trị |
| --- | ---: |
| Job thực tế | n = 1, `PARTIAL_FAILED` |
| Thời gian browser đến terminal | 486,32 s |
| Khoảng UI giữ 95% | 172,33 s; trong đó valid_count tăng từ 12 lên 13 |
| Generation requests | 13, tất cả HTTP 200, cùng model ID Kiro |
| Tổng request latency được checkpoint đo | 448,238 s |
| Tổng chờ pacing được checkpoint đo | 21,437 s |
| Batch phải sửa | 6 |
| Usage token do gateway trả | 141.246 token |
| Tỷ lệ qua bộ lọc kỹ thuật cuối | 13/20 = 65%; chưa phải tỷ lệ đạt chất lượng sư phạm |
| Slot không đạt | 7/20 = 35%; job kết thúc một phần 1/1 |
| HTTP generation lỗi / 429 / quota hết ngày | 0/13 / 0 / không quan sát thấy |
| p50 / p90 / p95 | Không tính từ một job |

Các counter từ chối chính gồm `LOW_EVIDENCE_STEM_COVERAGE`, `AMBIGUOUS_OPTION_TARGET`, `INVALID_QUESTION_SCHEMA`, `HIGH_BLOOM_ANSWER_RESTATES_STEM` và nguồn không liên quan. Counter đếm cả các lượt sửa lặp lại, không phải số câu riêng biệt. Chi tiết giữ trong `checkpoint.rejection_counts`.

**Chậm ở lượt này chủ yếu nằm trong request model và thử sửa/sinh bù, không có bằng chứng do hết quota Gemini hay Kiro.** UI dùng 95% làm trần của giai đoạn chưa terminal, nên không cho thấy rõ đang chờ provider hay sửa slot nào. Backend đã kết thúc sau khoảng 8 phút, không tái hiện chờ vô hạn 30 phút trong mẫu này. Mục tiêu thời gian 30 giây chưa đạt ở mẫu quan sát; n=1 không đủ nghiệm thu benchmark.

## Đánh giá nội dung và giới hạn

Đã đọc toàn bộ 13 câu cùng đáp án và quote. Câu 1 và 6 đạt cơ bản. Các lỗi đáng chú ý: câu 2 có nhiễu đúng một phần; câu 3 hỏi vai trò PK quá rộng; câu 4 không chỉ rõ quy ước vòng đời; câu 5 và 8 hỏi định nghĩa nhưng gắn Understand; câu 9 suy diễn từ trách nhiệm phê duyệt sang trách nhiệm chất lượng; câu 10–11 phụ thuộc “cơ chế đã mô tả”; câu 11 chưa giải quyết cách ghép phần thiếu thành đề đủ 20; câu 12 mô tả so cosine trực tiếp giữa hai vector khác số chiều; câu 13 có lỗi lặp từ.

Vị trí cờ đúng của 13 câu: A=5, B=3, C=1, D=4. Phân bố dự kiến trên 20 slot không bảo đảm cân bằng khi chỉ một phần slot vượt kiểm tra.

File xuất không có dấu hiệu lỗi font hoặc cắt chữ khi xem 3 trang PDF, nhưng tiêu đề lấy giờ UTC 07:48 trong khi UI hiển thị giờ địa phương 14:48. Thời lượng 60 phút trên bản xuất là giá trị mặc định của exporter, không phải người dùng chọn trong lượt thử này.

Không thay thế kết quả lịch sử, không xóa tài khoản/tài liệu/đề cũ. Các đối tượng QA mới được giữ lại; credential QA đã được thay ngẫu nhiên cho phép thử chỉnh sửa bổ sung. Quét các tệp evidence dạng văn bản không thấy giá trị các key/JWT secret đã cấu hình. Báo cáo ghi kết quả kiểm thử trước bước commit/push theo yêu cầu riêng của chủ dự án.

**Đặc tả đã chốt; luồng đã code; lượt UI thật này đã test. Mục tiêu đủ 20 câu, chất lượng nội dung/Bloom và benchmark vẫn chưa đạt.** Một học liệu QA kỹ thuật phần mềm chưa chứng minh chất lượng trên môn học thực tế hoặc nhiều người đồng thời. Các ca 429 giả lập, hủy, restart, sai owner, file scan/index hỏng không nằm trong lượt browser này.
