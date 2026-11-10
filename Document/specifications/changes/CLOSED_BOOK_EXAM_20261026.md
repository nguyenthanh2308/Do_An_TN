# Bổ sung yêu cầu đề thi không sử dụng tài liệu — 26/10/2026

Loại tài liệu: yêu cầu thay đổi của chủ dự án, đọc cùng SRS v1.4 và kiến trúc v1.3. Bản Word baseline chưa gộp thay đổi này; tài liệu này không phải bằng chứng giảng viên hướng dẫn đã phê duyệt lại hoặc đã nghiệm thu chất lượng câu hỏi.

## Quy tắc nghiệp vụ

Học liệu được dùng ở phía giảng viên/backend để truy xuất căn cứ và sinh **câu hỏi mới**. Thí sinh làm bài không được mở học liệu. Bản đề PDF/DOCX chỉ có phần dẫn, các phương án (nếu có) và hướng dẫn trả lời; không có `sources`, `evidence_quote`, `evidence_id`, đáp án, giải thích hoặc rubric.

Một câu hợp lệ phải đọc và hiểu được chỉ từ bản đề và kiến thức môn học đã học. Nếu là bài toán/tình huống có dữ liệu riêng, phần dẫn hoặc phương án phải nêu đủ dữ kiện đó. Câu hỏi nhớ khái niệm vẫn có thể yêu cầu thí sinh nhớ kiến thức đã học; không chép sẵn đáp án vào đề. Không hỏi “theo học liệu/tài liệu/bài giảng/giáo trình/đề cương”, không trỏ đến đoạn, hình, bảng ở ngoài đề hay mã chunk/chứng cứ. Nếu căn cứ truy xuất không cho phép viết câu độc lập, bỏ slot và báo thiếu; không bịa nguồn hoặc điền từ ngân hàng câu hỏi.

Ví dụ lỗi: “Theo nội dung học liệu, bốn điều kiện của deadlock là gì?”; “Dựa vào bảng ở trên, tính thời gian chờ” khi bảng không có trong đề. Ví dụ dùng được: “Bốn điều kiện cần để xảy ra deadlock là gì?”; “Có ba tiến trình với thời điểm đến và thời lượng CPU lần lượt là …; theo FCFS, tính thời gian chờ trung bình.”

## Tiêu chí chấp nhận

| ID | Tiêu chí kiểm tra | Kết quả mong đợi |
| --- | --- | --- |
| REQ-CB-01 | Prompt Gemini và Groq nhận cùng ràng buộc thi không tài liệu | `stem`/`options` tự đủ dữ kiện tình huống; `sources` chỉ dùng nội bộ; không đủ căn cứ thì bỏ slot |
| REQ-CB-02 | Model trả `stem` hoặc phương án MCQ nhắc học liệu gốc, đoạn/hình/bảng không có trong đề, `evidence_id`/`chunk_id` | Backend từ chối riêng câu đó trước khi lưu; dùng lượt repair hiện có nếu còn |
| REQ-CB-03 | Đề nháp hoặc câu giảng viên sửa còn tham chiếu học liệu ngoài đề | API duyệt trả `409 QUESTION_REQUIRES_MATERIAL` và số thứ tự câu; không chuyển sang `REVIEWED` |
| REQ-CB-04 | Đề cũ đã `REVIEWED` có câu vi phạm | API xuất PDF/DOCX trả `409 QUESTION_REQUIRES_MATERIAL`; giảng viên sửa và duyệt lại |
| REQ-CB-05 | Đề đạt duyệt | PDF/DOCX chỉ chứa stem và phương án; không in nguồn, đáp án, giải thích, rubric |
| REQ-CB-06 | Kiểm tra câu trả lời được, đúng chuyên môn và Bloom | Giảng viên soát xét trước `REVIEWED`; bộ lọc từ khóa không được xem là bằng chứng chất lượng ngữ nghĩa |
| REQ-CB-07 | Câu chép gần nguồn nhưng được gán Bloom cao, Evaluate không có tiêu chí hoặc FILL_BLANK không được quote hỗ trợ | Backend hạ về Remember khi slot cho phép, hoặc loại slot và dùng lượt repair hiện có |
| REQ-CB-08 | Stem/đáp án gần như không có từ khóa nội dung chung với chứng cứ | Backend loại câu với mã chẩn đoán độ bao phủ thấp; giảng viên vẫn phải kiểm tra ngữ nghĩa vì phép so từ khóa có thể loại nhầm |

Không tự động viết lại các câu đã lưu: làm vậy có thể làm sai đáp án và liên kết nguồn. Giảng viên kiểm tra/sửa đề cũ trước khi duyệt lại. Hiện giao diện chỉ hỗ trợ sửa phần dẫn; nếu phương án cũ vi phạm, tạo lại đề hoặc bổ sung chức năng sửa phương án ở một thay đổi riêng.

## Vị trí triển khai

- Prompt chính và mock: `backend/app/services/llm_generator.py`.
- Prompt dự phòng: `backend/app/services/generation_fallback.py`.
- Kiểm tra đầu ra LLM: `backend/app/schemas/question.py`.
- Kiểm tra cấu trúc Bloom và độ bao phủ chứng cứ: `backend/app/services/question_quality.py`.
- Chặn duyệt và xuất: `backend/app/api/v1/endpoints/exams.py`.
- Kiểm thử tập trung: `backend/tests/test_closed_book.py`.
- [Báo cáo thử đề thật](../../reports/history/CLOSED_BOOK_QUALITY_REPORT_20261026.md) ghi cả các lượt không đạt, không coi 6 câu nháp cuối là đề đã duyệt.
