# Kiểm tra lại và tối ưu chất lượng câu hỏi — 04/11/2026

## Phạm vi

Kiểm tra đề 5 câu MCQ mức `gioi` đã sinh từ **Triết học Mác–Lênin: Chương 2**, sau đó thử adapter generation với `kr/claude-sonnet-4.5` qua 9Router trên chính tài liệu đó và trên học liệu QA giả lập có nội dung giảng giải. Các probe gọi trực tiếp backend generation, không tạo hoặc sửa đề trong database ứng dụng. Không dùng ngân hàng câu hỏi có sẵn.

## Phát hiện từ đề đã tạo

Job `305a4f83-f6d7-40e1-81b3-94bc59db1c78` từng báo `SUCCEEDED` 5/5. Trích dẫn đều thuộc Chương 2 và khớp vị trí ký tự, nhưng **5/5 câu không đạt khi đọc thủ công theo mục tiêu đề thi mức giỏi**: các câu chủ yếu dựa trên một chunk; nhiều câu dựng tình huống viết giáo trình/luận văn thay vì kiểm tra triết học; có cặp hỏi gần trùng nhau, câu tiết lộ kết luận trong stem, và câu suy diễn vượt quá đoạn nguồn. `SUCCEEDED` ở đây chỉ phản ánh bộ kiểm tra kỹ thuật tại thời điểm sinh, không phải giảng viên đã duyệt.

Chương 2 có 6 chunk đã lập chỉ mục, nhưng phần được phép sinh câu trước mục câu hỏi ôn tập chỉ khoảng 3.530/15.069 ký tự và phần lớn là đề mục, mục tiêu học tập hoặc gạch đầu dòng. Quy tắc loại vùng chứa câu hỏi ôn tập vẫn được giữ để hệ thống không lấy câu từ ngân hàng có sẵn. Vì vậy không thể cam kết tạo đủ 5 câu `gioi`, càng không thể suy ra khả năng tạo 20 câu `gioi` từ học liệu này.

## Thay đổi đã triển khai

| Vấn đề | Cách xử lý |
| --- | --- |
| Các slot dồn vào một chunk | Phân bố `focus_evidence` trên các chunk có mệnh đề kiến thức; gửi rõ câu nguồn ưu tiên trong từng slot. Cho phép câu trích một mệnh đề hỗ trợ khác **trong cùng chunk**; vẫn từ chối câu chỉ mượn nguồn của slot khác. |
| Đề mục/mục tiêu học tập được coi là kiến thức | Sàng lọc nguồn ưu tiên là mệnh đề, loại cả câu mô tả học liệu giả lập, chặn câu hỏi về tên hoặc mục đích biên soạn chính tài liệu; câu Bloom cao không được dựa vào dàn ý thuần túy. |
| Câu gắn Bloom cao nhưng chỉ nhận biết | Chặn đáp án đã lộ trong stem, tình huống học thuật giả tạo, thiếu tiêu chí Evaluate và các cách hỏi gần trùng trên cùng nguồn. |
| Hai phương án có thể cùng đúng; nguồn dẫn thừa | Chặn MCQ có hai lựa chọn cùng nhãn đề xuất A/B; kiểm tra từng trích dẫn ở câu Bloom cao, không chỉ kiểm tra tập trích dẫn gộp. Kiểm tra từ vựng này chưa chứng minh suy luận đúng. |
| Đáp án đúng dồn vào A | Khi lưu đề, phân bố ngẫu nhiên vị trí đáp án đúng A–D theo các slot MCQ; nếu đủ 20 MCQ thì mỗi vị trí xuất hiện 5 lần. Bản nháp sinh thiếu câu không được bảo đảm cân bằng tuyệt đối. |
| JSON hợp lệ nhưng không có câu đạt | Trả `NO_VALID_QUESTIONS`, phân biệt với `INVALID_GENERATION_JSON` khi provider thực sự không trả JSON câu hỏi hợp lệ. |

Tệp triển khai: `backend/app/services/llm_generator.py`, `question_quality.py`, `generation_fallback.py`, `job_runner.py`. Kiểm thử hồi quy mới trong `backend/tests/test_question_distribution_quality.py`.

## Bằng chứng kiểm thử

