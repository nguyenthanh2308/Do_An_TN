# Đặc tả Giao diện Lập trình Ứng dụng (RESTful API Specification)

## 1. Quy ước Chung
- **Phiên bản API**: `v1`
- **Đường dẫn cơ sở (Base URL)**: `/api/v1`
- **Định dạng dữ liệu**: `application/json` (trừ upload file: `multipart/form-data`)
- **Cơ chế xác thực**: JSON Web Token (Bearer Token) truyền qua header: `Authorization: Bearer <access_token>`
- **Cấu trúc bao đóng lỗi (Error Envelope)**:
  ```json
  {
    "code": "ERROR_CODE_STRING",
    "message": "Thông điệp mô tả lỗi chi tiết dành cho người dùng hoặc client.",
    "details": null
  }
  ```

---

## 2. Xác thực Người dùng (`/api/v1/auth`)

### `POST /api/v1/auth/login`
Đăng nhập hệ thống và nhận Bearer Token.

- **Request Body**:
  ```json
  {
    "email": "teacher@qnu.edu.vn",
    "password": "Password123!"
  }
  ```
- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "token_type": "bearer",
    "role": "teacher"
  }
  ```
- **Lỗi thường gặp**: `401 Unauthorized` (`INVALID_CREDENTIALS`).

---

## 3. Quản lý Tài liệu Học liệu (`/api/v1/documents`)

### `POST /api/v1/documents/upload`
Tải lên tài liệu học liệu dạng `.pdf`, `.docx`, hoặc `.txt` để tiền xử lý và lập chỉ mục.

- **Headers**: `Content-Type: multipart/form-data`
- **Form Data**:
  - `file`: File nhị phân (dung lượng tối đa 20MB).
  - `title`: Tên hiển thị tài liệu (tùy chọn, mặc định lấy tên file).
- **Phản hồi thành công (`202 Accepted`)**:
  ```json
  {
    "document_id": "7d9b2e1f-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
    "title": "Giao_trinh_Co_so_du_lieu.pdf",
    "status": "PROCESSING",
    "message": "Tài liệu đã được tiếp nhận và đang tiến hành xử lý lập chỉ mục ngầm."
  }
  ```
- **Lỗi thường gặp**: `400 Bad Request` (`FILE_TOO_LARGE`, `UNSUPPORTED_FILE_TYPE`).

### `GET /api/v1/documents`
Lấy danh sách các tài liệu do người dùng sở hữu.

- **Phản hồi thành công (`200 OK`)**:
  ```json
  [
    {
      "id": "7d9b2e1f-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
      "title": "Giao_trinh_Co_so_du_lieu.pdf",
      "file_type": "pdf",
      "page_count": 45,
      "status": "READY",
      "uploaded_at": "2026-09-15T08:30:00Z",
      "indexed_at": "2026-09-15T08:30:15Z"
    }
  ]
  ```

### `GET /api/v1/documents/{id}/chunks`
Xem danh sách các phân đoạn (chunks) của tài liệu kèm chỉ mục vector.

- **Phản hồi thành công (`200 OK`)**:
  ```json
  [
    {
      "id": "8f3d1b2e-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
      "chunk_index": 0,
      "token_count": 780,
      "char_start": 0,
      "char_end": 2750,
      "content": "Chương 1: Tổng quan về hệ cơ sở dữ liệu...",
      "vector_id": "vec_7d9b2e1f_0"
    }
  ]
  ```

---

## 4. Quản lý Tiến trình Sinh Đề thi (`/api/v1/generation-jobs`)

### `POST /api/v1/generation-jobs`
Khởi tạo yêu cầu sinh câu hỏi thi tự động bằng AI.

- **Request Body**:
  ```json
  {
    "document_id": "7d9b2e1f-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
    "idempotency_key": "client-uuid-or-unique-string",
    "total_questions": 20,
    "ability_distribution": {
      "trung_binh": 40,
      "kha": 40,
      "gioi": 20
    },
    "question_type": "trac_nghiem"
  }
  ```
- **Ràng buộc nghiệp vụ**: Tổng tỷ lệ trong `ability_distribution` phải bằng đúng 100%.
- **Phản hồi thành công (`202 Accepted`)**:
  ```json
  {
    "job_id": "3a1c8f4d-1e2a-4c9b-8e1d-5b7c9a1e3f5d",
    "status": "QUEUED",
    "message": "Yêu cầu sinh đề thi đã được xếp hàng thực thi."
  }
  ```

### `GET /api/v1/generation-jobs/{id}`
Truy vấn trạng thái tiến độ của tác vụ sinh đề thi.

- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "job_id": "3a1c8f4d-1e2a-4c9b-8e1d-5b7c9a1e3f5d",
    "status": "RUNNING",
    "progress_percent": 65,
    "requested_count": 20,
    "valid_count": 13,
    "failed_count": 0,
    "error_code": null,
    "error_message": null
  }
  ```
