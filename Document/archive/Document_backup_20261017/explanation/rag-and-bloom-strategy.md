# Chiến lược RAG & Cơ chế Batch Prompting theo Thang Bloom

## 1. Vấn đề Giới hạn Quota (15 RPM) & Thời gian Phản hồi (p95 <= 30s)

### 1.1. Thách thức
Google Gemini Developer API (Free Tier) có mức trần nghiêm ngặt: **15 Requests Per Minute (RPM)**.
Nếu triển khai theo phương pháp thông thường:
- Sinh từng câu hỏi đơn lẻ cho một đề thi 20 câu $\rightarrow$ Tiêu tốn tối thiểu 20 requests liên tiếp.
- Hậu quả: Hệ thống bị nghẽn ở request thứ 15 (lỗi `HTTP 429 Too Many Requests`), tổng thời gian sinh kéo dài từ 60 đến 90 giây, vi phạm yêu cầu phi chức năng $p95 \le 30s$.

### 1.2. Giải pháp: Batch Prompting 3 Phân đoạn theo Thang Bloom
Hệ thống nhóm các câu hỏi cần sinh theo 3 nhóm năng lực tương ứng với các bậc nhận thức Bloom:
1. **Nhóm Trung bình**: Tương ứng với bậc *Remember* (Nhớ) và *Understand* (Hiểu).
2. **Nhóm Khá**: Tương ứng với bậc *Apply* (Vận dụng) và *Analyze* (Phân tích).
3. **Nhóm Giỏi**: Tương ứng với bậc *Evaluate* (Đánh giá) và *Create* (Sáng tạo).

```text
[Cấu hình đề: 20 câu] 
  ├── Trung bình (40% - 8 câu) ──> Request 1 (Prompt Bloom: Remember, Understand)
  ├── Khá        (40% - 8 câu) ──> Request 2 (Prompt Bloom: Apply, Analyze)
  └── Giỏi       (20% - 4 câu) ──> Request 3 (Prompt Bloom: Evaluate, Create)
```

### 1.3. Lợi ích Đạt được
- **Tiết kiệm Quota**: Mỗi đề thi chỉ tiêu tốn đúng **3 cuộc gọi API** đến LLM.
- **Thời gian phản hồi vượt bậc**: 3 requests được thực thi nhanh chóng, hoàn thành toàn bộ đề thi trong khoảng **12 – 20 giây**.
- **Độ ổn định cao**: Hoàn toàn nằm sâu dưới ngưỡng 15 RPM.

---

## 2. Chiến lược Phân đoạn Ngữ cảnh Ngoại tuyến (Offline Heuristic Chunking)

### 2.1. Thách thức Tokenizer
Gemini không cung cấp thư viện Python tokenizer chạy cục bộ (như tiktoken của OpenAI). Việc gọi API `countTokens` qua mạng cho từng phân đoạn khi người dùng tải lên tài liệu 50 trang sẽ làm cạn kiệt hạn ngạch 15 RPM ngay ở khâu Ingestion.

### 2.2. Giải pháp Heuristic 3 Cấp độ
Hệ thống sử dụng thuật toán cắt văn bản 100% offline dựa trên cấu trúc ngôn ngữ tự nhiên và hệ số quy đổi:
- **Nguyên tắc phân rã**: Ưu tiên tách theo ranh giới đoạn văn (`\n\n`), câu (`.`, `!`, `?`), sau đó mới đến từ ngữ.
- **Hệ số quy đổi tiếng Việt**: 1 token $\approx$ 3.5 ký tự tiếng Việt có dấu.
- **Thông số cấu hình**:
  - Độ dài mục tiêu: 800 tokens ($\approx 2800$ ký tự).
  - Độ dài tối đa: 900 tokens.
  - Gối đầu (Overlap): 150 tokens ($\approx 500$ ký tự) để duy trì mạch ngữ cảnh giữa các đoạn liền kề.

---

## 3. Kiểm soát Ảo giác (Hallucination Control) & Truy vết Nguồn (Traceability)

Mô hình ngôn ngữ lớn có xu hướng tự bổ sung kiến thức bên ngoài nếu ngữ cảnh được cung cấp không đủ rõ ràng. Hệ thống áp dụng 2 cơ chế kiểm soát:

### 3.1. Chốt chặn Dừng sớm (Early Stopping Condition)
- Khi thực hiện truy vấn vector tại ChromaDB với `top_k = 8`, nếu số lượng chunk liên quan hợp lệ có độ tương đồng vượt ngưỡng nhỏ hơn 3 (`valid_chunks < 3`):
- Hệ thống **lập tức hủy tác vụ**, chuyển trạng thái job sang `INSUFFICIENT_EVIDENCE`.
- Tuyệt đối không gửi prompt tới LLM khi nguồn ngữ cảnh quá nghèo nàn, ngăn chặn triệt để hiện tượng bịa đặt câu hỏi.

### 3.2. Ràng buộc Bằng chứng Nguyên văn (`evidence_quote`)
- Trong JSON Schema đầu ra, mỗi câu hỏi bắt buộc phải kèm theo mảng `sources` chứa `chunk_id` và chuỗi `evidence_quote`.
- Backend kiểm tra chuỗi `evidence_quote` xem có thực sự tồn tại (substring match) trong nội dung văn bản của chunk gốc hay không.
- Nếu chuỗi trích dẫn sai lệch: Hệ thống tự động gửi prompt sửa đổi (Repair Prompt) **duy nhất 1 lần**. Nếu vẫn không đạt, câu hỏi đó bị loại bỏ để đảm bảo tính chuẩn xác học thuật.

---

## 4. Tài liệu Liên quan
- **Cấu hình xử lý lỗi 429 & Hàng đợi**: [Xử lý Rate Limit & Concurrency](../how-to/handle-rate-limits-and-concurrency.md)
- **Thuật toán Chunking chi tiết**: [Triển khai Offline Chunking](../how-to/implement-offline-chunking.md)
- **Hợp đồng Dữ liệu Prompt & Schema**: [LLM Prompts & Schemas](../reference/llm-prompts-and-schemas.md)
