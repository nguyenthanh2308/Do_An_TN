# Triển khai chia đoạn và lập chỉ mục một tài liệu

Dùng hướng dẫn này khi kiểm tra luồng upload/retry học liệu. Mục tiêu là đưa tài liệu đọc được đến `READY`, với mỗi chunk truy ngược được vị trí trong văn bản gốc. Bản triển khai đã chạy được trên [OS.pdf 185 trang](../reports/history/OS_PDF_TEST_REPORT_20261023.md); các yêu cầu chưa đạt được ghi riêng, không coi một lần READY là nghiệm thu benchmark.

## Điều kiện trước khi làm

Bạn cần quyền truy cập backend, PostgreSQL, ChromaDB và Gemini embedding theo project thử nghiệm. Kiểm tra model hỗ trợ embedding 768 chiều và còn điều kiện Free Tier. Xem [cấu hình](../reference/configuration.md) trước khi chọn model.

## Các bước

1. Nhận tệp PDF, DOCX hoặc TXT tối đa 20 MiB. Xác thực người tải lên và kiểm tra định dạng, MIME/chữ ký áp dụng được. Tạo hàng `documents` ở `PROCESSING` trước khi trả HTTP `202`.
2. Trích xuất văn bản theo đúng thứ tự của tài liệu. Giữ bản văn dùng làm bằng chứng không bị chuẩn hóa mất dấu hay gộp khoảng trắng. Nếu có dưới 100 ký tự không trắng, đặt `EXTRACTION_FAILED` và dừng; không dùng OCR.
3. Chia văn bản theo đoạn, rồi câu, rồi từ khi cần. Nhắm khoảng 800 token mỗi chunk và overlap khoảng 150 token. Tài liệu ngắn được giữ thành một chunk; không tạo thêm chunk giả để đạt một ngưỡng số lượng.
4. Ghi `document_id`, `chunk_index`, text, `char_start`, `char_end`, trang nếu có, checksum và cờ `token_count_is_estimate`. Offset Unicode tính trên chuỗi gốc đã lưu, đầu bao gồm và cuối không bao gồm. Không dùng offset byte hoặc UTF-16 của JavaScript để so trích dẫn.
5. Commit manifest chunk/page count trước lượt gọi provider để giữ UUID/offset khi lỗi. Bản hiện tại vẫn dùng heuristic token; chưa có xác nhận tokenizer/model cho mọi chunk. Yêu cầu đếm token tương thích model, chia tiếp khi quá trần hoặc trả `TOKEN_BUDGET_UNVERIFIED` là khoảng thiếu theo SRS, chưa được đánh dấu đã đạt.
6. Gọi synchronous `batchEmbedContents` theo lô mặc định 8 đầu vào; điều phối ngân sách 80 đầu vào/24.000 token ước lượng mỗi phút. Đây là ngân sách ứng dụng, không phải quota Google cam kết. Kiểm tra số lượng vector, đủ 768 chiều, số hữu hạn và khác vector 0. Cache thành công theo hash nội dung/model/dimension để tránh gọi lại. Upsert Chroma với vector ID của chunk và metadata `document_id`, `owner_id`, `chunk_id`, `chunk_index`, checksum; commit mỗi lô. Không giữ transaction PostgreSQL trong thời gian chờ quota.
7. Đối chiếu tập chunk trong PostgreSQL với vector cùng model/index version. Chỉ đặt `READY` nếu không còn thiếu vector. Ghi `indexed_at` sau khi vector tương ứng đã được lưu.

## Kiểm tra kết quả

Chọn một chunk bất kỳ và đọc lại đúng đoạn `text[char_start:char_end]` từ văn bản gốc lưu trên server. Truy vấn Chroma với cả `owner_id` và `document_id`; ID kết quả phải tìm được ở `document_chunks`. Kiểm tra lại với tài liệu một chunk và tài liệu nhiều chương. Không dùng số chunks để suy luận học liệu có đủ kiến thức hay không.

## Khi có lỗi

| Biểu hiện | Hành động |
| --- | --- |
| PDF scan không trích xuất được chữ | Đặt `EXTRACTION_FAILED`; yêu cầu bản có text layer. |
| Có chunk trong PostgreSQL nhưng thiếu vector | Đặt `ERROR` với mã lỗi thích hợp; cho giảng viên dùng `retry-index`. Upsert theo `chunk_id` để tránh nhân đôi. |
| Lỗi ở lô embedding giữa chừng | Giữ manifest, cache và các vector đã upsert; retry chỉ chạy phần thiếu, không xóa rồi tạo lại toàn bộ UUID. |
| `429` tạm thời | Tôn trọng `Retry-After`/`RetryInfo`; không có hint thì embedding chờ tối thiểu 60 s; tối đa 3 retry sau lượt đầu. Không tạo key mới hoặc chuyển trả phí để lách quota. |
| Hết quota ngày | Dừng với `PROVIDER_QUOTA_EXHAUSTED`, giữ checkpoint và thử lại khi quota phục hồi. Chưa thử cạn quota ngày thật trong benchmark. |
| Model/dimension hoặc nội dung manifest thay đổi | Retry in-place bị từ chối với `CHUNK_MANIFEST_MISMATCH`. Cần kế hoạch migration/index version rõ và bảo toàn nguồn đã tham chiếu, không trộn vector hoặc tự xóa chunk cũ. |
| Backend restart giữa lúc `PROCESSING` | Chuyển `ERROR` với `PROCESS_INTERRUPTED`; chờ thao tác thử lại chủ động. |
| Offset không khớp text | Dừng nhận nguồn trích dẫn từ chunk đó; sửa bước trích xuất/ánh xạ offset trước khi đặt `READY`. |

Hợp đồng dữ liệu nằm ở [mô hình dữ liệu](../reference/data-model.md). Lý do giữ hai kho lưu trữ ở [giải thích kiến trúc](../explanation/system-boundaries-and-architecture.md).

Khi chuẩn bị sinh câu hỏi, backend phân tích toàn tài liệu để loại mục lục/câu hỏi ôn tập khỏi context. Chunks gốc và offset không bị sửa; không dùng số lượng chunk để quyết định tài liệu có đủ kiến thức. Cách nhận diện heading là heuristic, cần kiểm tra nguồn khi dùng giáo trình có bố cục khác.
