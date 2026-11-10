# Bổ sung đặc tả: đề thi từ nhiều học liệu — 05/11/2026

Chủ dự án yêu cầu chọn nhiều học liệu để tạo một đề 10 hoặc 20 câu. Bổ sung này áp dụng cùng SRS nền và các thay đổi trước đó. Không suy ra việc giảng viên hướng dẫn đã duyệt lại tài liệu.

## Phạm vi và đầu vào

- Giảng viên chọn từ 1 đến 20 học liệu thuộc tài khoản của mình, chưa xóa và có trạng thái READY.
- API nhận một trong hai dạng: `document_id` cho yêu cầu cũ, hoặc `document_ids` là danh sách UUID không rỗng, không trùng.
- Số câu vẫn từ 1 đến 50. Dạng câu, profile và ma trận Bloom giữ nguyên yêu cầu đã chọn.
- Backend chuẩn hóa tập UUID theo thứ tự xác định. Đảo thứ tự cùng tập nguồn không tạo yêu cầu khác khi dùng cùng Idempotency-Key.
- Yêu cầu chứa nguồn không thuộc tài khoản trả lỗi chung 404. Nguồn chưa READY trả 409. Đầu vào rỗng, trùng, quá giới hạn hoặc đồng thời hai dạng trả 422.

## Truy xuất và sinh câu

Chỉ truy xuất trong tập tài liệu được chọn. Kiểm tra chủ sở hữu, trạng thái và tính nhất quán chỉ mục của mọi tài liệu trước khi gọi model. Một nguồn lỗi không được âm thầm thay bằng nguồn ngoài danh sách.

Chính sách loại mục lục, câu ôn tập và bài tập có sẵn chạy riêng trên từng tài liệu. Vị trí ký tự của hai tài liệu không dùng chung hệ tọa độ. Danh mục evidence liên kết về đúng chunk và tài liệu.

Theo xác nhận tiếp theo của chủ dự án ngày 05/11/2026, chỉ các đoạn giảng giải có mệnh đề dưới tiêu đề rõ ràng “Gợi ý nghiên cứu” được mở lại trong phần ôn tập. Câu hỏi, chỉ dẫn làm bài, phương án A/B/C/D, nhãn đáp án/lời giải và các đoạn trả lời mẫu tiếp theo vẫn bị loại. Không mở toàn bộ phần ôn tập. Chính sách và offset được lưu để đối chiếu.

Nếu câu sinh ra tự thừa nhận nguồn có chi tiết sai hoặc mâu thuẫn nhưng vẫn dùng chi tiết đó để chấm đáp án, backend loại câu với `SOURCE_FACT_CONFLICT`. Không tự sửa học liệu hoặc quote. Chốt này chỉ phát hiện dấu hiệu được nêu rõ, không phải bộ kiểm chứng mọi sự kiện.

Ngân sách ngữ cảnh dùng chung cho đề. Phân bổ theo tài liệu và chương để một tài liệu dài không chiếm toàn bộ cửa sổ. Nếu không thể giữ một đoạn nguyên vẹn từ mỗi nguồn đã chọn, báo `MULTI_DOCUMENT_BUDGET_TOO_SMALL`. Không cắt ngang quote để ép vừa.

Một câu có thể dùng một hoặc nhiều nguồn được chọn khi các mệnh đề liên quan hỗ trợ đáp án. Không buộc ghép các nguồn không liên quan vào một câu. Không dùng số chunk để kết luận học liệu đủ kiến thức. Không hạ ma trận, lấy câu từ đề cũ hoặc ngân hàng câu hỏi để bù số lượng.

Theo lựa chọn tiếp theo của chủ dự án, máy thử cố định Claude qua 9Router cho bước kiểm chứng: `GENERATION_REVIEW_PROVIDER=ninerouter`. Cấu hình mặc định của mã nguồn là `same` để tương thích. Request kiểm chứng MCQ/TRUE_FALSE giấu đáp án đề xuất, lời giải và nhãn Bloom. Generation vẫn có thể dùng tuyến dự phòng đã cấu hình; điều đó không đổi giám khảo. Lỗi mạng, quota, auth hoặc ngân sách giám khảo dừng an toàn, giữ peer đã kiểm chứng và không nhận ứng viên chưa được kiểm chứng.

## Lưu trữ và chứng cứ

- `job_documents` lưu tập nguồn của job; `exam_documents` lưu tập nguồn của đề, kể cả nguồn cuối cùng chưa được trích.
- Khóa ngoại giữ liên kết tài liệu. Trường `document_id` cũ vẫn được giữ làm nguồn chính để tương thích dữ liệu trước đó.
- Migration chỉ thêm hai bảng, chỉ mục và liên kết nguồn chính cho dữ liệu cũ. Không sửa nội dung, hash yêu cầu hoặc cột cũ.
- Chi tiết đề trả `document_ids` và `selected_documents`. Mỗi source trả thêm `document_id`, `document_title` cùng quote, chunk và offset cũ.
- Sao chép đề giữ toàn bộ tập nguồn. Xóa mềm nguồn lịch sử không xóa quote đã lưu.
- Không xóa mềm hoặc lập chỉ mục lại một nguồn khi nó đang được job QUEUED/RUNNING sử dụng. Tạo job và các thao tác này khóa cùng hàng tài liệu để tránh tranh chấp.

## Tiêu chí chấp nhận

1. Tạo đề từ hai hoặc nhiều tài liệu qua giao diện; POST chứa đúng tập đã chọn và ma trận ban đầu.
2. Nguồn của mọi câu là tập con của các tài liệu đã chọn; quote khớp chính xác trong chunk của chính tài liệu đó.
3. Tài liệu cùng chương hoặc cùng offset 0 không làm lẫn văn bản. Chỉ đoạn giảng giải được cho phép mới mở lại; câu hỏi và đáp án mẫu vẫn bị loại, kể cả nhãn đáp án nằm giữa đoạn.
4. Sai owner, nguồn xóa/chưa READY và chỉ mục thiếu bị chặn trước sinh. Ngân sách thiếu có lỗi cụ thể.
5. Job và đề lưu đủ liên kết; clone giữ liên kết; đọc đề cũ một nguồn vẫn hoạt động.
6. Tên nguồn hiển thị tại từng chứng cứ. Báo cáo thử nghiệm phân biệt nguồn đã chọn và nguồn thực tế được dùng.
7. Kiểm chứng nội dung, DRAFT → giảng viên duyệt và gate xuất PDF/DOCX tiếp tục áp dụng. Chọn nhiều nguồn không tự bảo đảm đúng đáp án, Bloom hoặc đủ số câu.
8. Đo lại 10 và 20 câu bằng FE/BE/model thật. Chỉ báo đạt số lượng, thời gian hoặc chất lượng khi có bằng chứng tương ứng.
9. Khi cố định giám khảo, generation chuyển provider vẫn dùng giám khảo đã chọn. Lỗi giám khảo không kích hoạt đổi giám khảo hoặc gán cooldown cho provider sinh câu; câu đã được kiểm chứng trước đó được giữ.

## Đối chiếu

Tra cứu [API](../../reference/api-contract.md), [dữ liệu](../../reference/data-model.md), [hợp đồng câu hỏi](../../reference/question-contract.md). Trạng thái kiểm thử được ghi riêng trong báo cáo; đặc tả này không phải bằng chứng benchmark.
