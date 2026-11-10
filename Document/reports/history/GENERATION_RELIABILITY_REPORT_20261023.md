# Kiểm tra độ ổn định sinh đề — 23/10/2026

Đối tượng: người triển khai và hội đồng cần đối chiếu lỗi, bản sửa và bằng chứng kiểm thử. Đây là báo cáo kết quả kỹ thuật trên học liệu QA tổng hợp.

Lỗi làm mất cả nhóm câu đã được khắc phục. Bản cuối chạy ba job qua API thật, mỗi job lưu đủ 20 câu qua kiểm tra cấu trúc, nguồn nguyên văn và trùng lặp. Tuy nhiên, soát xét mẫu vẫn phát hiện nguồn được chọn không hỗ trợ nội dung câu và nhãn Bloom chưa phù hợp. Chưa đạt nghiệm thu chất lượng sư phạm hoặc mục tiêu thời gian dưới 30 giây.

## Nguyên nhân và thay đổi

| Vấn đề tái hiện | Bằng chứng trước sửa | Thay đổi đã kiểm tra |
| --- | --- | --- |
| Một câu sai cấu trúc làm mất cả batch | Job baseline 20 câu: câu điền khuyết thiếu hoặc thừa `___` làm Pydantic từ chối toàn bộ nhóm 5 câu | Xác minh từng câu, giữ câu đã đạt và chỉ sửa các slot chưa đạt. Không sửa lại bốn câu tốt chỉ vì một câu lỗi. |
| Model trả một câu cho nhóm năm slot | Hai batch baseline chỉ trả một câu; không có lượt bổ sung đúng slot | Hướng dẫn số lượng rõ, tương quan bằng `slot_index`, một lượt sửa trong batch và tối đa một lượt sinh bổ sung cho slot còn thiếu. |
| Không kiểm chứng câu có đúng slot được giao | Ca hồi quy cho thấy TRUE_FALSE có thể được chấp nhận thay slot MCQ | Kiểm tra `question_type`, năng lực và Bloom của từng `slot_index`; không dùng câu sai slot để bù số lượng. |
| Trích dẫn bị chép khác nguồn, model đếm sai ký tự | Đợt API v1 có `INVALID_EVIDENCE` dù các câu khác trong batch đạt | Model chọn `evidence_id` trong danh mục nguồn. Backend giải mã thành quote/UUID/offset nguyên văn rồi vẫn kiểm tra chuỗi nghiêm ngặt. Mã không tồn tại bị từ chối. |
| Câu tập trung vào cùng ý và gọi embedding lại nhiều lần | Đợt v1 vẫn có câu trùng; test ghi nhận vector cũ bị gọi lại | Gợi ý chủ điểm nguồn khác nhau cho các slot; gửi stem cũ chỉ để tránh trùng; cache vector trong từng job. Giữ nguyên ngưỡng cosine 0,85. |
| Lỗi embedding có thể bị bỏ qua | Test cho thấy lỗi API embedding không phát sinh lỗi kiểm trùng | Khi không xác minh được trùng ngữ nghĩa, không chấp nhận câu ở lượt đó; lưu `DUPLICATE_CHECK_FAILED`. |
| Nhầm quota phút với quota ngày | Test 429 `RESOURCE_EXHAUSTED` theo phút bị coi là hết quota ngày | Phân biệt tín hiệu quota ngày; 429 tạm thời áp dụng backoff và thời gian chờ provider. Nếu quota hết lúc sửa batch, giữ câu đã đạt trước đó. |

`slot_index` và `evidence_id` là dữ liệu điều phối nội bộ. API chi tiết đề vẫn trả `chunk_id`, `evidence_quote`, `evidence_start`, `evidence_end`; giao diện và hợp đồng xuất đề không đổi. Không bổ sung bảng dữ liệu hoặc dùng ngân hàng câu hỏi.

## Tất cả các lượt thử thật ngày 23/10

Các cấu hình được báo riêng. Không gộp phép đo trực tiếp trong service với phép đo HTTP thành một chỉ số p95.

| Đợt | Học liệu / giao thức | Số job | Số câu qua kiểm tra kỹ thuật | Trạng thái | Thời gian quan sát |
| --- | --- | ---: | --- | --- | --- |
| Baseline v0 | Học liệu cũ 1.005 ký tự, 1 chunk; gọi pipeline trực tiếp | 1 | 2/20 | PARTIAL_FAILED | 26,52 s |
| v1 trên nguồn cũ | Cùng học liệu cũ; pipeline trực tiếp | 1 | 15/20 | PARTIAL_FAILED; còn câu trùng | 88,22 s |
| v1 API | Học liệu tổng hợp 12.279 byte, 6 chunk | 3 | 18/20; 18/20; 19/20 | 3 PARTIAL_FAILED | 40,21; 40,16; 42,93 s |
| v2 API | Cùng học liệu 6 chunk; mã chứng cứ và phân bố chủ điểm | 3 | 20/20; 20/20; 20/20 | 3 SUCCEEDED | 33,68; 33,68; 34,13 s |
| v3 API, bản cuối | Cùng học liệu; bổ sung hướng dẫn Bloom theo tình huống | 3 | 20/20; 20/20; 20/20 | 3 SUCCEEDED | 33,75; 33,79; 33,84 s |

Tổng cộng 11 job thật trong đợt sửa này. Cả lượt partial và các bản trung gian đều được giữ trong [thư mục bằng chứng](../../evidence/generation-reliability-20261023). Kết quả 1/20 ngày 22/10 được giữ trong báo cáo và JSON lịch sử; không bị thay thế bằng kết quả mới.

