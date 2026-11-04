# Tra cứu hợp đồng câu hỏi do LLM sinh

Đối tượng: người viết prompt, validator và test. JSON Schema nền của một batch nằm tại [kiến trúc v1.3 mục 6.3](../specifications/SYSTEM_ARCHITECTURE.md); [bổ sung ngày 26/10](../specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md) điều chỉnh hợp đồng cho job mới. Trang này nêu các trường và kiểm tra nghiệp vụ đi kèm.

## Cấu trúc batch sau chuẩn hóa

Đầu ra nghiệp vụ là object có `questions`, một array tối đa 50 phần tử. Mỗi phần tử phải có các trường nghiệp vụ sau. Adapter provider còn dùng `slot_index` để tương quan yêu cầu trước khi lưu; API chi tiết đề dùng UUID do backend cấp.

| Trường | Kiểu | Quy tắc |
| --- | --- | --- |
| `question_type` | enum | Job mới: `MCQ`, `TRUE_FALSE`, `ESSAY`; `FILL_BLANK` chỉ còn trong dữ liệu lịch sử |
| `ability_level` | enum | `trung_binh`, `kha`, `gioi` |
| `bloom_level` | enum | `Remember`, `Understand`, `Apply`, `Analyze`, `Evaluate`, `Create` |
| `stem` | string | Không rỗng sau `strip`; đọc độc lập trên đề thi không tài liệu |
| `options` | array | Tối đa 4 object `{text, is_correct}`; số lượng theo loại câu; không nhắc nguồn ngoài đề |
| `answer_text` | string | Không rỗng, nhất quán phương án đúng nếu là MCQ |
| `explanation` | string | Không rỗng |
| `rubric` | array | Các object `{description, points}`; `points > 0` |
| `sources` | array | Ít nhất một `{chunk_id, evidence_quote, evidence_start, evidence_end}` |

`chunk_id` là UUID; quote không rỗng; `evidence_start >= 0`, `evidence_end > evidence_start`. Backend còn phải kiểm tra end không vượt chiều dài chunk, ID nằm trong context đã gửi và đoạn cắt nguyên văn bằng quote. UUID của câu hỏi và đề do server cấp sau hậu kiểm.

## Phần hiển thị cho thí sinh

Theo [bổ sung đề thi không sử dụng tài liệu](../specifications/changes/CLOSED_BOOK_EXAM_20261026.md), `stem` và `options` là phần hiển thị trên bản đề PDF/DOCX. Chúng không được yêu cầu xem học liệu gốc, đoạn/hình/bảng ngoài đề hoặc chứa mã `evidence_id`/`chunk_id`. Dữ kiện riêng của tình huống phải nằm trong đề. Có thể hỏi kiến thức đã học mà không in sẵn đáp án. `sources`, đáp án, giải thích và rubric chỉ phục vụ giảng viên soát xét nội bộ.

Pydantic chặn các cụm tham chiếu ngoài đề rõ ràng trong stem/phương án. API duyệt và xuất kiểm lại câu đã lưu, trả `409 QUESTION_REQUIRES_MATERIAL` kèm `question_index` khi phát hiện. Bộ lọc từ khóa không chứng minh câu tự đủ dữ kiện về mặt ngữ nghĩa; giảng viên vẫn phải đọc bản đề như thí sinh trước khi duyệt.

Sau Pydantic, adapter generation còn kiểm tra cấu trúc Bloom và độ bao phủ chứng cứ. Các chẩn đoán job mới gồm `SOURCE_RECALL_AS_HIGH_BLOOM`, `EVALUATE_MISSING_DECISION_CRITERIA`, `CREATE_MISSING_DESIGN_TASK`, `LOW_EVIDENCE_STEM_COVERAGE` và `LOW_EVIDENCE_ANSWER_COVERAGE`; hai mã `FILL_BLANK_ANSWER_NOT_IN_EVIDENCE`, `FILL_BLANK_AMBIGUOUS_SYMBOL` chỉ còn phục vụ mã/dữ liệu lịch sử. Nếu câu Remember/Understand chép gần nguồn, backend có thể hạ nhãn về Remember khi slot cho phép; trường hợp khác bị loại để repair. Đây là bộ lọc bảo thủ, không phải phép chứng minh ngữ nghĩa. Xem [bài thử OS.pdf](../reports/CLOSED_BOOK_QUALITY_REPORT_20261026.md) và [probe hai profile](../reports/EXAM_PROFILE_QUALITY_REPORT_20261026.md) để hiểu lỗi còn mở.

## Adapter provider hiện hành — cập nhật 23/10/2026

Backend lập danh mục các câu/đoạn trích nguyên văn trong những chunk đã truy xuất, kèm mã như `C1S1`. Prompt và response schema của Gemini dùng `sources: [{"evidence_id": "C1S1"}]`. Model chỉ được chọn mã được cung cấp. Adapter giải mã thành bốn trường nguồn chuẩn ở trên trước khi kiểm tra Pydantic/evidence; mã lạ bị từ chối. Client và dữ liệu đã lưu vẫn nhận quote, chunk UUID và offset, không nhận mã tạm này.

