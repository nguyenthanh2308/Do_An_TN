# Soát nội dung bản QA — chỉ cho phép thử cơ chế xuất file

Bản sinh 13/20 câu chưa đạt nghiệm thu nội dung. Cho phép thao tác REVIEWED tạm thời trên tài khoản QA để kiểm tra tải PDF/DOCX; sau đó phải trả DRAFT. Đây không phải giảng viên xác nhận dùng đề thi thật.

| Câu cuối cùng | Nhận xét |
| --- | --- |
| 1 | Đáp án đủ ba thành phần theo nguồn; Remember phù hợp. |
| 2 | Một số nhiễu mô tả cơ chế xác thực/phân quyền có thể đúng trong hệ thống cụ thể; câu hỏi rộng, tính duy nhất yếu. |
| 3 | Đáp án định danh đúng; nhiễu tăng tốc truy vấn có thể đúng về hệ quả triển khai PK. Cần hỏi vai trò định danh cơ bản. |
| 4 | Các enum vòng đời là quy ước riêng; stem đang hỏi tác vụ nền nói chung nên nhiều phương án có thể hợp lệ. |
| 5 | Nội dung đúng nguồn, nhưng nhận biết hai thành phần RAG phù hợp Remember hơn Understand. |
| 6 | Đáp án và Remember phù hợp; nhiễu khá dễ. |
| 7 | Căn cứ đúng nhưng đáp án giải thích chưa rõ việc gọi trực tiếp API; nhiễu yếu. |
| 8 | Định nghĩa CHECK đúng; nên Remember thay vì Understand. |
| 9 | Nguồn quy định giảng viên phê duyệt, không chứng minh giảng viên chịu toàn bộ trách nhiệm đối với lỗi nội dung do model sinh. Câu hỏi trách nhiệm chất lượng quá rộng. |
| 10 | Cụm 'theo cơ chế đã mô tả' chưa xác định rõ chính sách của hệ thống trong đề; cần biên tập để tự đủ. |
| 11 | Tạo thêm yêu cầu 2 câu phù hợp nguồn, nhưng chưa giải quyết cách ghép thành một đề 20 câu; điều kiện chỉ xuất đủ 20 không phải hành vi hiện tại. |
| 12 | Nguyên nhân không thống nhất embedding đúng; tình huống mô tả đang so sánh cosine giữa vector 1536 và 768 chiều là không thực hiện được. Cần mô tả lỗi kích thước khi cố so sánh. |
| 13 | HTTP 409 phù hợp tình huống; có lỗi lặp 'yêu cầu yêu cầu', cần biên tập. |

Kiểm tra quote/chunk/offset và một cờ đáp án đúng chỉ là kiểm tra kỹ thuật, chưa giải quyết các lỗi trên.
