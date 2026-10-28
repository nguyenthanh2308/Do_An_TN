# Hệ thống sinh đề thi từ học liệu — RAG và LLM

Hướng dẫn chạy backend FastAPI và frontend Next.js trên Windows để kiểm thử thủ công.
Hệ thống sinh câu hỏi mới từ học liệu của giảng viên; không dùng ngân hàng câu hỏi.

Gemini là generation chính và cung cấp embedding. Groq là generation dự phòng nếu được cấu hình.
Chỉ dùng Free Tier/Free Plan; không tự chuyển sang API trả phí.

## 1. Chạy nhanh trên máy hiện tại

Áp dụng khi đã có `.env`, dependencies, database và tài khoản đăng nhập.
Nếu vừa clone trên máy khác, làm [phần cài đặt lần đầu](#4-cài-đặt-lần-đầu) trước.

Giữ PostgreSQL đang chạy. Mở hai cửa sổ PowerShell riêng.

### Cửa sổ 1 — backend

```powershell
Set-Location C:\Users\MSI\Do_An_TN\backend
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Chạy từ `backend` để dùng đúng `backend/data` và `backend/uploads` hiện có.
Không chạy thêm backend cùng database khi còn job đang xử lý.
Không dùng `--reload` trong lúc sinh đề; reload sẽ ngắt tác vụ nền.

### Cửa sổ 2 — frontend

```powershell
Set-Location C:\Users\MSI\Do_An_TN\frontend
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1"
npm.cmd run dev -- --hostname localhost --port 3000
```

Biến trên chỉ cấu hình địa chỉ backend, không chứa khóa AI.
Đặt lại biến và khởi động lại frontend nếu trước đó đã dùng server QA 8001/8002.
`npm.cmd` tránh lỗi PowerShell chặn thực thi `npm.ps1`.

## 2. Kiểm tra kết nối

- Giao diện: [http://localhost:3000](http://localhost:3000).
- API Swagger: [http://localhost:8000/docs](http://localhost:8000/docs).
- Health: [http://localhost:8000/health](http://localhost:8000/health).

Trong cửa sổ PowerShell thứ ba:

```powershell
Invoke-RestMethod http://localhost:8000/health | Select-Object status,database
```

Kết quả cần có `status=healthy`, `database=connected`.
Trang Swagger mở được chưa chứng minh database đã kết nối.
Health cũng chưa kiểm chứng khóa AI, quota hay chỉ mục ChromaDB.

Kiểm tra cấu hình AI mà không gửi request đến nhà cung cấp:

```powershell
Set-Location C:\Users\MSI\Do_An_TN
.\backend\.venv\Scripts\python.exe scripts\check_ai_demo.py
```

Kiểm tra `gemini_key_present=true` và model embedding đúng trước khi upload.
Không dùng kết quả mock/offline làm bằng chứng AI thật.
Lệnh có thêm `--probe` sẽ gọi AI thật và tiêu thụ quota; không cần chạy mỗi lần mở ứng dụng.

## 3. Test tay một đề thi

1. Đăng nhập admin bằng tài khoản đã có. Hệ thống không có trang tự đăng ký.
2. Trong mục quản trị giảng viên, cấp tài khoản test riêng. Đặt mật khẩu tạm thời 12–72 ký tự ASCII.
3. Đăng xuất admin, đăng nhập giảng viên. Đổi mật khẩu theo hộp thoại bắt buộc, rồi đăng nhập lại.
4. Mở **Quản lý học liệu**. Upload TXT, DOCX hoặc PDF có lớp chữ, tối đa 20 MiB. Chờ trạng thái `READY`; dùng **Làm mới** để kiểm tra.
5. Mở **Tạo đề thi**. Chọn tài liệu READY, thử 5 câu trước. Chọn dạng câu và tỷ lệ năng lực 40/40/20, tổng bằng 100%.
6. Theo dõi job đến trạng thái kết thúc. `SUCCEEDED` chỉ xác nhận đủ câu qua kiểm tra kỹ thuật.
7. Mở đề trong **Soát xét đề**. Đọc câu hỏi, đáp án, Bloom và **Xem chứng cứ nguồn**. Đối chiếu thêm với học liệu gốc. Sau đó đọc riêng phần câu hỏi như thí sinh không được mở tài liệu: dữ kiện tình huống phải đủ trên đề, không được trỏ đến học liệu hoặc hình/bảng vắng mặt.
8. Kiểm tra nút tải bị khóa khi đề còn `DRAFT`. Chỉ xác nhận duyệt khi đã kiểm tra nội dung. Backend từ chối duyệt/xuất câu còn nhắc học liệu ngoài đề bằng `QUESTION_REQUIRES_MATERIAL`. Sau `REVIEWED`, tải PDF và DOCX bản đề thi.
9. Mở hai file. Kiểm tra tiếng Việt, số câu và bố cục. File đề không được chứa đáp án, rubric hoặc nguồn trích dẫn.

Tiếp tục với [checklist kiểm thử thủ công](Document/how-to/manual-test.md) cho đổi mật khẩu, sửa đề, clone, phân quyền và các nhánh lỗi. Khi tạo đề, giảng viên chọn cách ra đề `BALANCED` (khái niệm đến vận dụng/bài tập có căn cứ) hoặc `THEORY` (khái niệm đến so sánh/phân tích/đánh giá). Job mới chỉ nhận MCQ, Đúng/Sai và Tự luận; không sinh câu điền khuyết. Xem [bổ sung đặc tả](Document/specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md).
Chỉ xóa dữ liệu do bạn tạo riêng cho kiểm thử; không dùng học liệu hoặc đề cũ để thử thao tác xóa.

Giới hạn demo: một job sinh đề tại một thời điểm. Học liệu dài có thể mất nhiều phút để lập chỉ mục.
Quota có thể buộc job chờ hoặc thất bại; xem [chuẩn bị demo](Document/how-to/prepare-ai-demo.md).

## 4. Cài đặt lần đầu

### Điều kiện

- Python từ 3.12; môi trường hiện tại đã dùng Python 3.13.15.
- Node.js từ 20.9 và npm; môi trường hiện tại dùng Node.js 24.19.0.
- PostgreSQL đã cài và đang chạy; máy hiện tại dùng PostgreSQL 18.
- Internet, Gemini API key hợp lệ; Groq key là tùy chọn cho generation dự phòng.

Không cần Ollama hoặc GPU local. ChromaDB chạy dạng `PersistentClient` trong backend.
Dependencies Python sẽ cài ChromaDB; không cần cài hay khởi động Chroma server riêng.

### 4.1. Cài dependencies backend

Chỉ tạo virtualenv khi `backend/.venv` chưa tồn tại:

```powershell
Set-Location C:\Users\MSI\Do_An_TN
py -3.13 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Nếu chỉ cài Python 3.12, thay `py -3.13` bằng `py -3.12`.

Nếu virtualenv hiện tại do `uv` tạo và báo `No module named pip`, dùng:

```powershell
uv pip install --python .\backend\.venv\Scripts\python.exe -r backend\requirements.txt
```

### 4.2. Tạo cấu hình riêng trên máy

Giữ nguyên `.env` đã có. Chỉ sao chép mẫu khi chưa có file:

```powershell
Set-Location C:\Users\MSI\Do_An_TN
if (-not (Test-Path -LiteralPath .env)) {
    Copy-Item -LiteralPath .env.example -Destination .env
}
notepad .env
```

Điền các biến trong file, không dán giá trị thật vào chat hay terminal:

- `DATABASE_URL`: kết nối `postgresql+asyncpg` đến database ứng dụng.
- `TEST_DATABASE_URL`: kết nối database test riêng; bắt buộc có trong cấu hình, không được trỏ vào database ứng dụng.
- `JWT_SECRET`: chuỗi ngẫu nhiên riêng, tối thiểu 32 ký tự. Không giữ giá trị mẫu; thay đổi secret sẽ làm token cũ mất hiệu lực.
- `GEMINI_API_KEY`: khóa Gemini dùng cho embedding và generation chính.
- `GEMINI_GENERATION_MODEL=gemini-3.5-flash-lite`.
- `GEMINI_EMBEDDING_MODEL=gemini-embedding-001`, `EMBEDDING_DIMENSION=768`.
- `GROQ_API_KEY`: khóa tùy chọn; `GROQ_GENERATION_MODEL=openai/gpt-oss-120b`.

Nếu mật khẩu PostgreSQL chứa ký tự đặc biệt, mã hóa phần mật khẩu theo URL.
Không đưa `GEMINI_API_KEY`, `GROQ_API_KEY` hoặc `JWT_SECRET` vào biến `NEXT_PUBLIC_*`.
Nếu còn `backend/.env`, kiểm tra file đó không ghi đè cấu hình dự kiến.
Xem [tham chiếu cấu hình](Document/reference/configuration.md) để tra pacing và giới hạn.

### 4.3. Chuẩn bị PostgreSQL và schema

Nếu đã có database đang sử dụng, không tạo lại, không xóa bảng và không chạy downgrade.
Với PostgreSQL mới, mở Query Tool của pgAdmin trên database `postgres`.
Chạy riêng từng câu sau nếu tên database đó chưa tồn tại:

```sql
CREATE DATABASE do_an_tn;
CREATE DATABASE do_an_tn_test;
```

Hai URL trong `.env` phải trỏ đúng hai database này, hoặc hai tên riêng bạn chọn.

Đối với database ứng dụng mới, chạy migration:

```powershell
Set-Location C:\Users\MSI\Do_An_TN\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

Nếu database cũ đã có bảng nhưng Alembic chưa ghi phiên bản, dừng và đối chiếu schema.
Không tự `stamp head`, xóa bảng hoặc chạy lại migration để bỏ qua lỗi `already exists`.

### 4.4. Tạo admin đầu tiên khi chưa có

```powershell
Set-Location C:\Users\MSI\Do_An_TN\backend
.\.venv\Scripts\python.exe -X utf8 -m app.cli.bootstrap_admin
```

Nhập email, họ tên và mật khẩu theo lời nhắc. Mật khẩu được nhập ẩn. Cờ `-X utf8` tránh lỗi mã hóa thông báo tiếng Việt trên Windows.
Không truyền mật khẩu bằng tham số dòng lệnh.
Lệnh từ chối tạo thêm admin nếu database đã có admin; không dùng lệnh này để reset mật khẩu.
Dùng mật khẩu ASCII dài 12–72 ký tự để thỏa giới hạn byte UTF-8 của backend.

### 4.5. Cài frontend

```powershell
Set-Location C:\Users\MSI\Do_An_TN\frontend
npm.cmd ci
```

Sau đó quay lại [chạy nhanh](#1-chạy-nhanh-trên-máy-hiện-tại).
Nếu thư mục clone khác đường dẫn ví dụ, thay đường dẫn `Set-Location` tương ứng.

## 5. Chạy frontend bằng bản build

Đây là lựa chọn thay cho `npm run dev`, không chạy hai frontend cùng cổng 3000.
Dừng frontend bằng `Ctrl+C`, rồi chạy:

```powershell
Set-Location C:\Users\MSI\Do_An_TN\frontend
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1"
npm.cmd run build
npm.cmd run start -- --hostname localhost --port 3000
```

Chỉ chạy `start` nếu `build` thành công. URL API được đóng vào bản build.
Nếu đổi URL API, build lại trước khi start.

## 6. Xử lý lỗi thường gặp

- `Field required` cho database/JWT: kiểm tra `.env` và thư mục hiện tại. Không gửi toàn bộ traceback hoặc `.env` có secret.
- Không kết nối PostgreSQL: mở `services.msc`, kiểm tra dịch vụ PostgreSQL; kiểm tra host, cổng, database và mật khẩu trong `.env`.
- `Address already in use` hoặc frontend muốn chuyển sang 3001: xác định terminal đang giữ cổng và dừng đúng tiến trình. CORS hiện cho frontend cổng 3000, không tự hỗ trợ 3001.
- `Failed to fetch`: mở health trước; kiểm tra DevTools → Network có gọi `localhost:8000/api/v1`, không phải server QA.
- Đổi mật khẩu xong bị yêu cầu đăng nhập: đây là hành vi dự kiến vì token cũ mất hiệu lực.
- Học liệu còn PROCESSING: dùng Làm mới và xem terminal backend. Không restart chỉ vì đang chờ quota. PDF scan không có chữ không được OCR.
- `429` hoặc `PROVIDER_QUOTA_EXHAUSTED`: chờ theo nhà cung cấp và kiểm tra Limits. Groq không thay thế quota embedding Gemini.
- `PROCESS_INTERRUPTED`: không tự chạy lại job cũ. Xem kết quả đã giữ và tạo yêu cầu mới khi phù hợp.
- Không tải được đề: kiểm tra đề đã REVIEWED. Sửa stem sẽ đưa đề về DRAFT và cần duyệt lại.

Dừng FE và BE bằng `Ctrl+C` sau khi job kết thúc hoặc đã hủy.
Không chạy pytest trên database ứng dụng: một số fixture sẽ xóa dữ liệu trong database test.

## 7. Tài liệu và trạng thái

Đọc [mục lục tài liệu](Document/README.md) để tìm đặc tả, kế hoạch, hướng dẫn và bằng chứng.
Tài liệu cũ nằm trong [archive](Document/archive/README.md), không dùng làm cấu hình hiện hành.

77/77 backend tests là kết quả của lần regression trước, không phải kết quả chạy lại trong lần sắp xếp tài liệu này.
Hiệu năng và chất lượng nguồn/Bloom còn tiêu chí chưa đạt; xem [báo cáo đồng bộ](Document/reports/REPORT_DONG_BO.md) và [benchmark](Document/reports/BENCHMARK_REPORT.md).
Không coi job thành công hoặc đủ số câu là bằng chứng đồ án đã nghiệm thu toàn bộ.
