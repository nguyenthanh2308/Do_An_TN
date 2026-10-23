# Kiểm chứng câu hỏi, nguồn và trạng thái duyệt

Dùng hướng dẫn này khi triển khai bước hậu kiểm đầu ra LLM hoặc luồng giảng viên duyệt đề. Mục tiêu là chỉ lưu câu có cấu trúc và nguồn hợp lệ dưới dạng nháp, rồi yêu cầu giảng viên xác nhận nội dung trước khi xuất chính thức.

## Điều kiện trước khi làm

Bạn cần bản ghi các `context_chunks` thực sự đã gửi cho batch, kế hoạch slot và [hợp đồng câu hỏi](../reference/question-contract.md). Không kiểm tra nguồn bằng một chunk cùng ID nhưng đến từ tài liệu hoặc phiên bản index khác.

## Các bước

1. Parse JSON và kiểm tra schema tại server bằng Pydantic. Từ chối trường ngoài, văn bản rỗng sau `strip`, loại câu hoặc mức Bloom sai kế hoạch. Không tin `question_id`/`exam_id` do LLM trả; server tự cấp UUID.
2. Kiểm tra quy tắc từng loại: MCQ có bốn phương án khác nhau và đúng một phương án đúng; TRUE_FALSE có đáp án `TRUE`/`FALSE`; FILL_BLANK có đúng một `___`; ESSAY có đáp án mẫu và rubric ít nhất một tiêu chí.
3. Với từng nguồn, xác nhận `chunk_id` nằm trong context đã gửi. Đọc đúng chunk đó và so `evidence_quote` với chuỗi `content[evidence_start:evidence_end]` theo offset Unicode. Nếu bước chuẩn hóa khoảng trắng làm mất ánh xạ về chuỗi gốc, từ chối nguồn.
4. Loại câu không có ít nhất một nguồn hợp lệ. So stem chuẩn hóa và độ gần embedding với các câu trong cùng đề. Mốc cosine `0,85` là tham số thử nghiệm; gắn cờ câu trùng để xử lý trước khi duyệt.
5. Lưu câu qua kiểm tra kỹ thuật vào `questions`, `answers` và `question_sources` trong giao dịch. Giữ `exams.review_status=DRAFT`. Nếu thiếu câu và còn quota, chỉ cho tối đa một vòng sinh bổ sung; sau đó báo số thiếu.
6. Hiển thị cho giảng viên câu hỏi, đáp án, phương án nhiễu, nhãn Bloom và đoạn nguồn. Giảng viên xác nhận câu trả lời được từ học liệu và đúng về chuyên môn trước khi đặt `REVIEWED`.
7. Khi sửa nội dung, đáp án hoặc nhãn Bloom, đặt lại `DRAFT`. Kiểm tra `expected_updated_at` để tránh duyệt hoặc sửa trên bản cũ. PDF/DOCX bản đề thi yêu cầu `REVIEWED` và không chứa đáp án/nguồn; JSON chi tiết chỉ phục vụ giảng viên soát xét qua API, không là file export.

## Kiểm tra kết quả

Thử câu có `evidence_quote` đúng chuỗi nhưng đáp án sai: máy vẫn có thể nhận cấu trúc/nguồn, giảng viên phải phát hiện sai ở bước duyệt. Thử nguồn thuộc chunk chưa gửi, offset lệch một ký tự, câu MCQ hai đáp án đúng và sửa đề sau duyệt: lần lượt phải bị từ chối hoặc đưa về `DRAFT` theo quy tắc tương ứng.

Nếu index thiếu vector, xử lý `INDEX_INCONSISTENT` qua [lập chỉ mục lại](index-a-document.md). Nếu chưa tìm được căn cứ phù hợp, dùng `CONTEXT_NOT_FOUND`; thông báo này không kết luận học liệu thiếu kiến thức. Xem [giải thích về RAG và Bloom](../explanation/rag-bloom-and-review.md) để hiểu giới hạn của phép so chuỗi.
