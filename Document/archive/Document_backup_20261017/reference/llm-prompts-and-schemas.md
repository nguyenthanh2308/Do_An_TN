# Đặc tả Hợp đồng Dữ liệu LLM (Prompts & JSON Schemas)

## 1. Tổng quan
Tài liệu quy định hợp đồng giao tiếp dữ liệu giữa tầng Backend Service của hệ thống và mô hình **Gemini Flash (Free Tier)**. Để đảm bảo tính tin cậy tuyệt đối trong quá trình parse tự động, mọi yêu cầu đều kích hoạt chế độ cấu trúc dữ liệu JSON (`response_mime_type="application/json"`).

---

## 2. Bảng Ánh xạ Năng lực & Bậc Nhận thức Bloom

| Mức năng lực (`ability_level`) | Bậc nhận thức Bloom cho phép (`allowed_bloom_levels`) | Mục tiêu sư phạm câu hỏi |
| :--- | :--- | :--- |
| `trung_binh` | `Remember`, `Understand` | Nhận biết khái niệm, định nghĩa, hiểu nguyên lý cơ bản đã nêu trong giáo trình. |
| `kha` | `Apply`, `Analyze` | Vận dụng công thức, suy luận giải quyết bài toán, phân tích so sánh các thành phần. |
| `gioi` | `Evaluate`, `Create` | Đánh giá tính tối ưu, thiết kế giải pháp, phát hiện lỗi sai hoặc xây dựng phương án mới. |

---

## 3. Mẫu System Prompt Gửi tới Gemini Flash

```text
Bạn là chuyên gia khảo thí sư phạm. Nhiệm vụ của bạn là sinh câu hỏi thi CHỈ DỰA TRÊN ngữ cảnh học liệu được cung cấp dưới đây.
TUYỆT ĐỐI KHÔNG dùng kiến thức bên ngoài văn bản.
TUYỆT ĐỐI KHÔNG bịa đặt thông tin.

Mức năng lực yêu cầu: {ability_level}
Thang nhận thức Bloom cho phép: {allowed_bloom_levels}
Số lượng câu hỏi cần sinh: {batch_size}
Loại câu hỏi: {question_type}

Dưới đây là các đoạn học liệu kèm ID:
---
{context_chunks_with_ids}
---

Yêu cầu định dạng đầu ra: Trả về duy nhất một mảng JSON tuân thủ schema quy định, không kèm theo bất kỳ văn bản giải thích nào khác.
```

---

## 4. Đặc tả JSON Output Schema

```json
[
  {
    "stem": "Nội dung câu hỏi...",
    "type": "trac_nghiem",
    "ability_level": "trung_binh",
    "bloom_level": "Remember",
    "options": [
      {
        "order": 1,
        "text": "Phương án A",
        "is_correct": false
      },
      {
        "order": 2,
        "text": "Phương án B",
        "is_correct": true
      },
      {
        "order": 3,
        "text": "Phương án C",
        "is_correct": false
      },
      {
        "order": 4,
        "text": "Phương án D",
        "is_correct": false
      }
    ],
    "explanation": "Giải thích vì sao phương án B đúng...",
    "rubric": null,
    "sources": [
      {
        "chunk_id": "8f3d1b2e-4b2a-4f6e-9e1b-3c5d7a9f1b2c",
        "evidence_quote": "Đoạn trích nguyên văn chính xác từ chunk làm căn cứ..."
      }
    ]
  }
]
```

### 4.1. Quy tắc Kiểm tra Hợp lệ (Validation Rules)
1. `type`: Phải là một trong ba giá trị: `trac_nghiem`, `tu_luan`, `dien_khuyet`.
2. `ability_level`: Khớp chính xác với mức yêu cầu trong batch request.
3. `options`:
   - Nếu `type = "trac_nghiem"`: Bắt buộc có đúng 4 phần tử với thứ tự từ 1 đến 4.
   - Bắt buộc có duy nhất 1 phương án có `is_correct: true`.
   - Nếu `type = "tu_luan"`: `options` là mảng rỗng `[]`, trường `rubric` phải chứa tiêu chí chấm điểm.
4. `sources`:
   - Bắt buộc có ít nhất 1 phần tử.
   - `chunk_id`: Phải là UUID nằm trong danh sách `{context_chunks_with_ids}` đã gửi.
   - `evidence_quote`: Chuỗi văn bản phải là chuỗi con (substring) chính xác của đoạn chunk gốc.

---

## 5. Mẫu Prompt Sửa lỗi (Repair Prompt) Khi Trích dẫn Không Khớp

Trường hợp Backend phát hiện chuỗi `evidence_quote` không tồn tại trong chunk tương ứng, hệ thống kích hoạt prompt sửa chữa 1 lần:

```text
Câu hỏi sau đây của bạn có chuỗi trích dẫn 'evidence_quote' không khớp nguyên văn với bất kỳ câu chữ nào trong chunk_id tương ứng:
Câu hỏi: {question_stem}
Trích dẫn sai: {invalid_evidence_quote}

Hãy rà soát lại văn bản của chunk:
---
{chunk_content}
---
Hãy trích xuất CHÍNH XÁC NGUYÊN VĂN chuỗi câu làm căn cứ từ văn bản trên, hoặc điều chỉnh lại câu hỏi sao cho sát thực tế văn bản. Chỉ trả về đối tượng JSON đã sửa.
```
