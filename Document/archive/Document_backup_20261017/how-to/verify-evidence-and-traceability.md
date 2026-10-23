# Cách Xác thực Bằng chứng Trích dẫn (Evidence Quote) & Truy vết Nguồn

## Mục đích & Trường hợp Sử dụng
Hướng dẫn này mô tả quy trình kiểm tra tự động chuỗi trích dẫn nguyên văn (`evidence_quote`) trả về từ Gemini Flash nhằm ngăn chặn ảo giác (hallucination) và liên kết chính xác câu hỏi với đoạn học liệu gốc trong bảng `question_sources`.

---

## Điều kiện Tiên quyết
- Kết quả JSON câu hỏi trả về từ LLM chứa mảng `sources`.
- Danh sách các phân đoạn gốc (`document_chunks`) đã dùng làm ngữ cảnh cho lượt prompt.

---

## Các Bước Thực hiện

### Bước 1: Kiểm tra Tính Khớp Nguyên văn (Substring Verification)
Duyệt qua từng câu hỏi trong danh sách trả về của LLM và kiểm tra chuỗi `evidence_quote` có xuất hiện trong nội dung của `chunk_id` tương ứng hay không.

```python
from typing import Dict, List, Tuple

def verify_question_sources(
    question: Dict, 
    context_chunks_map: Dict[str, str]
) -> Tuple[bool, str, str]:
    """
    Kiểm tra xem chuỗi evidence_quote có nằm trong chunk gốc hay không.
    Trả về: (is_valid, chunk_id_loi, quote_loi)
    """
    sources = question.get("sources", [])
    if not sources:
        return False, "", "Thiếu thông tin sources"

    for source in sources:
        chunk_id = source.get("chunk_id")
        quote = source.get("evidence_quote", "").strip()

        if chunk_id not in context_chunks_map:
            return False, chunk_id, "chunk_id không nằm trong danh sách ngữ cảnh đã gửi"

        original_chunk_text = context_chunks_map[chunk_id]
        
        # Kiểm tra chuỗi con chính xác
        if quote not in original_chunk_text:
            return False, chunk_id, quote

    return True, "", ""
```

### Bước 2: Kích hoạt Prompt Sửa chữa (Repair Prompt) Duy nhất 1 lần
Nếu phát hiện câu hỏi có `evidence_quote` sai lệch hoặc bịa đặt, backend kích hoạt một request bổ sung yêu cầu Gemini trích xuất lại chính xác câu chữ từ đoạn văn bản gốc.

```python
async def repair_invalid_question(
    question: Dict, 
    chunk_id: str, 
    invalid_quote: str, 
    chunk_text: str
) -> Dict:
    repair_prompt = f"""
    Câu hỏi sau đây có chuỗi trích dẫn 'evidence_quote' không khớp nguyên văn với văn bản:
    Câu hỏi: {question.get('stem')}
    Trích dẫn không khớp: {invalid_quote}

    Đây là nội dung gốc của đoạn văn:
    ---
    {chunk_text}
    ---
    Yêu cầu: Trích xuất CHÍNH XÁC NGUYÊN VĂN chuỗi câu làm căn cứ từ văn bản trên, 
    hoặc viết lại câu hỏi sao cho đúng với sự thật của văn bản.
    Trả về duy nhất 1 JSON object theo schema câu hỏi.
    """
    
    # Gọi hàm gọi LLM với prompt sửa chữa
    repaired_json = await call_gemini_with_backoff(repair_prompt)
    return repaired_json
```

### Bước 3: Lưu Ma trận Truy vết Nguồn (`question_sources`)
Khi chuỗi trích dẫn đã được xác thực hợp lệ, tính toán vị trí ký tự bắt đầu (`evidence_start`) và kết thúc (`evidence_end`) trong chunk để lưu vào cơ sở dữ liệu.

```python
def extract_evidence_positions(chunk_text: str, quote: str) -> Tuple[int, int]:
    start_pos = chunk_text.find(quote)
    end_pos = start_pos + len(quote)
    return start_pos, end_pos
```

---

## Kiểm tra Kết quả (Verification)
- Đăng nhập giao diện giảng viên, bấm vào một câu hỏi trong đề thi:
- Hệ thống hiển thị panel trích dẫn nguồn, tô sáng (highlight) chính xác câu văn gốc trong tài liệu PDF/Word tải lên.
