# Vì sao hệ thống dùng hai kho dữ liệu và tác vụ nền một tiến trình

Trang này dành cho người cần hiểu phương án kiến trúc để phục vụ triển khai. Phương án kiến trúc đã được giảng viên hướng dẫn chốt; [SRS v1.4](../specifications/SRS.md) và [kiến trúc v1.3](../specifications/SYSTEM_ARCHITECTURE.md) giữ các ràng buộc chi tiết.

## Bài toán nằm trong phạm vi nào?

Người dùng chính là giảng viên đại học/cao đẳng. Giảng viên cung cấp đề cương, bài giảng hoặc giáo trình có văn bản đọc được. Hệ thống sinh **câu hỏi mới và đáp án** từ ngữ cảnh truy xuất trong chính học liệu được chọn. Giảng viên kiểm tra và duyệt trước khi dùng đề.

Đề cũ và câu đã sinh được lưu để quản lý, sửa, sao chép và so trùng nội bộ. Chúng không trở thành nguồn sinh câu hỏi. Chấm điểm tự động, OCR scan, tích hợp LMS, câu hỏi phụ thuộc hình ảnh phức tạp và phân cấp tiểu học/THCS/THPT nằm ngoài bản hiện tại. Gemini Developer API Free Tier là dịch vụ AI dự kiến; hệ thống không fine-tune, chạy LLM local hoặc tự chuyển sang API trả phí.

## Hai luồng của ứng dụng

```mermaid
flowchart LR
    A[Giảng viên tải học liệu] --> B[Trích xuất và chia chunks]
    B --> C[(PostgreSQL: văn bản, vị trí, nghiệp vụ)]
    B --> D[Gemini embedding]
    D --> E[(ChromaDB: vector và metadata)]
    F[Giảng viên cấu hình đề] --> G[Truy xuất theo chủ đề]
    C --> G
    E --> G
    G --> H[Gemini sinh câu hỏi]
    H --> I[Hậu kiểm và lưu nháp]
    I --> J[Giảng viên duyệt]
    J --> K[Xuất PDF/DOCX]
```

PostgreSQL giữ người dùng, tài liệu, text chunk, job, đề, câu hỏi, đáp án và bằng chứng. ChromaDB giữ vector để tìm đoạn gần nghĩa. Mỗi vector dùng ID của `document_chunks.id`; metadata còn có owner và document. Vì thế nguồn trích dẫn có thể tìm lại ở PostgreSQL, ngay cả khi cần dựng lại chỉ mục vector.

## Vì sao không dùng số chunks làm điều kiện đủ kiến thức?

Số chunks phản ánh độ dài và cách chia văn bản. Một tài liệu ngắn có thể chứa một định nghĩa đủ để tạo câu hỏi hợp lệ. Một tài liệu dài nhiều chunks vẫn có thể không phù hợp với chủ đề mà giảng viên yêu cầu. Vì vậy hệ thống chỉ dùng ngưỡng kỹ thuật cho khả năng trích xuất và tính toàn vẹn index. Giảng viên quyết định học liệu có phù hợp mục tiêu kiểm tra hay không.

Chunking vẫn cần thiết. Nó giữ một đoạn đủ ngắn để truy xuất, ghi offset và liên kết câu hỏi về nguồn. Khi Chroma thiếu vector trong khi PostgreSQL còn chunk, lỗi là `INDEX_INCONSISTENT`. Khi index hợp lệ nhưng chưa tìm được đoạn phù hợp cho yêu cầu hiện tại, lỗi là `CONTEXT_NOT_FOUND`. Hai tình huống dẫn đến hai cách xử lý khác nhau.

## Vì sao job chạy trong backend?

Demo dự kiến dùng FastAPI `BackgroundTasks`, một backend instance và `workers=1`. PostgreSQL lưu trạng thái, số câu hợp lệ và checkpoint sau mỗi batch. Cách này giữ phạm vi triển khai vừa với đồ án và cho phép giao diện theo dõi job qua polling.

Đánh đổi là hàng chờ nằm trong bộ nhớ và không tự phục hồi sau restart. Backend đối chiếu dữ liệu đã lưu, gắn `PROCESS_INTERRUPTED` cho phần chưa xong và để giảng viên chủ động thử lại. Không có worker riêng, lease hoặc cơ chế tự tiếp tục job cũ trong phương án hiện tại. Nếu sau này cần nhiều instance hoặc độ bền hàng chờ cao hơn, đó là một quyết định kiến trúc mới cần kiểm chứng.

## Hệ quả đối với chất lượng và chi phí

Gemini nhận text đã chọn, không nhận toàn bộ giáo trình mỗi lần. Rate limit thực tế phụ thuộc project, model và API; không thể lấy một con số cố định làm cam kết. Việc batch câu hỏi giảm số lượt gọi trong một số trường hợp, nhưng token budget, repair, retry và sinh bổ sung có thể làm số lượt tăng. Các mục tiêu thời gian trong SRS chỉ được xác nhận bằng đo thử có ghi quota và lỗi.

Xem [giải thích RAG và Bloom](rag-bloom-and-review.md) để hiểu cách chọn căn cứ. Xem [hướng dẫn job](../how-to/run-generation-job.md) khi chuyển từ quyết định kiến trúc sang triển khai.
