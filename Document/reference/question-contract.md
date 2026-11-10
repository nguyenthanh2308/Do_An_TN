# Tra cứu hợp đồng câu hỏi do LLM sinh

Đối tượng: người viết prompt, validator và test. JSON Schema nền của một batch nằm tại [kiến trúc v1.3 mục 6.3](../specifications/SYSTEM_ARCHITECTURE.md); [bổ sung ngày 26/10](../specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md) điều chỉnh hợp đồng cho job mới. Trang này nêu các trường và kiểm tra nghiệp vụ đi kèm.

Tập nguồn của một đề có thể gồm nhiều học liệu theo [bổ sung ngày 05/11](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md). Quy tắc nguồn và Bloom áp dụng cho từng câu như trước.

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

Chunk phải thuộc đúng owner và một tài liệu trong tập đã chọn. API chi tiết bổ sung `document_id`, `document_title` cho mỗi citation bằng dữ liệu PostgreSQL; model không quyết định hai trường này. `selected_documents` lưu tập được chọn, kể cả tài liệu chưa được câu nào trích dẫn. Tập được chọn và tập có citation không nhất thiết trùng nhau.

## Phần hiển thị cho thí sinh

Theo [bổ sung đề thi không sử dụng tài liệu](../specifications/changes/CLOSED_BOOK_EXAM_20261026.md), `stem` và `options` là phần hiển thị trên bản đề PDF/DOCX. Chúng không được yêu cầu xem học liệu gốc, đoạn/hình/bảng ngoài đề hoặc chứa mã `evidence_id`/`chunk_id`. Dữ kiện riêng của tình huống phải nằm trong đề. Có thể hỏi kiến thức đã học mà không in sẵn đáp án. `sources`, đáp án, giải thích và rubric chỉ phục vụ giảng viên soát xét nội bộ.

Pydantic chặn các cụm tham chiếu ngoài đề rõ ràng trong stem/phương án. API duyệt và xuất kiểm lại câu đã lưu, trả `409 QUESTION_REQUIRES_MATERIAL` kèm `question_index` khi phát hiện. Bộ lọc từ khóa không chứng minh câu tự đủ dữ kiện về mặt ngữ nghĩa; giảng viên vẫn phải đọc bản đề như thí sinh trước khi duyệt.

Sau Pydantic, adapter generation còn kiểm tra cấu trúc Bloom và độ bao phủ chứng cứ. Các chẩn đoán job mới gồm `SOURCE_RECALL_AS_HIGH_BLOOM`, `EVALUATE_MISSING_DECISION_CRITERIA`, `CREATE_MISSING_DESIGN_TASK`, `LOW_EVIDENCE_STEM_COVERAGE` và `LOW_EVIDENCE_ANSWER_COVERAGE`; hai mã `FILL_BLANK_ANSWER_NOT_IN_EVIDENCE`, `FILL_BLANK_AMBIGUOUS_SYMBOL` chỉ còn phục vụ mã/dữ liệu lịch sử. Nếu câu Remember/Understand chép gần nguồn, backend có thể hạ nhãn về Remember khi slot cho phép; trường hợp khác bị loại để repair. Đây là bộ lọc bảo thủ, không phải phép chứng minh ngữ nghĩa. Xem [bài thử OS.pdf](../reports/history/CLOSED_BOOK_QUALITY_REPORT_20261026.md) và [probe hai profile](../reports/history/EXAM_PROFILE_QUALITY_REPORT_20261026.md) để hiểu lỗi còn mở.

## Adapter provider hiện hành — cập nhật 23/10/2026

Backend lập danh mục các câu/đoạn trích nguyên văn trong những chunk đã truy xuất, kèm mã như `C1S1`. Prompt và response schema của Gemini dùng `sources: [{"evidence_id": "C1S1"}]`. Model chỉ được chọn mã được cung cấp. Adapter giải mã thành bốn trường nguồn chuẩn ở trên trước khi kiểm tra Pydantic/evidence; mã lạ bị từ chối. Client và dữ liệu đã lưu vẫn nhận quote, chunk UUID và offset, không nhận mã tạm này.

Danh mục chỉ nhận các đoạn thuộc vùng nguồn được phép sinh câu. Mục lục, câu hỏi ôn tập/bài tập, phương án MCQ, khóa đáp án và câu trả lời/bài giải mẫu bị loại. Theo cho phép rõ ràng của người dùng ngày 05/11/2026, chỉ đoạn kiến thức trần thuật trong mục “Gợi ý nghiên cứu” được xét thêm. Không dùng ngoại lệ để nhận câu hỏi hoặc đáp án có sẵn. Đây là thay đổi phạm vi nguồn, không phải phê duyệt học thuật của giảng viên. Mã chứng cứ, chunk và quote/offset vẫn phải hợp lệ trước review; không tự nới vùng để bù số câu.

Trong phần ôn tập, chỉ đề mục “Gợi ý nghiên cứu” tường minh mới mở vùng xét đoạn trần thuật. Dấu hiệu câu hỏi, phương án hoặc đáp án đóng vùng đó; phần trả lời phía sau vẫn bị loại cho đến đề mục nghiên cứu tiếp theo hoặc chương mới.

