# Chuẩn bị Gemini/Groq trước buổi demo

Dùng hướng dẫn này để giảm lỗi quota khi trình diễn. Cần có backend đã cài dependencies và khóa hợp lệ trong `.env`. Không có bước nào bảo đảm Free Tier luôn sẵn sàng hoặc bảo đảm nội dung AI đúng.

## Trước buổi demo

1. Mở Google AI Studio → Rate limits, chọn đúng project và model. Xem GroqCloud → Limits cho đúng organization. Không gửi ảnh có khóa API.
2. Giữ Gemini làm generation chính và `gemini-embedding-001` làm embedding. Đặt `GROQ_API_KEY` trong `.env` ở server; không gửi xuống frontend. `GENERATION_FALLBACK_ENABLED=true` bật provider dự phòng.
   Khởi động lại backend chuẩn để nạp mã/cấu hình mới. Server QA 8002 và script chèn lỗi primary chỉ phục vụ kiểm thử, không dùng làm cấu hình demo. Không khởi động thêm worker cùng DB khi còn job RUNNING vì startup có bước đối chiếu job bị gián đoạn.
3. Cài dependencies backend sau cập nhật: thêm `tiktoken==0.14.0` để tính ngân sách GPT-OSS. Nạp tokenizer trước demo bằng lệnh dưới. Đây là bảng tokenizer nhỏ, không phải trọng số model local.

   ```powershell
   cd C:\Users\MSI\Do_An_TN
   .\backend\.venv\Scripts\python.exe -c "import tiktoken; print(tiktoken.get_encoding('o200k_harmony').name)"
   ```

4. Upload/index học liệu trước buổi demo. Chỉ bắt đầu sinh đề khi tài liệu READY. OS.pdf 185 trang đã cần khoảng 7 phút 23 giây để index trong phép thử; không đặt việc index cả giáo trình vào đoạn demo ngắn.
5. Chạy preflight từ thư mục dự án. Mặc định chỉ đọc cấu hình; thêm `--probe` sẽ tiêu thụ một request nhỏ mỗi provider đã cấu hình.

   ```powershell
   .\backend\.venv\Scripts\python.exe scripts\check_ai_demo.py
   .\backend\.venv\Scripts\python.exe scripts\check_ai_demo.py --probe
   ```

6. Kiểm tra hai dòng probe có HTTP 200. Script không truy vấn được quota Gemini hiện tại chỉ bằng API key; trường `quota_snapshot` là ảnh tham chiếu ngày 23/10, không phải số dư live. Không dùng probe nhỏ để kết luận đề 20 câu sẽ hoàn tất trong 30 giây.
7. Dừng benchmark/stress test và các ứng dụng khác dùng chung project/tổ chức. Sau lượt thử tốn nhiều token, chừa tối thiểu 60 giây trước demo; nếu provider còn trả `Retry-After` dài hơn, chờ theo giá trị đó.

## Tính ngân sách theo ảnh ngày 23/10/2026

| Tác vụ/model | RPM | TPM | RPD | TPD | Nguồn |
| --- | ---: | ---: | ---: | ---: | --- |
| Gemini 3.5 Flash Lite generation | 15 | 250.000 input token/phút | 500 | Chưa có trong ảnh | Ảnh project của người dùng |
| Gemini Embedding 1 | 100 | 30.000 | 1.000 | Chưa có trong ảnh | Ảnh project; mức dùng RPD hiển thị “–”, không phải 0 |
| Groq GPT-OSS 120B generation | 30 | 8.000 | 1.000 | 200.000 | Ảnh organization; header thật xác nhận TPM/RPD |

Ảnh Gemini hiển thị generation 6/15 RPM, 201,26K/250K TPM và 52/500 RPD. 201,26K tương đương khoảng 80,5% mức token/phút trong ảnh, không phải dùng hết 80,5% quota ngày. Các giá trị thay đổi theo cửa sổ và request tiếp theo. [Ảnh được giữ tại evidence](../evidence/groq-fallback-20261023/gemini-quota-20261023.png).

Ví dụ tính kế hoạch, không phải năng lực bảo đảm: tại mốc 52/500 còn 448 request generation trong ngày. Nếu một đề dùng đúng 4 request thì thương số là 112 đề; nếu dùng 8 request thì là 56 đề. Repair/retry/sinh bổ sung và client khác làm giảm các số này. Không dùng phép chia RPD để kết luận demo không gặp TPM/RPM.

Với Groq, 200.000 token/ngày thường là ràng buộc cần theo dõi thêm; không suy ra có thể làm 1.000 đề từ 1.000 request/ngày. Đọc `provider_events.total_tokens` sau các ca mẫu để tính token/đề. Pacing hiện dùng tổng token bảo thủ, không trừ cached token.

Quota Gemini áp dụng theo project, không theo từng key. RPD reset lúc 0 giờ Pacific theo [tài liệu Google](https://ai.google.dev/gemini-api/docs/rate-limits). Groq áp dụng ở cấp organization theo [tài liệu Groq](https://console.groq.com/docs/rate-limits). Không xoay key để cố vượt các giới hạn này.

## Trong buổi demo

1. Chạy một job tại một thời điểm. Chuẩn bị sẵn một đề đã được giảng viên kiểm tra làm phương án trình diễn khi nhà cung cấp lỗi; không gọi đề QA là đề đã nghiệm thu.
2. Khi nhận 429, giữ polling và chờ theo provider. Trạng thái RUNNING không chứng minh request bị treo; có thể đang đợi ngân sách token. UI hiện chưa hiển thị đầy đủ thời gian chờ nội bộ của pacer.
3. Nếu Gemini không dùng được sau retry, backend chỉ gửi phần thiếu sang Groq. Chuyển provider không bảo đảm nhanh hơn; Groq có ngân sách TPM nhỏ hơn nhiều.
4. Nếu cả hai lỗi, giữ đề nháp/câu đã lưu và báo lỗi rõ. Không tạo thêm nhiều job để thử liên tiếp; không nâng cấp trả phí tự động.
5. Đọc đáp án, nguồn và Bloom trước thao tác REVIEWED. Chỉ tải PDF/DOCX bản đề sau khi duyệt.

## Khi cần kiểm tra lỗi

Xem `checkpoint_json.provider_events` và `question_provenance` trong dữ liệu QA/vận hành được cấp quyền. Không in `.env`, Authorization header hoặc toàn bộ provider payload. Khi `provider_model=mixed`, dùng provenance từng slot để biết model thực tế.

Xem [báo cáo fallback](../reports/history/GROQ_FALLBACK_REPORT_20261023.md) để biết thời gian đã đo và chất lượng còn mở. Xem [cấu hình](../reference/configuration.md) để phân biệt ngân sách ứng dụng với quota nhà cung cấp.