Bản cuối dùng `gemini-3.5-flash-lite` và `gemini-embedding-001` 768 chiều, qua Gemini Developer API Free Tier. Chủ dự án xác nhận không bật Billing. Không chuyển model hoặc API trả phí. Adapter thực dùng REST qua `httpx` 0.28.1; `google-genai` 2.32.0 có cài nhưng không phải adapter thực thi. Máy đo: Windows 11, Ryzen 5 5600H, RAM 23,4 GiB, Radeon RX 5500M; một backend, một client tuần tự, database QA riêng.

## Kết quả bản cuối

- Ba job đều lưu 20 câu: 5 MCQ, 5 TRUE_FALSE, 5 FILL_BLANK, 5 ESSAY; năng lực trung bình/khá/giỏi là 8/8/4.
- 73 trích dẫn của tổng 60 câu đều thuộc tài liệu và khớp đúng substring tại offset đã lưu. Đây là kiểm chứng chuỗi nguồn.
- Job thứ hai có một câu lỗi schema ở lượt đầu; một lượt repair đã phục hồi slot đó và giữ các câu tốt. Số lượt generation là 4, 5, 4; số repair là 0, 1, 0.
- Export khi DRAFT trả 409. Sau thao tác duyệt bằng tài khoản QA, PDF/DOCX đều trả 200 và có chữ ký tệp hợp lệ. Thao tác REVIEWED trong bài thử là kiểm tra luồng quyền, không phải giảng viên phê duyệt chất lượng nội dung.
- Edge hiển thị 20 thẻ câu hỏi, 20 mục chứng cứ và nút tải hai định dạng. [Bằng chứng UI](../../evidence/generation-reliability-20261023/browser-v3.json).
- Toàn bộ backend đạt 51/51 test, không lỗi/skip; [JUnit](../../evidence/generation-reliability-20261023/pytest-51.xml). 11 ca mới kiểm tra các lỗi tái hiện và nhánh bổ sung.

Các tệp mẫu để kiểm tra luồng xuất: [PDF 20 câu](../../evidence/generation-reliability-20261023/sample-20-questions.pdf), [DOCX 20 câu](../../evidence/generation-reliability-20261023/sample-20-questions.docx). Đây là đề QA, chưa được giảng viên thẩm định.

## Chưa đạt và rủi ro còn mở

| Điều kiện nghiệm thu | Kết quả |
| --- | --- |
| Sinh đủ số lượng với cấu hình QA 20 câu | Đạt kỹ thuật ở ba job bản cuối; chưa suy rộng cho mọi học liệu |
| NFR1.2 p95 < 30 s | Không đạt trên ba mẫu bản cuối: p50 33,79 s, p90 33,83 s, p95 33,83 s; chưa đủ tối thiểu 30 job |
| Nguồn thực sự hỗ trợ nội dung/đáp án | Chưa đạt đánh giá mẫu: câu 16 và 20 của đề mẫu cuối chọn trích dẫn không hỗ trợ nội dung được hỏi |
| Bloom phản ánh tư duy thực tế | Chưa đạt đánh giá mẫu: câu 10 là mệnh đề nhớ lại nhưng gán Analyze; câu 19 điền lại định nghĩa nhưng gán Evaluate |
| Chất lượng theo rubric giảng viên | Chưa có phiếu chấm; không công bố tỷ lệ 95%/90%/85% như kết quả |
| Benchmark toàn PHASE 7 | Chưa đo 50 trang, chưa đủ 30 job đa môn và nhãn chuẩn cho context precision/recall |

[Quan sát nội dung cụ thể](../../evidence/generation-reliability-20261023/manual-observations.json) là kiểm tra của agent trên một đề QA, không thay cho rubric giảng viên. Cơ chế mã nguồn chỉ giải quyết tính nguyên văn/vị trí; lựa chọn căn cứ phù hợp và mức Bloom vẫn có thể sai. Một model trả JSON hợp schema vẫn cần kiểm tra ngữ nghĩa theo [hướng dẫn structured output của Google](https://ai.google.dev/gemini-api/docs/structured-output).

## Tệp triển khai

- [`backend/app/services/llm_generator.py`](../../../backend/app/services/llm_generator.py): kiểm tra từng câu/slot, sửa phần thiếu, danh mục chứng cứ và gợi ý chủ điểm/Bloom.
- [`backend/app/services/job_runner.py`](../../../backend/app/services/job_runner.py): một lượt bổ sung, checkpoint sau từng batch, bộ đếm theo slot và lưu điểm truy xuất thực tế.
- [`backend/app/services/verifier.py`](../../../backend/app/services/verifier.py): cache embedding theo job và báo lỗi kiểm trùng.
- [`backend/app/schemas/question.py`](../../../backend/app/schemas/question.py): trường tương quan slot nội bộ.
- [`backend/tests/test_generation_reliability.py`](../../../backend/tests/test_generation_reliability.py): ca hồi quy; [`học liệu QA`](../../../backend/tests/fixtures/software_engineering_lesson_vi.txt) chỉ chứa kiến thức, không chứa câu hỏi có sẵn.

Không dùng Git hoặc xóa dữ liệu/tài liệu cũ trong đợt sửa. Các dịch vụ thử nghiệm dùng database `do_an_tn_test`; pytest dùng database riêng `do_an_tn_phase7_tests`.
