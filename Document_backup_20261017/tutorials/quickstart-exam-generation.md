# Hướng dẫn Khởi đầu: Tạo Đề thi Đầu tiên với Hệ thống RAG

## Giới thiệu & Mục tiêu Bài học
Chào mừng bạn đến với hệ thống sinh đề thi tự động dựa trên RAG và Gemini Flash.
Trong hướng dẫn này, bạn sẽ thực hiện một chu trình hoàn chỉnh từ đầu đến cuối (End-to-End Walkthrough):
1. Đăng nhập và lấy token xác thực.
2. Tải lên một tài liệu học liệu mẫu.
3. Tạo yêu cầu sinh đề thi với cơ cấu năng lực chuẩn sư phạm.
4. Kiểm tra đề thi được tạo ra kèm theo các bằng chứng trích dẫn nguyên văn.

Thời gian ước tính: **5 - 10 phút**.

---

## Chuẩn bị Trước khi Bắt đầu
- Backend FastAPI đang chạy tại `http://localhost:8000`.
- Cơ sở dữ liệu PostgreSQL 18 và ChromaDB đã được khởi tạo.
- Khóa `GEMINI_API_KEY` đã được cấu hình trong file `.env`.
- Chuẩn bị sẵn một file tài liệu văn bản mẫu `sample_lecture.txt` chứa khoảng 3-5 trang nội dung kiến thức.

---

## Bước 1: Đăng nhập Lấy Access Token

Gửi yêu cầu đăng nhập bằng tài khoản giảng viên mặc định để nhận JSON Web Token:

```bash
curl -X POST "http://localhost:8000/api/v1/auth/login" \
     -H "Content-Type: application/json" \
     -d '{"email": "teacher@qnu.edu.vn", "password": "Password123!"}'
```

**Kết quả mong đợi**:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsIn...",
  "token_type": "bearer",
  "role": "teacher"
}
```
*Lưu giá trị `access_token` vào biến môi trường terminal để sử dụng cho các bước kế tiếp:*
```bash
export TOKEN="eyJhbGciOiJIUzI1NiIsIn..."
```

---

## Bước 2: Tải lên và Lập chỉ mục Tài liệu

Gửi file tài liệu học liệu mẫu lên hệ thống:

```bash
curl -X POST "http://localhost:8000/api/v1/documents/upload" \
     -H "Authorization: Bearer $TOKEN" \
     -F "file=@sample_lecture.txt" \
     -F "title=Bài giảng Mạng máy tính Buổi 1"
```

**Kết quả mong đợi**:
```json
{
  "document_id": "a5d8b7c6-1e2f-4a3b-9c8d-7e6f5a4b3c2d",
  "title": "Bài giảng Mạng máy tính Buổi 1",
  "status": "PROCESSING",
  "message": "Tài liệu đã được tiếp nhận và đang tiến hành xử lý lập chỉ mục ngầm."
}
```
*Đợi khoảng 5–10 giây để backend chia chunk và lập chỉ mục vào ChromaDB. Bạn có thể kiểm tra trạng thái bằng:*
```bash
curl -X GET "http://localhost:8000/api/v1/documents" \
     -H "Authorization: Bearer $TOKEN"
```
Khi trường `status` chuyển sang `"READY"`, tài liệu đã sẵn sàng để sinh đề.

---

## Bước 3: Khởi tạo Yêu cầu Sinh Đề thi

Gửi yêu cầu sinh một đề thi 10 câu trắc nghiệm với phân bổ: 40% Trung bình (4 câu), 40% Khá (4 câu), 20% Giỏi (2 câu):

```bash
curl -X POST "http://localhost:8000/api/v1/generation-jobs" \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{
       "document_id": "a5d8b7c6-1e2f-4a3b-9c8d-7e6f5a4b3c2d",
       "idempotency_key": "test-job-001",
       "total_questions": 10,
       "ability_distribution": {
         "trung_binh": 40,
         "kha": 40,
         "gioi": 20
       },
       "question_type": "trac_nghiem"
     }'
```

**Kết quả mong đợi**:
```json
{
  "job_id": "e4f3a2b1-5c6d-7e8f-9a0b-1c2d3e4f5a6b",
  "status": "QUEUED"
}
```

---

## Bước 4: Theo dõi Tiến trình & Kiểm tra Kết quả Đề thi

1. **Thăm dò tiến độ công việc**:
```bash
curl -X GET "http://localhost:8000/api/v1/generation-jobs/e4f3a2b1-5c6d-7e8f-9a0b-1c2d3e4f5a6b" \
     -H "Authorization: Bearer $TOKEN"
```
Khi tiến trình đạt `"status": "SUCCEEDED"`, đề thi đã được lưu vào hệ thống.

2. **Lấy nội dung đề thi hoàn chỉnh**:
```bash
curl -X GET "http://localhost:8000/api/v1/exams/e4f3a2b1-5c6d-7e8f-9a0b-1c2d3e4f5a6b" \
     -H "Authorization: Bearer $TOKEN"
```

---

## Kiểm tra Kết quả của Bạn (Check Your Work)
Hãy quan sát cấu trúc từng câu hỏi trong dữ liệu trả về:
- Đủ 10 câu hỏi với tỷ lệ tương ứng (4 câu Remember/Understand, 4 câu Apply/Analyze, 2 câu Evaluate/Create).
- Mỗi câu hỏi trắc nghiệm có đủ 4 lựa chọn, đúng 1 phương án đúng kèm giải thích.
- Trường `sources` chứa `evidence_quote` trích đúng một câu văn có trong file `sample_lecture.txt` bạn vừa tải lên.

---

## Bước Tiếp theo
- Đọc [Đặc tả API](../reference/api-specification.md) để tìm hiểu các tham số chi tiết.
- Xem [Chiến lược RAG & Bloom](../explanation/rag-and-bloom-strategy.md) để hiểu cơ chế Batch Prompting 3 requests.