- **Các trạng thái hợp lệ**: `QUEUED`, `RUNNING`, `SUCCEEDED`, `PARTIAL_FAILED`, `FAILED`, `CANCELLED`.

### `POST /api/v1/generation-jobs/{id}/cancel`
Hủy tiến trình đang thực hiện.

- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "job_id": "3a1c8f4d-1e2a-4c9b-8e1d-5b7c9a1e3f5d",
    "status": "CANCELLED"
  }
  ```

---

## 5. Quản lý Đề thi Hoàn chỉnh (`/api/v1/exams`)

### `GET /api/v1/exams/{id}`
Lấy chi tiết toàn bộ đề thi, danh sách câu hỏi, đáp án, giải thích và trích dẫn bằng chứng gốc.

- **Phản hồi thành công (`200 OK`)**:
  ```json
  {
    "id": "9b1c2d3e-4f5a-6b7c-8d9e-0f1a2b3c4d5e",
    "title": "Đề thi giữa kỳ môn Cơ sở dữ liệu",
    "total_questions": 20,
    "questions": [
      {
        "id": "1a2b3c4d-5e6f-7a8b-9c0d-1e2f3a4b5c6d",
        "order_index": 1,
        "question_type": "trac_nghiem",
        "ability_level": "trung_binh",
        "bloom_level": "Remember",
        "stem": "Khóa chính (Primary Key) trong mô hình quan hệ có đặc điểm gì?",
        "options": [
          {"order": 1, "text": "Chấp nhận giá trị NULL", "is_correct": false},
          {"order": 2, "text": "Duy nhất và không nhận giá trị NULL", "is_correct": true},
          {"order": 3, "text": "Chỉ chứa kiểu dữ liệu số nguyên", "is_correct": false},
          {"order": 4, "text": "Có thể trùng lặp dữ liệu", "is_correct": false}
        ],
        "explanation": "Theo định nghĩa chuẩn, khóa chính là một thuộc tính hoặc tập thuộc tính định danh duy nhất mỗi bộ...",
        "sources": [
          {
            "chunk_id": "8f3d1b2e-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
            "evidence_quote": "Khóa chính là tập thuộc tính thỏa mãn tính duy nhất và không được phép chứa giá trị rỗng (NOT NULL)."
          }
        ]
      }
    ]
  }
  ```

### `PUT /api/v1/exams/{id}`
Giảng viên cập nhật thủ công nội dung câu hỏi, điều chỉnh đáp án hoặc đổi mức năng lực.

- **Request Body**: Danh sách các trường cần cập nhật của đề thi và câu hỏi.
- **Phản hồi thành công (`200 OK`)**: Trả về dữ liệu đề thi sau cập nhật.

### `GET /api/v1/exams/{id}/export`
Xuất file đề thi ra định dạng lưu trữ văn phòng.

- **Query Parameters**:
  - `format`: `docx`, `pdf`, hoặc `json` (Bắt buộc).
- **Phản hồi thành công (`200 OK`)**: Trả về file nhị phân đính kèm tương ứng.
