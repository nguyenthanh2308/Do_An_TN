# Tối ưu sinh đề và kiểm thử 5 → 10 → 15 → 20 câu — 04/11/2026

**Vòng xác nhận cuối đạt đủ 5/5, 10/10, 15/15 và 20/20 câu qua kiểm tra tự động. Đề 20 câu kết thúc sau 322,981 giây, không treo ở 95%. Tuy nhiên, soát nội dung vẫn phát hiện đáp án/tình huống và nhãn Bloom cần sửa; tất cả đề QA giữ DRAFT, chưa đạt nghiệm thu học thuật hoặc benchmark.**

## Kết quả vòng cuối

Chạy tuần tự qua Chromium thật với frontend Next.js và backend FastAPI đang hoạt động. Một tài khoản teacher QA mới, một học liệu được upload qua UI rồi dùng chung cho cả bốn lượt; generation và embedding dùng dịch vụ thật, không mock.

| Yêu cầu | Số câu qua tự động | Ma trận thực tế TB / Khá / Giỏi | Trạng thái | Thời gian browser đến terminal | Generation calls / repair batch |
| --- | ---: | --- | --- | ---: | ---: |
| 5 MCQ | 5/5 | 2 / 2 / 1 | SUCCEEDED | **34,624 s** | 1 / 0 |
| 10 MCQ | 10/10 | 4 / 4 / 2 | SUCCEEDED | **135,773 s** — 2 phút 16 giây | 6 / 3 |
| 15 MCQ | 15/15 | 6 / 6 / 3 | SUCCEEDED | **209,882 s** — 3 phút 30 giây | 8 / 4 |
| 20 MCQ | 20/20 | 8 / 8 / 4 | SUCCEEDED | **322,981 s** — 5 phút 23 giây | 12 / 6 |

Thời gian tính cả retrieval, kiểm tra trùng, chờ pacing, model/repair/sinh bù và độ trễ polling 3 giây. Số batch sửa không phải số câu sai riêng biệt. Bốn cấu hình khác nhau, mỗi cấu hình **n=1** ở vòng cuối; không gộp chúng để tính p50/p90/p95 hoặc tuyên bố tỷ lệ thành công dài hạn.

[Kết quả browser/checkpoint](../../evidence/generation-ladder-20261104T091734Z-4fe06f/result.json), [đối chiếu database](../../evidence/generation-ladder-20261104T091734Z-4fe06f/postcheck.json), [tổng hợp](../../evidence/generation-ladder-20261104T091734Z-4fe06f/summary.json), [dấu mã đã chạy](../../evidence/generation-ladder-20261104T091734Z-4fe06f/loaded-code-sha256.json).

## Đã sửa những gì?

### 1. Lỗi chốt thứ tự có thể làm job kẹt 95%

Khi chỉ một số slot được lưu, backend phải đóng khoảng trống số câu. Cách cũ gán trực tiếp `order_index=1..N`; SQLAlchemy có thể flush theo UUID, khiến cập nhật 3→2 chạy trước 2→1 và vi phạm `uq_questions_exam_order`. Exception thoát worker trong khi checkpoint vẫn RUNNING.

Đã tái hiện bằng integration test: một job thật trên database test chỉ giữ slot 2 và 3, ép UUID đảo thứ tự flush. Bản cũ phát sinh `IntegrityError`. Bản sửa chuyển các vị trí qua vùng số dương tạm, flush, rồi đánh lại 1..N trong cùng giao dịch với terminal status. Một guard ngoài worker còn ghi trạng thái lỗi bằng session mới, đếm lại các câu đã commit và trả `GENERATION_INTERNAL_ERROR` khi có lỗi bất ngờ. Nếu database không thể ghi thì vẫn cần cơ chế phục hồi startup; không thể bảo đảm ghi terminal khi database hoàn toàn mất kết nối.

Test có cả ca cố tình gây RuntimeError lúc chốt: hai câu vẫn được giữ, đề DRAFT, job PARTIAL_FAILED, bộ đếm đúng. [Test hồi quy](../../../backend/tests/test_job_finalization.py), [triển khai](../../../backend/app/services/job_runner.py).