Chính sách vùng nguồn chạy riêng cho từng tài liệu. Mục ôn tập ở file này không loại phần giảng giải cùng offset/chương ở file khác. Planner phân bố căn cứ theo tài liệu và nội dung kiến thức; không đặt trần số câu bằng số chunk. Có thể kết hợp nhiều quote từ các nguồn đã chọn khi chúng thực sự hỗ trợ câu hỏi. Không dùng câu hỏi có sẵn hoặc ngân hàng câu hỏi để bù số lượng.

Batch chỉ gồm MCQ qua 9Router dùng transport nội bộ gọn: `slot_index`, `bloom_level`, `stem`, bốn string `options`, `correct_index` nguyên 0–3, `explanation` và `sources` theo evidence ID. Batch gồm MCQ/TRUE_FALSE dùng `closed_wire_schema`: MCQ giữ các trường trên; TRUE_FALSE dùng `truth_value` chỉ nhận `TRUE`/`FALSE`, bỏ `options` và `correct_index`. Backend lấy loại câu/năng lực từ slot, dựng đáp án chuẩn và `rubric=[]`, rồi chạy hậu kiểm. Chỉ số âm, vượt giới hạn, bool hoặc sai kiểu không được chuyển thành đáp án. Batch có ESSAY và provider khác giữ hợp đồng đầy đủ. JSON API trả cho frontend không đổi.

Lượt repair MCQ qua 9Router khi còn tối đa hai slot có thể yêu cầu hai ứng viên mỗi slot, tổng tối đa bốn. Khi bật review, các ứng viên qua hậu kiểm cục bộ được kiểm tra ngữ nghĩa trước khi chọn. Backend giữ ứng viên đầu tiên vượt cả hai bước cho từng slot; ứng viên đầu bị loại không chặn ứng viên sau. Slot ngoài yêu cầu vẫn bị từ chối. Số câu, ma trận và giới hạn lượt sinh/sửa không tăng; request review dùng ngân sách nêu bên dưới. Kiểm tra trùng bằng embedding vẫn diễn ra sau đó nên chưa bảo đảm cứu được mọi slot.

Planner ưu tiên các đoạn có quy tắc, điều kiện và hệ quả cho câu Khá/Giỏi, giữ quote nguyên văn cùng đoạn để tránh mất mối quan hệ. Đây là gợi ý chọn căn cứ, không phải phép đo học liệu có đủ kiến thức dựa trên số chunk. Kết quả sinh thiếu chỉ khẳng định model chưa trả đủ câu vượt kiểm tra trong lượt đó.

Backend xác minh từng câu, giữ phần đã đạt và chỉ gửi lại slot chưa đạt trong tối đa một lượt repair mỗi batch. `slot_index`, loại câu, năng lực và Bloom phải khớp kế hoạch. Sau lượt đầu của job, chỉ có tối đa một lượt sinh bổ sung cho slot còn thiếu. Bộ đếm terminal phản ánh các slot đã được chấp nhận, không cộng lặp các lần thử.

Danh mục mã chứng cứ bảo đảm đoạn cắt nguyên văn tồn tại. Nó không bảo đảm model chọn đúng đoạn hỗ trợ đáp án hoặc gán đúng mức tư duy. [Báo cáo kiểm thử 23/10](../reports/history/GENERATION_RELIABILITY_REPORT_20261023.md) có ví dụ nguồn/Bloom chưa đạt khi soát xét.

## Verdict kiểm tra nội dung

`GENERATION_SEMANTIC_REVIEW_ENABLED` mặc định là `true`. Sau hậu kiểm cục bộ, adapter gửi nhóm ứng viên sang một hội thoại mới theo `GENERATION_REVIEW_PROVIDER`. Mặc định dùng cùng provider/model; máy thử cố định Claude qua `ninerouter`, kể cả khi generation dùng dự phòng. Với MCQ và TRUE_FALSE, payload không chứa đáp án đề xuất, giải thích hoặc nhãn Bloom. Review nhận phần dẫn, phương án và các quote đã chọn. Câu tự luận có thêm đáp án mẫu và rubric để đối chiếu.

MCQ chỉ đạt khi review xác định đúng một phương án và trùng đáp án đề xuất. TRUE_FALSE phải được kết luận độc lập là TRUE hoặc FALSE và khớp đáp án. `UNKNOWN` không được coi là FALSE. Mọi loại câu còn cần đủ căn cứ, tự đủ dữ kiện tình huống, nguồn liên quan và không trùng kiến thức/thao tác đã hỏi.

Review xác định Bloom từ thao tác tư duy thực tế. Nhãn mới chỉ được nhận nếu thuộc `allowed_bloom_levels` của slot; không đổi năng lực mục tiêu hoặc chuyển câu sang slot khác. MCQ/TRUE_FALSE không được nhận mức Create. Đổi nhãn hợp lệ ghi `SEMANTIC_BLOOM_RELABELLED`; đây là chẩn đoán, không phải lỗi loại câu.

