# Chạy hệ thống sinh đề thi trên Windows

Hệ thống gồm backend FastAPI và frontend Next.js. PostgreSQL lưu dữ liệu nghiệp vụ; ChromaDB chạy cùng backend để lập chỉ mục học liệu. Cần Internet và Gemini API key cho embedding, sinh câu hỏi. Groq là tuyến sinh dự phòng tùy chọn. Không cần cài Ollama hoặc Chroma server riêng.

## 1. Chạy trên máy đã cài đặt

Trước khi chạy, mở PostgreSQL và kiểm tra dự án đã có `.env`, `backend/.venv`, `frontend/node_modules` và database đã migration. Mở **hai cửa sổ PowerShell**.

**Cửa sổ backend:**

```powershell
Set-Location C:\Users\MSI\Do_An_TN\backend
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

**Cửa sổ frontend:**

```powershell
Set-Location C:\Users\MSI\Do_An_TN\frontend
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1"
npm.cmd run dev -- --hostname localhost --port 3000
```

Mở [giao diện](http://localhost:3000). Dùng `Ctrl+C` ở từng cửa sổ để dừng. Không dùng `--reload` hoặc chạy hai backend cùng database khi job đang sinh đề; việc khởi động lại có thể ngắt job nền.

## 2. Kiểm tra BE và FE đã kết nối

- Mở [health](http://localhost:8000/health). Kết quả cần có `status=healthy` và `database=connected`.
- Mở [Swagger](http://localhost:8000/docs) để xem API.
- Đăng nhập trên [frontend](http://localhost:3000). Nếu thấy `Failed to fetch`, kiểm tra backend còn chạy và frontend gọi đúng `http://localhost:8000/api/v1`.

Health chỉ kiểm tra dịch vụ và database. Muốn kiểm tra cấu hình AI mà không tiêu thụ quota:

```powershell
Set-Location C:\Users\MSI\Do_An_TN
.\backend\.venv\Scripts\python.exe scripts\check_ai_demo.py
```

## 3. Cài đặt lần đầu trên máy khác

Thực hiện mục này **một lần** sau khi clone. Nếu đã có dữ liệu trên máy hiện tại, giữ nguyên `.env`, database và thư mục lưu trữ.

1. Cài Python 3.12 trở lên, Node.js 20.9 trở lên và PostgreSQL. Tạo hai database riêng cho ứng dụng và kiểm thử, ví dụ `do_an_tn` và `do_an_tn_test`.
2. Từ thư mục dự án, tạo môi trường Python và cài dependencies:

   ```powershell
   Set-Location C:\Users\MSI\Do_An_TN
   py -3.13 -m venv backend\.venv
   .\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   ```

   Nếu chỉ có Python 3.12, thay `py -3.13` bằng `py -3.12`. Nếu virtualenv không có pip, dùng `uv pip install --python .\backend\.venv\Scripts\python.exe -r backend\requirements.txt`.

3. Chỉ tạo `.env` khi chưa có, rồi điền giá trị thật trên máy:

   ```powershell
   if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
   notepad .env
   ```

   Cấu hình `DATABASE_URL`, `TEST_DATABASE_URL` (hai database **khác nhau**), `JWT_SECRET` tối thiểu 32 ký tự và `GEMINI_API_KEY`. `GROQ_API_KEY` là tùy chọn. Không đưa khóa AI hoặc JWT vào biến `NEXT_PUBLIC_*`. Nếu mật khẩu PostgreSQL có ký tự đặc biệt, mã hóa nó trong URL. Xem [cấu hình chi tiết](Document/reference/configuration.md).

   Cấu hình trên máy thử hiện dùng Gemini cho sinh câu và embedding. Đọc hướng dẫn để xem cách cấu hình kiểm chứng lời giải. [Cấu hình backend](Document/reference/configuration.md)

4. Với **database ứng dụng mới, chưa có bảng**, chạy migration:

   ```powershell
   Set-Location C:\Users\MSI\Do_An_TN\backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m alembic current
   ```

   Nếu database cũ đã có bảng nhưng Alembic báo `already exists`, dừng để đối chiếu schema. Không xóa bảng hoặc `stamp head` để bỏ qua lỗi.

   Bản chọn nhiều học liệu cần revision `0002`. Với database đang ở `0001`, sao lưu trước rồi chạy `alembic upgrade head`. Migration chỉ thêm hai bảng liên kết và giữ dữ liệu cũ. Máy hiện tại đã được nâng và đối chiếu dữ liệu; không cần chạy lại để test tay.