### 2. Giảm phần model phải sinh và sửa

- Batch Kiro mặc định **5 câu**, không tăng RPM/TPM budget.
- MCQ qua 9Router dùng JSON nội bộ gọn: bốn string phương án và `correct_index` 0–3. Backend tự điền type/ability từ slot tin cậy và dựng `answer_text`/cờ đúng, sau đó vẫn chạy đầy đủ Pydantic, Bloom, nguồn và trùng lặp. Chỉ số âm, bool, sai kiểu, vượt giới hạn hoặc sai slot bị loại. API frontend không thay đổi.
- Lượt sửa khi còn tối đa hai slot có thể trả hai câu ứng viên/slot, tối đa bốn ứng viên. Chỉ giữ một câu qua kiểm tra cho mỗi slot. Không thêm số vòng gọi, không lấy câu từ đề cũ hoặc ngân hàng câu hỏi.
- Câu nguồn chỉ gửi một lần trong catalog; slot dùng evidence ID. Schema được chọn theo dạng câu. Diagnostic schema có slot và lý do cụ thể, không raw input/auth header, để model sửa đúng chỗ.

[Adapter](../../../backend/app/services/generation_fallback.py), [test transport](../../../backend/tests/test_generation_wire.py), [test ứng viên](../../../backend/tests/test_generation_alternatives.py), [hợp đồng chuẩn hóa](../../reference/question-contract.md).

### 3. Căn cứ và prompt theo mức tư duy

Planner ưu tiên gói quy tắc–điều kiện–hệ quả cho Khá/Giỏi, giữ các quote cùng đoạn văn; câu Giỏi không bị ép vào một chunk chỉ có định nghĩa. Đây là gợi ý chọn căn cứ, không kết luận học liệu đủ/thiếu kiến thức từ số chunk. Định nghĩa “Yêu cầu chức năng…” không còn bị nhận nhầm là chỉ dẫn học tập.

Đã bỏ yêu cầu mâu thuẫn đặt hai đề xuất A/B trong stem nhưng cấm lặp A/B ở bốn lựa chọn. Evaluate đặt tình huống/tiêu chí trong stem, các giải pháp ở options. Bộ lọc độ khớp từ vựng cho phép tình huống mới khi có nhiều từ neo và đáp án bám nguồn mạnh; ca lệch nguồn vẫn bị từ chối. Các phép lọc này vẫn là heuristic, chưa chứng minh đúng ngữ nghĩa.

[Planner/validator](../../../backend/app/services/llm_generator.py), [kiểm tra chất lượng](../../../backend/app/services/question_quality.py), [test tối ưu](../../../backend/tests/test_generation_optimization.py).

## Bằng chứng kiểm thử kỹ thuật

| Yêu cầu / phép thử | Bằng chứng | Kết quả | Giới hạn |
| --- | --- | --- | --- |
| Hồi quy backend | **143 passed, 1 skipped, 13 subtests passed**, 39,79 s | Đạt bộ ca hiện có | [regression.json](../../evidence/generation-ladder-20261104T091734Z-4fe06f/regression.json); generation Kiro/Groq dùng khóa giả trong pytest |
| Login, upload, READY | UI upload học liệu QA TXT 12.279 byte; 6 chunk; READY sau 6,117 s | Đạt mẫu này | Có giữ embedding cache, không phải cold start/PDF 200 trang |
| Cấu hình và submit | Cả bốn request đúng số câu, 40/40/20, MCQ, BALANCED, document đã chọn và có Idempotency-Key | Đạt | Không đổi tỷ lệ để dễ đạt số lượng |
| Poll/refresh/terminal | Mỗi lượt refresh vẫn khôi phục đúng job; 4/4 có completed_at, SUCCEEDED; không page/API/console error | Đạt | NFR thời gian vẫn chưa đạt |
| Số câu và thứ tự | SQL đếm 5/10/15/20; order_index liên tục; bộ đếm thất bại cuối đều 0 | Đạt kỹ thuật | Không chứng minh câu đúng về chuyên môn |
| Source linkage | **50 câu, 68 quote** thuộc đúng tài liệu đã chọn và khớp chunk offset | Đạt kỹ thuật | Quote đúng chuỗi chưa chứng minh suy luận đáp án đúng |
| MCQ/ma trận/trùng stem | Mỗi câu 4 phương án, 1 cờ đúng; ma trận đúng; không trùng stem chuẩn hóa | Đạt tự động | Một cờ đúng không chứng minh chỉ có một đáp án đúng về ngữ nghĩa |
| Review/export gate | Cả 4 đề DRAFT, nút xuất ẩn | Đạt | Không duyệt/xuất các đề chưa đạt nội dung; luồng tải file đã đo riêng trong [bài UI trước](UI_20_QUESTIONS_REPORT_20261104.md) |
| Model/quota quan sát | 27 generation requests đều HTTP 200; 0 lỗi quota quan sát; 11 request repair dùng hai ứng viên | Đạt khả dụng trong lượt này | Không phải xác minh hạn mức/số dư tài khoản theo ngày |

