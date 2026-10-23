# Mô phỏng một đề thi có nguồn trên bản đặc tả

Bài học này dành cho người mới đọc đồ án. Bạn sẽ đi qua một trường hợp giả định, từ học liệu ngắn đến đề nháp có trích dẫn. Chưa cần backend, tài khoản Gemini hay lệnh API. Kết quả là một phiếu kiểm tra luồng để đối chiếu khi hệ thống được xây dựng.

## Chuẩn bị

Đọc [SRS mục F1–F5](../specifications/SRS.md) và mở [kiến trúc mục 4](../specifications/SYSTEM_ARCHITECTURE.md). Giả sử giảng viên sở hữu một tài liệu văn bản về môn học. Tài liệu có thể ngắn đến mức chỉ tạo một chunk; điều này không tự làm yêu cầu sinh đề thất bại.

Trên giấy, ghi ba dòng sau làm học liệu giả định:

> Mục A: Một hệ thống RAG truy xuất đoạn văn bản liên quan trước khi gọi mô hình sinh.  
> Mục B: Bằng chứng trích dẫn cho biết câu hỏi dựa vào đoạn nào.  
> Mục C: Giảng viên kiểm tra đáp án trước khi duyệt đề.

Các câu này chỉ minh họa quy trình. Chúng không phải dữ liệu kiểm thử chất lượng của đồ án.

## Bước 1: Theo dõi học liệu đến trạng thái READY

Đặt tên tài liệu và đánh dấu `PROCESSING` sau khi nhận upload. Hình dung backend trích xuất nguyên văn, chia chunk, ghi `document_chunks` và upsert vector vào ChromaDB. Chỉ ghi `READY` sau khi số chunk và vector khớp đúng model, kích thước 768 chiều.

Điểm kiểm tra: nếu dữ liệu quá ngắn dưới 100 ký tự không trắng, trạng thái là `EXTRACTION_FAILED`. Nếu có văn bản đủ điều kiện nhưng chỉ một chunk, việc lập chỉ mục vẫn hợp lệ. Tài liệu scan không có text layer không được OCR.

## Bước 2: Lập một yêu cầu sinh câu hỏi

Chọn tài liệu `READY`, yêu cầu 7 câu, loại `MCQ`, ngôn ngữ `vi` và tỷ lệ `trung_binh=40`, `kha=40`, `gioi=20`. Dùng quy tắc phần dư lớn nhất trong [kiến trúc mục 4.2](../specifications/SYSTEM_ARCHITECTURE.md): kế hoạch là 3/3/1 câu. Ghi một `Idempotency-Key` riêng cho lần gửi này.

Điểm kiểm tra: API dự kiến trả `202` và `job_id` sau khi đã lưu job `QUEUED`. Việc có `job_id` chưa có nghĩa AI đã tạo xong câu hỏi.

## Bước 3: Chọn căn cứ trước khi sinh

Đọc ba mục A–C như các chủ đề. Với mỗi chủ đề, hình dung hệ thống tìm ứng viên trên **toàn bộ** chunks thuộc tài liệu được chọn. Nếu số chunk ít hơn mức ứng viên, hệ thống xem xét tất cả. Sau đó hệ thống chọn context theo ngân sách token cho từng nhóm câu; nó không ép đủ ba chunk và không cắt nguồn chỉ để đạt số lượng cố định.

Điểm kiểm tra: một câu hỏi dựa trên mục B phải giữ `chunk_id` và trích dẫn nguyên văn từ mục B trong context đã gửi. Không lấy câu hỏi từ đề cũ hoặc ngân hàng câu hỏi.

## Bước 4: Đối chiếu một câu hỏi giả định

Giả sử AI đưa ra câu hỏi: “Bằng chứng trích dẫn trong hệ thống giúp xác định điều gì?” Đáp án dự kiến là “Đoạn tài liệu làm căn cứ”. Gắn câu hỏi với câu nguyên văn ở mục B và kiểm tra `evidence_quote`, `evidence_start`, `evidence_end` trên chunk đã gửi.

Điểm kiểm tra: khớp trích dẫn chỉ chứng minh đoạn văn có tồn tại. Giảng viên vẫn phải kiểm tra câu hỏi, đáp án, phương án nhiễu và bậc Bloom. Nếu không có căn cứ hợp lệ, câu hỏi không được nhận chỉ để đủ bảy câu.

## Bước 5: Đọc kết quả và duyệt

Nếu đủ bảy câu qua kiểm tra cấu trúc, nguồn và trùng lặp, job là `SUCCEEDED`. Nếu chỉ có một phần, job là `PARTIAL_FAILED` và phần câu hợp lệ được giữ. Đề được lưu là `DRAFT` trong cả hai trường hợp.

Giảng viên xem từng câu, đáp án và nguồn rồi xác nhận `REVIEWED`. Sau khi duyệt mới xuất PDF/DOCX của bản đề thi; file không có đáp án hay nguồn. Nếu sửa câu hỏi hoặc đáp án, đề trở lại `DRAFT` và cần duyệt lại. Bản nháp chỉ được xem trong giao diện/GET chi tiết, không tải thành file.

## Tự kiểm tra

Bạn đã hoàn thành bài học nếu giải thích được: vì sao một chunk vẫn dùng được, `QUEUED` khác `SUCCEEDED` thế nào, vì sao trích dẫn đúng chưa bảo đảm đáp án đúng, và vì sao sửa đề phải duyệt lại. Nếu muốn triển khai từng bước, chuyển sang [hướng dẫn lập chỉ mục](../how-to/index-a-document.md). Tra cứu trường và lỗi tại [hợp đồng API](../reference/api-contract.md).