Ba lỗi bao phủ từ vựng `LOW_EVIDENCE_STEM_COVERAGE`, `LOW_EVIDENCE_ANSWER_COVERAGE`, `UNRELATED_EVIDENCE_QUOTE` có thể được hoãn với `LEXICAL_REVIEW_REQUIRED`. Chỉ verdict hợp lệ mới cho phép nhận ứng viên đó. Review tắt, thiếu kết quả, lỗi request hoặc dữ liệu verdict sai đều không tự bỏ qua lỗi. Schema, slot, nguồn và các lỗi cấu trúc Bloom khác vẫn bị kiểm tra trước review.

Các mã loại ứng viên gồm:

- `SEMANTIC_REVIEW_INVALID_VERDICT`: thiếu verdict, sai cấu trúc, trùng ID hoặc tham chiếu không hợp lệ.
- `SEMANTIC_UNSUPPORTED_ANSWER`: thiếu căn cứ hoặc chưa thể quyết định đáp án.
- `SEMANTIC_WRONG_ANSWER`, `SEMANTIC_AMBIGUOUS_OPTIONS`: đáp án sai hoặc MCQ không có đúng một phương án hợp lệ.
- `SEMANTIC_MISSING_CASE_CONTEXT`, `SEMANTIC_UNRELATED_CITATION`: thiếu dữ kiện tình huống hoặc có quote không liên quan.
- `SEMANTIC_BLOOM_MISMATCH`: Bloom không xác định hoặc không phù hợp slot.
- `SEMANTIC_DUPLICATE_KNOWLEDGE`: lặp cùng kiến thức và thao tác tư duy.
- `SEMANTIC_UNSUPPORTED_TYPE`: loại câu không được hỗ trợ tại bước review.

`SEMANTIC_REVIEW_INVALID_INPUT` và `SEMANTIC_REVIEW_UNAVAILABLE` báo lỗi chuẩn bị hoặc thực hiện request review. Các lỗi dịch vụ giám khảo có tiền tố `SEMANTIC_REVIEW_` và dừng an toàn; không kích hoạt đổi provider sinh câu hoặc đổi giám khảo. Lỗi verdict từng câu vẫn giữ các peer đã qua kiểm chứng. Mỗi nhóm có tối đa một request review, dùng chung ngân sách provider và không có vòng retry riêng. Xem [cấu hình](configuration.md#kiểm-tra-nội-dung-bằng-model) để tra cờ và checkpoint.

Worker bật tham số nội bộ `defer_semantic_repair=True`. Slot bị verdict loại nhận chẩn đoán `SEMANTIC_REPAIR_DEFERRED` và chờ lượt sinh bổ sung với nguồn được lập kế hoạch lại. Worker không thêm vòng sửa ngữ nghĩa trong batch. Lượt bổ sung vẫn chỉ có tối đa một lần cho job; lỗi cục bộ/schema giữ ngân sách repair cũ. Gọi `generate_questions` trực tiếp mặc định dùng `defer_semantic_repair=False` và giữ cách sửa thông thường.

Lượt sinh bổ sung nhận lại lý do loại của đúng slot còn thiếu qua `repair_feedback`. Backend chỉ cho phép mã lỗi ngữ nghĩa xác định và hướng dẫn cố định; bỏ văn bản tùy ý, marker đã nhận câu, slot ngoài yêu cầu và lý do trùng. Không cộng lại feedback vào số lỗi hoặc thêm lượt retry.

`provider_events.actual_bloom_summary` chỉ chứa số lượng theo Bloom trong nhóm `accepted`, `rejected` và `unclassified_rejected`. Các số này mô tả verdict của review, không phải kết quả thẩm định học thuật.

Gemini nhận schema wire đã bỏ các bound số/mảng để tránh tăng trạng thái decoder. Backend vẫn dùng cùng schema verdict nghiêm, đối chiếu ID, đáp án, Bloom và trùng lặp. Thành công trên câu synthetic chỉ kiểm tra tương thích transport, không chứng nhận đề thật.

Đây là một lớp kiểm tra bằng model, có thể bỏ lọt hoặc loại nhầm. Verdict không thay thế đánh giá của giảng viên; câu được nhận vẫn lưu ở `DRAFT`.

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
| Ngữ nghĩa đáp án, nguồn, Bloom và trùng kiến thức | Model review, backend kiểm tra verdict | Mặc định bật; verdict không hợp lệ không được nhận; vẫn cần giảng viên duyệt |
| Trùng stem/embedding trong đề | Backend, giảng viên xử lý cờ | Ngưỡng cosine 0,85 là giá trị thử nghiệm |
| Câu có trả lời được, đáp án và Bloom đúng | Giảng viên | Chỉ sau kiểm tra mới duyệt `REVIEWED` |

Khớp quote chứng minh nguồn tồn tại, không chứng minh câu trả lời đúng. Xem [hướng dẫn hậu kiểm](../how-to/validate-generated-questions.md) cho trình tự triển khai.