Usage generation do gateway trả: **234.472 token** cho cả bốn job. Model ID ghi nhận toàn bộ là `kr/claude-sonnet-4.5`; embedding là `gemini-embedding-001`, 768 chiều. Không tính embedding vào 27 request generation. Không thay key, Billing hoặc chuyển API trả phí.

Một bài rollback migration được bỏ qua theo gate an toàn yêu cầu database QA được đánh dấu disposable và trống; không coi rollback migration là đã kiểm lại trong đợt này.

## Mọi vòng đo đều được giữ

| Vòng | 5 câu | 10 câu | 15 câu | 20 câu |
| --- | --- | --- | --- | --- |
| Tối ưu planner/prompt lần đầu | 4/5; 77,819 s | 10/10; 169,695 s | 13/15; 253,399 s | 17 câu đã lưu nhưng RUNNING không đóng; harness timeout/hủy chờ tới 841,093 s |
| JSON gọn + sửa finalization | 5/5; 31,491 s | 10/10; 111,193 s | 14/15; 197,290 s | 17/20; 344,689 s, PARTIAL_FAILED kết thúc đúng |
| Thêm lựa chọn ứng viên có giới hạn — vòng cuối | 5/5; 34,624 s | 10/10; 135,773 s | 15/15; 209,882 s | 20/20; 322,981 s |

[So sánh thô](../../evidence/generation-ladder-20261104T091734Z-4fe06f/comparison.json). Vòng đầu dừng ở RUNNING đã gửi cancel; chỉ khởi động lại sau khi xác minh không có job khác. Startup chuyển job QA đó sang CANCELLED và giữ 17 câu: [trước phục hồi](../../evidence/generation-ladder-20261104T083225Z-8c462e/recovery-before.json), [sau phục hồi](../../evidence/generation-ladder-20261104T083225Z-8c462e/recovery-after.json). Đây không phải mẫu generation thành công hoặc số đo hoàn thành bình thường.

Mẫu UI 20 câu trước đợt tối ưu là 13/20 trong 486,32 s. Vòng cuối giữ nhiều câu hơn và kết thúc sớm hơn trong cùng fixture/profile, nhưng không phải mọi cấu hình đều nhanh hơn ở mọi lần chạy: lượt 10 của vòng giữa nhanh hơn vòng cuối. Model có tính ngẫu nhiên, cache được giữ, mỗi cỡ mẫu một job/phiên bản; không suy ra mức cải thiện phổ quát.

## Chất lượng nội dung vẫn chưa đạt

Đã đọc toàn bộ 50 câu của vòng cuối cùng đáp án và quote, lưu nhận xét riêng: [5 câu](../../evidence/generation-ladder-20261104T091734Z-4fe06f/per-5/manual-review.json), [10 câu](../../evidence/generation-ladder-20261104T091734Z-4fe06f/per-10/manual-review.json), [15 câu](../../evidence/generation-ladder-20261104T091734Z-4fe06f/per-15/manual-review.json), [20 câu: 1–10](../../evidence/generation-ladder-20261104T091734Z-4fe06f/per-20/manual-review-first-half.json), [20 câu: 11–20](../../evidence/generation-ladder-20261104T091734Z-4fe06f/per-20/manual-review-second-half.json). Đây là soát kỹ thuật nội dung, chưa phải rubric/gold labels đã được giảng viên hướng dẫn duyệt.

