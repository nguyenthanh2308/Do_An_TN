# Bổ sung đặc tả: cách ra đề theo môn học và ngừng sinh điền khuyết

Ngày: 26/10/2026. Đây là bổ sung cho SRS và kiến trúc đã chốt; không sửa hồi tố nội dung bản chuẩn.

## Phạm vi

Học liệu do giảng viên tải lên (đề cương, bài giảng, giáo trình) là nguồn duy nhất để tạo **câu hỏi mới** qua RAG. Tệp câu hỏi mẫu, đề cũ và ngân hàng câu hỏi không được đưa vào chỉ mục để sao chép hoặc tái sử dụng câu. Tệp 100 câu trắc nghiệm Lịch sử Đảng người dùng cung cấp chỉ là tham khảo về cách đánh số, hình thức lựa chọn đáp án và mức độ câu hỏi; không phải nguồn tri thức cho đề thi.

## Hợp đồng tạo job mới

- `question_types`: mảng không rỗng, chỉ nhận `MCQ`, `TRUE_FALSE`, `ESSAY`; mọi request chứa `FILL_BLANK` trả HTTP 422 trước khi tạo job. Giao diện mặc định `MCQ`.
- `exam_profile`: `BALANCED` hoặc `THEORY`, mặc định `BALANCED` cho client cũ. Giá trị khác trả HTTP 422. Giá trị được lưu trong `generation_jobs.request_config`, truyền qua mọi batch, retry và provider dự phòng.
- `ability_distribution`: vẫn đúng 100% ở ba mức `trung_binh`, `kha`, `gioi`; profile không tự sửa tỷ lệ. Slot được sắp theo ba mức này, từ cơ bản đến cao. Nếu câu ở slot đầu được sinh bù muộn, đề vẫn sắp theo slot; sau khi job kết thúc, `order_index` được đánh liên tục cho các câu đã giữ.
- Câu MCQ có đúng bốn phương án khác nhau, đúng một đáp án; `answer_text` khớp phương án đó. Không tạo câu điền khuyết trá hình dạng MCQ.

## Hai cách ra đề

**BALANCED:** ở mức cơ bản hỏi khái niệm và sự hiểu biết; mức Khá/Giỏi đặt tình huống vận dụng, phân tích hoặc đánh giá. Chỉ tạo bài tập có phép tính khi học liệu chứa quy tắc/thuật toán tương ứng và đề in đủ dữ kiện đầu vào; không bịa quy tắc, kết quả hoặc số liệu.

**THEORY:** ở mức cơ bản hỏi khái niệm, sự kiện và quan hệ có chứng cứ; mức cao yêu cầu so sánh, phân tích nguyên nhân/hệ quả hoặc đánh giá luận điểm theo tiêu chí. Không ép bài tập số hay tình huống thực hành khi học liệu chỉ có nội dung lý thuyết. Nếu nguồn không hỗ trợ bậc Bloom đã yêu cầu, bỏ slot và ghi số câu thất bại; giảng viên có thể đổi học liệu hoặc tỷ lệ ma trận.

Mọi dạng câu phải tự đủ dữ kiện cho đề thi không tài liệu, có chứng cứ nguồn để giảng viên soát xét. Trích dẫn, đáp án và giải thích không xuất trên bản đề cho thí sinh. Giảng viên phải duyệt trước khi xuất PDF/DOCX.

## Tương thích dữ liệu cũ

Các câu `FILL_BLANK` đã lưu trong đề cũ và ràng buộc DB được giữ để tránh xóa hoặc làm hỏng dữ liệu lịch sử. Chúng không còn được chọn trong UI, không được nhận ở API tạo job mới, và không có trong schema phản hồi generation mới. Các job cũ đang chờ có `FILL_BLANK` cần được xử lý như dữ liệu lịch sử; không dùng chúng để xác nhận chức năng mới.

## Tiêu chí nghiệm thu

1. API từ chối request chứa `FILL_BLANK` hoặc profile lạ bằng 422; request cũ không gửi profile dùng `BALANCED`.
2. UI không có tùy chọn điền khuyết; chọn được một trong hai profile và gửi đúng giá trị.
3. Cả Gemini và Groq nhận hướng dẫn profile; response schema chỉ cho ba dạng câu hiện hành.
4. Câu MCQ có chỗ trống bị bộ kiểm tra loại; câu hợp lệ có đúng bốn lựa chọn, một đúng, chứng cứ nguyên văn và Bloom khớp slot.
5. Kiểm tra tay ít nhất một đề mỗi profile với học liệu thích hợp; ghi tỷ lệ câu được giữ, lỗi nguồn/Bloom và chất lượng nhiễu. Chưa đạt nếu thiếu bằng chứng kiểm thử thực tế.