| Phép thử | Kết quả quan sát | Đánh giá |
| --- | --- | --- |
| Pytest backend cuối cùng, khóa Groq/9Router giả trong test | **114 passed, 1 skipped, 13 subtests passed**, 34,91 giây | Đạt kiểm tra hồi quy; không chứng minh chất lượng sư phạm. |
| Chương 2, 5 MCQ `gioi`, probe trước các chốt chất lượng cuối | Model trả 5 câu/3 HTTP 200; bộ lọc nội bộ giữ 1; đọc thủ công không chấp nhận câu nào | Không đạt chất lượng. [Dữ liệu](../../evidence/question-quality-20261104-live.json). |
| Chương 2, 5 MCQ `gioi`, sau khi siết chốt chất lượng | Model trả **0/5 câu đạt**/3 HTTP 200; các lượt trả không đủ cấu trúc hoặc câu tiết lộ đáp án | Không đạt số lượng; hệ thống cần báo thiếu câu. [Dữ liệu](../../evidence/question-quality-20261104-final-live.json). |
| Học liệu QA giả lập, probe đầu tiên | 3/3 qua kiểm tra cũ, nhưng 1 câu hỏi mục đích tài liệu, 1 câu mức Evaluate quá hiển nhiên; cả 3 đáp án đúng ở vị trí đầu | Không đạt chất lượng thủ công. [Dữ liệu](../../evidence/question-quality-20261104-fixture-live.json). |
| Học liệu QA giả lập, sau kiểm tra metadata | 2/3 qua bộ lọc; đọc thủ công phát hiện câu Evaluate có hai phương án cùng hướng tới đề xuất B và câu Apply dẫn thêm câu nguồn không cần thiết | Không đạt; hai lỗi này dẫn tới chốt kiểm tra tiếp theo. [Dữ liệu](../../evidence/question-quality-20261104-final-fixture-live.json). |
| Học liệu QA giả lập, sau chốt phương án và từng trích dẫn | 0/3 qua bộ lọc; mã `NO_VALID_QUESTIONS` sau 2 HTTP 200 | Không đạt số lượng, chứng tỏ chốt chặn đang làm giảm tỷ lệ câu nhận. [Dữ liệu](../../evidence/question-quality-20261104-final2-fixture-live.json). |
| Học liệu QA giả lập, sau làm rõ nguồn theo slot và cho phép cùng chunk | **1/3 câu Apply** qua bộ lọc/2 HTTP 200; đọc thủ công: tình huống khóa ngoại, đáp án và nguồn chính phù hợp. Slot Remember bị bỏ; slot Evaluate không đạt tiêu chí hoặc lộ đáp án. | Một câu dùng được để giảng viên xem xét, **chưa đạt mục tiêu 3/3**. [Dữ liệu](../../evidence/question-quality-20261104-final3-fixture-live.json). |
| Học liệu QA giả lập, sau loại metadata khỏi nguồn ưu tiên | **1/3 câu Remember** qua bộ lọc/2 HTTP 200; câu hỏi về ba thành phần của yêu cầu kiểm thử khớp nguồn, đáp án đúng và phương án nhiễu cùng chủ đề. Slot Apply bị loại vì độ khớp từ vựng thấp; slot Evaluate lặp hai lựa chọn cùng nhãn. | **Kết quả cuối cùng vẫn chưa đạt 3/3**. [Dữ liệu](../../evidence/question-quality-20261104-final4-fixture-live.json). |

Các lượt probe dùng mẫu rất nhỏ và model có tính ngẫu nhiên; không tính đây là benchmark tỷ lệ thành công hay chứng nhận Bloom. Tệp bằng chứng không chứa API key. Đáp án trong JSON probe vẫn theo thứ tự model trả; việc phân bố A–D diễn ra lúc job lưu vào PostgreSQL, đã có kiểm thử hàm và bộ test job hiện có.

## Kết luận và rủi ro còn mở

- **Tính đúng nguồn:** Các trích dẫn được kiểm tra ID/chunk và offset; kiểm tra từng câu nguồn mới chỉ là heuristic từ vựng. Câu có nguồn hợp lệ vẫn có thể suy luận sai. Giảng viên phải soát đáp án và mức Bloom trước khi `REVIEWED`.
- **Độ phủ:** Với học liệu Chương 2 hiện tại, không đủ căn cứ để yêu cầu toàn bộ câu mức `gioi`. Hệ thống phải chấp nhận `PARTIAL_FAILED`/`FAILED` và giải thích số câu còn thiếu; không nới bộ lọc để ép đủ số câu.
- **Khả năng tạo nhiều câu:** Chưa có phép thử FE → BE → RAG → lưu đề → duyệt → xuất cho bộ 20 câu sau các thay đổi này. Chưa đạt benchmark thời gian, tỷ lệ câu dùng được hoặc chất lượng đa môn. Cần học liệu giảng giải đầy đủ và bộ mẫu do giảng viên chấm để đo tiếp.
- **Đáp án nhiễu và Bloom:** Chốt kiểm tra có thể bắt lỗi rõ ràng nhưng không phân biệt hoàn toàn hai phương án đúng về ngữ nghĩa hoặc đánh giá thật sự ở mức `Evaluate`. Cần giảng viên đọc từng câu, kể cả khi job `SUCCEEDED`.