Các lỗi cụ thể của đề 20 mới:

| Câu | Lỗi cần sửa trước khi dùng |
| --- | --- |
| 10 | Stem vừa nói cùng key/user/payload được xử lý lại và tạo thêm 10 câu, vừa coi bộ đếm 20/30 là đúng. Điều này mâu thuẫn với idempotency và không xác định các slot mới hay trùng; đáp án không giải quyết mâu thuẫn. |
| 16 | Nguồn phân chia vai trò nhưng không xếp thứ tự “trách nhiệm chính”; đáp án quy ưu tiên trách nhiệm cho giảng viên chưa được căn cứ chứng minh. |
| 18 | Phép tính context budget bỏ dự trữ đầu ra trong khi chính quote yêu cầu có phần đó; có nguy cơ chọn context đầy cửa sổ. |
| 20 | Tình huống đòi xử lý cả tác vụ đang chờ, nhưng phương án đúng chỉ lọc tài liệu khỏi tác vụ mới; chưa đáp ứng đầy đủ điều kiện đề bài. |

Các lượt nhỏ cũng còn câu hỏi lifecycle không nêu quy ước hệ thống, nhiễu đúng một phần, hoặc gắn Understand/Analyze/Evaluate cho việc nhớ/áp dụng trực tiếp quy tắc. Vì vậy **50 câu qua kiểm tra tự động không phải 50 câu đã đạt chất lượng học thuật**. Mọi đề giữ DRAFT, chưa được phê duyệt cho thi thật. UI hiện chỉ sửa phần dẫn; sửa phương án/đáp án/Bloom sai vẫn là hạn chế cần xử lý trong các bước tiếp theo.

## Trạng thái và rủi ro còn mở

- **Đặc tả:** giữ số câu và ma trận, không bổ sung ngân hàng câu hỏi, không thay yêu cầu thi không tài liệu; không nhận câu Trung bình thay cho slot Giỏi để bù đủ số lượng.
- **Đã code và test:** sửa finalization, guard worker, transport gọn, source packet, batch 5 và lựa chọn ứng viên; hồi quy 143 test; bốn lượt browser cuối đều đủ số câu và kết thúc.
- **Benchmark:** chưa đạt mục tiêu 30 giây ở các mẫu cuối; n=1/cỡ đề chưa đủ đánh giá p50/p90/p95 hay độ ổn định. Chưa đo nhiều người đồng thời/PDF dài trên bản này.
- **Chất lượng:** chưa nghiệm thu; cần giảng viên kiểm tra tính đúng, tính duy nhất đáp án và Bloom. Bộ lọc có thể loại nhầm hoặc để lọt câu suy diễn sai. Không có kiểm tra từ vựng/schema nào thay thế việc soát này.
- **UI tiến trình:** vẫn có thể giữ 95% trong lúc sửa/sinh bù; lỗi worker đã được chặn nhưng UI chưa cho biết rõ đang chờ quota/model hay sửa slot nào.
- **Phạm vi thử:** học liệu QA kỹ thuật phần mềm, một teacher mới, một backend process, model qua 9Router; không chứng minh mọi môn học/model có chất lượng tương tự.

Môi trường: Windows 11, Ryzen 5 5600H, RAM 23,39 GiB; Python 3.13.15/httpx 0.28.1, ChromaDB 1.5.9; Chromium 151.0.7922.34/Playwright 1.64.1. Pacing nội bộ Kiro giữ 4 RPM/30.000 TPM; đây là cấu hình ứng dụng, không phải quota tài khoản nhà cung cấp đã xác minh. Không xóa tài liệu/đề cũ. Báo cáo ghi kết quả kiểm thử trước bước commit/push theo yêu cầu riêng của chủ dự án.
