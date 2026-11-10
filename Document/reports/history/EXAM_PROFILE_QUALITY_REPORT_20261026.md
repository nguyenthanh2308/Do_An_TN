# Kiểm thử cách ra đề theo môn và ngừng sinh điền khuyết — 26/10/2026

## Phạm vi và mẫu tham khảo

Tệp `567198665-100-CAU-TRẮC-NGHIỆM-LỊCH-SỬ-ĐẢNG.pdf` được đọc để tham khảo bố cục trắc nghiệm 100 câu đánh số và cách thể hiện lựa chọn. Một số câu trong đó chỉ có ba phương án, có dạng điền từ và tô đáp án. Hệ thống **không** dùng tệp này làm học liệu RAG, ngân hàng câu hỏi hay đáp án chuẩn; câu tạo mới phải căn cứ vào đề cương/bài giảng/giáo trình do giảng viên chọn.

## Thay đổi đã triển khai

| Yêu cầu | Bằng chứng triển khai |
| --- | --- |
| Không sinh câu điền khuyết mới | API tạo job trả 422 cho `FILL_BLANK`; UI không có checkbox; schema phản hồi Gemini/Groq chỉ có MCQ, TRUE_FALSE, ESSAY; validator chặn stem MCQ điền khuyết trá hình |
| MCQ khái niệm đến mức cao | UI mặc định MCQ; ma trận Bloom giữ tỷ lệ giảng viên chọn, slot từ trung bình đến khá và giỏi; MCQ đúng bốn phương án, một đáp án |
| Thứ tự đề khi sinh bù | Lưu theo `slot_index`, sau job đánh lại `order_index` liên tục; ca kiểm thử cố ý sinh bù slot đầu sau các slot còn lại |
| Phù hợp môn lý thuyết | `exam_profile=THEORY` hướng tới khái niệm, so sánh, quan hệ, nguyên nhân/hệ quả và đánh giá luận điểm; không ép bài tập số |
| Phù hợp môn có bài tập | `exam_profile=BALANCED` cho tình huống vận dụng và bài tập khi nguồn có quy tắc, đề có đủ dữ kiện |
| Câu mới từ học liệu | Cả hai prompt tiếp tục buộc nguồn trích dẫn; không thêm ngân hàng câu hỏi hoặc câu từ PDF mẫu |

## Bằng chứng kiểm thử

- `npm run build`: Next.js 16.4.2 biên dịch và kiểm tra TypeScript thành công ngày 26/10/2026.
- Bộ pytest chạy trong database QA mới, tách khỏi dữ liệu hiện có: lượt đầu 95 đạt/1 lỗi **do kỳ vọng test mới viết sai quy tắc làm tròn 40/40/20 ở 6 câu**; sửa kỳ vọng thành 3/2/1. Lượt hồi quy cuối sau sửa prompt và thứ tự câu: **96/96 test, 13 subtests đạt, 0 lỗi**. [JUnit cuối](../../evidence/exam-profile-pytest-20261026.xml); database QA `do_an_tn_cb_20261026_971d11f3`, không phải database người dùng.
- Probe Gemini thật dùng `gemini-3.5-flash-lite`, bài giảng Hệ điều hành tự tạo (không chứa câu hỏi), 3 slot MCQ/profile, phân bổ 34/33/33. Lượt đầu BALANCED 3/3 câu được backend nhận trong 2 provider calls, THEORY 3/3 trong 1 call. Sau siết prompt, cả hai profile 3/3 trong 1 call mỗi profile. Đây là 2 mẫu nhỏ, không phải benchmark độ tin cậy hay quota.
- [Kết quả câu hỏi và trích dẫn sau sửa prompt](../../evidence/exam-profile-live-20261026.json) cho phép giảng viên kiểm tra từng stem, phương án, đáp án và chứng cứ. Không chứa khóa API.
- Cả sáu câu sau sửa prompt có bốn lựa chọn, đúng một đáp án, không có chỗ trống, trích dẫn trong bài giảng, và không nhắc học liệu ngoài đề.

## Đánh giá thủ công sau sửa prompt

| Mục | Kết luận |
| --- | --- |
| Đúng cấu trúc/nguồn/đáp án | 6/6 câu được backend nhận và khi đọc thủ công có căn cứ nguồn phù hợp; không thay thế giảng viên duyệt |
| Mức Bloom | **Chưa đạt tin cậy**: 2 câu Analyze chủ yếu hỏi lại quan hệ được nêu thẳng trong nguồn; 2 câu Evaluate chủ yếu chọn phương án gần với kết luận nguồn. Gắn nhãn cao chưa chứng minh người học phải suy luận ở bậc đó. |
| Diễn đạt | 1/6 câu có lỗi chính tả “Thanh phần” thay vì “Thành phần”; phương án nhiễu của vài câu còn quá dễ loại. |
| Khả năng áp dụng đa môn | Chưa thử trên học liệu lý thuyết Lịch sử Đảng hoặc môn có bài tập số; PDF mẫu không thể dùng làm học liệu để đánh giá chức năng sinh câu mới. |
| Luồng đầy đủ | Chưa chạy lại FE → BE → RAG → duyệt → xuất PDF/DOCX với cả hai profile; probe gọi trực tiếp adapter generation trên bài giảng tổng hợp. |

## Rủi ro và bước kiểm chứng tiếp theo

Prompt đã được siết để yêu cầu dữ kiện mới ở Apply, nhiều yếu tố ở Analyze, tiêu chí ở Evaluate và phương án nhiễu cùng chủ đề. Kết quả probe cho thấy **chưa đủ** để bảo đảm Bloom đúng; backend hiện chủ yếu lọc cấu trúc và chứng cứ, chưa chứng minh độ khó ngữ nghĩa. Trước demo, giảng viên cần soát từng câu và hạ/sửa nhãn, phương án hoặc loại câu yếu. Cần thêm bộ học liệu gốc đa môn, rubric đánh giá Bloom bởi giảng viên và mẫu đủ lớn trước khi tuyên bố đạt chất lượng/benchmark.

Không xóa DB, đề cũ hoặc câu FILL_BLANK lịch sử. Các bản Word SRS/kiến trúc baseline chưa được hợp nhất với addendum này.