Từ 04/11/2026, batch chỉ gồm MCQ qua 9Router dùng transport nội bộ gọn: `slot_index`, `bloom_level`, `stem`, `options` gồm bốn string, `correct_index` là số nguyên 0–3, `explanation` và `sources` theo evidence ID. Backend lấy loại câu/năng lực từ slot đã giao, dựng `is_correct`, `answer_text`, `rubric=[]`, rồi chạy toàn bộ kiểm tra nghiệp vụ ở trên. Chỉ số âm, vượt giới hạn, bool hoặc sai kiểu không được chuyển thành đáp án. Transport này không thay JSON API trả cho frontend và không bỏ hậu kiểm nguồn/Bloom. Batch loại khác và provider khác giữ hợp đồng đầy đủ.

Lượt repair MCQ qua 9Router khi còn tối đa hai slot có thể yêu cầu hai câu ứng viên cho mỗi slot, tổng tối đa bốn ứng viên. Backend giữ ứng viên đầu tiên vượt kiểm tra cho từng slot, bỏ phần thừa và vẫn từ chối slot ngoài yêu cầu. Số câu nghiệp vụ, ma trận và giới hạn số lượt gọi không tăng. Ứng viên thay thế giúp xử lý schema/nguồn, nhưng chưa bảo đảm có thể cứu một câu bị loại bởi bước kiểm tra trùng ngữ nghĩa sau đó.

Planner ưu tiên các đoạn có quy tắc, điều kiện và hệ quả cho câu Khá/Giỏi, giữ quote nguyên văn cùng đoạn để tránh mất mối quan hệ. Đây là gợi ý chọn căn cứ, không phải phép đo học liệu có đủ kiến thức dựa trên số chunk. Kết quả sinh thiếu chỉ khẳng định model chưa trả đủ câu vượt kiểm tra trong lượt đó.

Backend xác minh từng câu, giữ phần đã đạt và chỉ gửi lại slot chưa đạt trong tối đa một lượt repair mỗi batch. `slot_index`, loại câu, năng lực và Bloom phải khớp kế hoạch. Sau lượt đầu của job, chỉ có tối đa một lượt sinh bổ sung cho slot còn thiếu. Bộ đếm terminal phản ánh các slot đã được chấp nhận, không cộng lặp các lần thử.

Danh mục mã chứng cứ bảo đảm đoạn cắt nguyên văn tồn tại. Nó không bảo đảm model chọn đúng đoạn hỗ trợ đáp án hoặc gán đúng mức tư duy. [Báo cáo kiểm thử 23/10](../reports/GENERATION_RELIABILITY_REPORT_20261023.md) có ví dụ nguồn/Bloom chưa đạt khi soát xét.

## Quy tắc từng loại câu

| Loại | Options | Đáp án/rubric |
| --- | --- | --- |
| MCQ | Đúng 4 phương án khác nhau; đúng 1 `is_correct=true` | `answer_text` khớp phương án đúng |
| TRUE_FALSE | Rỗng | `answer_text` chỉ `TRUE` hoặc `FALSE` |
| FILL_BLANK (chỉ dữ liệu cũ) | Rỗng | Không nhận ở API tạo job mới; giữ để đọc đề cũ |
| ESSAY | Rỗng | Đáp án mẫu và rubric ít nhất một tiêu chí; rubric chỉ là gợi ý cho giảng viên |

## Ánh xạ năng lực và Bloom

| Năng lực mục tiêu | Bậc Bloom hợp lệ |
| --- | --- |
| `trung_binh` | Remember, Understand |
| `kha` | Apply, Analyze |
| `gioi` | Evaluate, Create |

Nhãn này mô tả mục tiêu của câu hỏi, không đo năng lực thật của sinh viên. Số câu và loại câu phải khớp kế hoạch slot của request. AI có thể trả ít hơn khi thiếu căn cứ; backend ghi số thiếu, không tự bù từ kiến thức ngoài học liệu.

## Các lớp kiểm tra

| Lớp | Ai kiểm tra | Kết quả |
| --- | --- | --- |
| JSON/schema/loại câu | Backend | Câu sai cấu trúc bị loại; tối đa một repair prompt mỗi batch |
| `chunk_id` và quote/offset | Backend | Câu không có nguồn hợp lệ không được chấp nhận |
| Stem/phương án nhắc học liệu ngoài đề | Backend | Câu mới bị loại; đề cũ bị chặn duyệt/xuất nếu còn cụm vi phạm |
| Cấu trúc Bloom/đáp án điền khuyết/độ bao phủ nguồn | Backend | Hạ nhãn khi hợp lệ hoặc loại slot; có thể loại nhầm câu diễn đạt khác nguồn |
| Trùng stem/embedding trong đề | Backend, giảng viên xử lý cờ | Ngưỡng cosine 0,85 là giá trị thử nghiệm |
| Câu có trả lời được, đáp án và Bloom đúng | Giảng viên | Chỉ sau kiểm tra mới duyệt `REVIEWED` |

Khớp quote chứng minh nguồn tồn tại, không chứng minh câu trả lời đúng. Xem [hướng dẫn hậu kiểm](../how-to/validate-generated-questions.md) cho trình tự triển khai.
