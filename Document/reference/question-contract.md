# Tra cứu hợp đồng câu hỏi do LLM sinh

Đối tượng: người viết prompt, validator và test. JSON Schema đầy đủ của một batch nằm tại [kiến trúc v1.3 mục 6.3](../specifications/SYSTEM_ARCHITECTURE.md). Trang này nêu các trường và kiểm tra nghiệp vụ đi kèm; schema ở tài liệu kiến trúc là nguồn chuẩn để triển khai Pydantic.

## Cấu trúc batch sau chuẩn hóa

Đầu ra nghiệp vụ là object có `questions`, một array tối đa 50 phần tử. Mỗi phần tử phải có các trường nghiệp vụ sau. Adapter provider còn dùng `slot_index` để tương quan yêu cầu trước khi lưu; API chi tiết đề dùng UUID do backend cấp.

| Trường | Kiểu | Quy tắc |
| --- | --- | --- |
| `question_type` | enum | `MCQ`, `TRUE_FALSE`, `FILL_BLANK`, `ESSAY` |
| `ability_level` | enum | `trung_binh`, `kha`, `gioi` |
| `bloom_level` | enum | `Remember`, `Understand`, `Apply`, `Analyze`, `Evaluate`, `Create` |
| `stem` | string | Không rỗng sau `strip` |
| `options` | array | Tối đa 4 object `{text, is_correct}`; số lượng theo loại câu |
| `answer_text` | string | Không rỗng, nhất quán phương án đúng nếu là MCQ |
| `explanation` | string | Không rỗng |
| `rubric` | array | Các object `{description, points}`; `points > 0` |
| `sources` | array | Ít nhất một `{chunk_id, evidence_quote, evidence_start, evidence_end}` |

`chunk_id` là UUID; quote không rỗng; `evidence_start >= 0`, `evidence_end > evidence_start`. Backend còn phải kiểm tra end không vượt chiều dài chunk, ID nằm trong context đã gửi và đoạn cắt nguyên văn bằng quote. UUID của câu hỏi và đề do server cấp sau hậu kiểm.

## Adapter provider hiện hành — cập nhật 23/10/2026

Backend lập danh mục các câu/đoạn trích nguyên văn trong những chunk đã truy xuất, kèm mã như `C1S1`. Prompt và response schema của Gemini dùng `sources: [{"evidence_id": "C1S1"}]`. Model chỉ được chọn mã được cung cấp. Adapter giải mã thành bốn trường nguồn chuẩn ở trên trước khi kiểm tra Pydantic/evidence; mã lạ bị từ chối. Client và dữ liệu đã lưu vẫn nhận quote, chunk UUID và offset, không nhận mã tạm này.

Backend xác minh từng câu, giữ phần đã đạt và chỉ gửi lại slot chưa đạt trong tối đa một lượt repair mỗi batch. `slot_index`, loại câu, năng lực và Bloom phải khớp kế hoạch. Sau lượt đầu của job, chỉ có tối đa một lượt sinh bổ sung cho slot còn thiếu. Bộ đếm terminal phản ánh các slot đã được chấp nhận, không cộng lặp các lần thử.

Danh mục mã chứng cứ bảo đảm đoạn cắt nguyên văn tồn tại. Nó không bảo đảm model chọn đúng đoạn hỗ trợ đáp án hoặc gán đúng mức tư duy. [Báo cáo kiểm thử 23/10](../reports/GENERATION_RELIABILITY_REPORT_20261023.md) có ví dụ nguồn/Bloom chưa đạt khi soát xét.

## Quy tắc từng loại câu

| Loại | Options | Đáp án/rubric |
| --- | --- | --- |
| MCQ | Đúng 4 phương án khác nhau; đúng 1 `is_correct=true` | `answer_text` khớp phương án đúng |
| TRUE_FALSE | Rỗng | `answer_text` chỉ `TRUE` hoặc `FALSE` |
| FILL_BLANK | Rỗng | Stem có đúng một `___`; đáp án không rỗng |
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
| Trùng stem/embedding trong đề | Backend, giảng viên xử lý cờ | Ngưỡng cosine 0,85 là giá trị thử nghiệm |
| Câu có trả lời được, đáp án và Bloom đúng | Giảng viên | Chỉ sau kiểm tra mới duyệt `REVIEWED` |

Khớp quote chứng minh nguồn tồn tại, không chứng minh câu trả lời đúng. Xem [hướng dẫn hậu kiểm](../how-to/validate-generated-questions.md) cho trình tự triển khai.