5. Chỉ khi chưa có admin, tạo tài khoản đầu tiên. Lệnh sẽ hỏi mật khẩu ở chế độ nhập ẩn:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 -m app.cli.bootstrap_admin
   ```

6. Cài frontend, rồi quay lại [mục chạy hệ thống](#1-chạy-trên-máy-đã-cài-đặt):

   ```powershell
   Set-Location C:\Users\MSI\Do_An_TN\frontend
   npm.cmd ci
   ```

## 4. Test tay một đề thi

1. Admin đăng nhập và cấp tài khoản giảng viên; giảng viên đổi mật khẩu tạm thời rồi đăng nhập lại.
2. Giảng viên tải học liệu TXT, DOCX hoặc PDF có lớp chữ (tối đa 20 MiB); chờ trạng thái `READY`.
3. Mở **Tạo đề thi**, đánh dấu một hoặc nhiều học liệu `READY` (tối đa 20), chọn số câu và tỷ lệ Bloom tổng 100%. Chọn `BALANCED` cho môn có vận dụng/bài tập hoặc `THEORY` cho môn thiên về lý thuyết. Mặc định là trắc nghiệm bốn phương án; job mới không có câu điền khuyết.
4. Theo dõi job. Mở đề để đối chiếu câu hỏi, đáp án, mức Bloom và từng chứng cứ có tên tài liệu nguồn. Kiểm tra câu hỏi tự đủ dữ kiện khi thí sinh không được mở tài liệu.
5. Chỉ bấm **Duyệt đề** sau khi kiểm tra. Tải PDF/DOCX khi đề ở trạng thái `REVIEWED`; file đề cho thí sinh không chứa đáp án hoặc nguồn.

Hệ thống chỉ dùng các nguồn bạn đã đánh dấu. Đoạn giảng giải dưới “Gợi ý nghiên cứu” được phép dùng; câu hỏi, phương án và đáp án mẫu có sẵn vẫn bị loại. Nhiều nguồn hơn không tự bảo đảm đủ câu hoặc đúng Bloom.

Để thử các nhánh lỗi và phân quyền, dùng [checklist test tay](Document/how-to/manual-test.md). `SUCCEEDED` chỉ nói job qua kiểm tra kỹ thuật, không chứng minh mọi câu đúng về chuyên môn.

## 5. Build frontend khi cần kiểm tra bản phát hành

Dừng frontend dev trước. URL API được đưa vào lúc build, nên build lại nếu đổi URL:

```powershell
Set-Location C:\Users\MSI\Do_An_TN\frontend
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1"
npm.cmd run build
npm.cmd run start -- --hostname localhost --port 3000
```

## 6. Khi gặp lỗi

| Dấu hiệu | Kiểm tra trước |
| --- | --- |
| Backend không kết nối PostgreSQL | Dịch vụ PostgreSQL, `DATABASE_URL`, tên database và mật khẩu trong `.env` |
| Cổng 8000/3000 đã dùng | Dừng đúng tiến trình đang chiếm cổng; frontend cần ở cổng 3000 theo CORS hiện tại |
| `Failed to fetch` | Health backend và `NEXT_PUBLIC_API_URL` của frontend |
| Học liệu mãi `PROCESSING` | Làm mới danh sách, xem terminal backend và quota embedding; PDF scan không có chữ không được OCR |
| `429` hoặc `PROVIDER_QUOTA_EXHAUSTED` | Kiểm tra hạn mức của model; Groq không thay thế quota embedding Gemini |
| `MULTI_DOCUMENT_BUDGET_TOO_SMALL` | Giảm số tài liệu đang chọn hoặc dùng phần học liệu gọn hơn; không tự kết luận thiếu kiến thức từ số chunk |
| Job sinh thiếu câu dù model HTTP 200 | Kiểm tra lý do loại câu, căn cứ và ma trận; HTTP 200 không chứng minh đáp án/Bloom đạt |
| `SOURCE_FACT_CONFLICT` | Kiểm tra chi tiết nguồn bị mâu thuẫn; hệ thống không tự sửa học liệu để chọn đáp án |
| Không tải được đề | Đề phải ở `REVIEWED`; sửa câu sẽ đưa đề về `DRAFT` |
| Admin đã tạo với email không có `@` | Chạy lệnh sửa email bên dưới, rồi đăng nhập bằng email mới |

Nếu bản cũ đã tạo admin với email như `admin`, mở PowerShell và chạy:

```powershell
Set-Location C:\Users\MSI\Do_An_TN\backend
.\.venv\Scripts\python.exe -X utf8 -m app.cli.repair_admin_email
```

Nhập email hợp lệ và **mật khẩu admin đã tạo** khi được hỏi. Lệnh chỉ sửa email của đúng một admin có email cũ không hợp lệ, giữ nguyên tài khoản và mật khẩu; mật khẩu được nhập ẩn. Không sửa trực tiếp bảng `users` trong pgAdmin.

**Không chạy pytest trên database ứng dụng hoặc database test đang có dữ liệu cần giữ.** Một số fixture xóa bảng dữ liệu trong database test. Xem [cách chuẩn bị demo](Document/how-to/prepare-ai-demo.md) nếu cần gọi model thật.

Trong worker APIVN, chế độ chuẩn có mỗi nhóm tối đa 4 câu cơ bản, 2 câu Khá hoặc 1 câu Giỏi; chế độ FAST dùng tối đa 4/3/2 câu tương ứng; giới hạn còn giảm theo `APIVN_BATCH_SIZE`. Cấu hình mẫu sinh tối đa hai nhóm câu song song (`APIVN_GENERATION_CONCURRENCY=2`, cho phép 1–3), cùng dùng ngân sách RPM/TPM trong `.env`. Máy thử hiện đặt concurrency 3, ngân sách ứng dụng 6 RPM/45.000 TPM; cấu hình mặc định vẫn bảo thủ hơn. Đây không phải quota tài khoản đã được xác nhận. Kiểm chứng claim chia tối đa 5 câu/nhóm và tối đa hai nhóm đồng thời trong cùng semaphore; kiểm chứng đáp án/Bloom vẫn giữ đầy đủ. Hai lượt cuối có câu Giỏi: 15/15 nhưng đề 20 chỉ được19/20; vẫn còn vấn đề học thuật và thời gian dài. Xem bằng chứng trước khi dùng để thi. Mỗi request có giới hạn tổng 100 giây; tuyến sinh thử tối đa hai lần (`APIVN_WALL_TIMEOUT_SECONDS`, `APIVN_REQUEST_ATTEMPTS`). Giảm concurrency về 1 nếu nhà cung cấp giới hạn lượt đồng thời. Khởi động lại backend sau khi đổi cấu hình. Các thông số này không tăng quota của tài khoản và không bảo đảm mọi đề đều đủ câu. Xem số đo thực tế trong [báo cáo benchmark](Document/reports/BENCHMARK_REPORT.md).

## Tài liệu đồ án

Bắt đầu tại [trang đọc tài liệu](Document/README.md). Báo cáo hiện tại phân biệt phần đã code, đã test và chất lượng còn mở; không coi README này là bằng chứng đồ án đã nghiệm thu.

### Chọn chế độ tạo nhanh

Trong **Tạo đề thi → Chế độ tạo đề**, chọn **Tạo nhanh — có câu Giỏi (50/30/20)**. Hệ thống đặt 50% Trung bình, 30% Khá, 20% Giỏi và khóa thanh tỷ lệ; vẫn có Apply/Analyze và Evaluate (Create chỉ cho tự luận). Chọn **Theo ma trận tùy chỉnh** để dùng lại các mức Khá/Giỏi.

FAST gom bước kiểm chứng trên APIVN, giữ kiểm tra đáp án/nguồn và trùng câu. Đề vẫn là DRAFT, cần giảng viên soát trước khi duyệt. Tốc độ phụ thuộc model, quota và chất lượng nguồn; xem [benchmark](Document/reports/BENCHMARK_REPORT.md). Không cần thêm API key hoặc thay gói thanh toán.
