# Cách Triển khai Thuật toán Phân đoạn Ngữ cảnh Ngoại tuyến (Offline Heuristic Chunking)

## Mục đích & Trường hợp Sử dụng
Hướng dẫn này chỉ ra cách chia nhỏ văn bản học liệu tiếng Việt thành các phân đoạn (chunk) chuẩn hóa kích thước 800 tokens mà không cần gửi yêu cầu `countTokens` lên API Gemini, giúp bảo vệ hoàn toàn hạn ngạch 15 RPM.

---

## Điều kiện Tiên quyết
- Văn bản thô đã được trích xuất từ file PDF hoặc Word.
- Module băm dữ liệu `hashlib` trong thư viện chuẩn của Python.

---

## Các Bước Thực hiện

### Bước 1: Thiết lập Hệ số Quy đổi Token Tiếng Việt
Do tiếng Việt là ngôn ngữ đơn âm tiết có dấu, tỉ lệ ước lượng trung bình là **1 token $\approx$ 3.5 ký tự** (bao gồm khoảng trắng và dấu câu).
- Ngưỡng mục tiêu: $800 \times 3.5 = 2800$ ký tự.
- Ngưỡng tối đa: $900 \times 3.5 = 3150$ ký tự.
- Đoạn gối đầu (Overlap): $150 \times 3.5 = 525$ ký tự.

### Bước 2: Viết Hàm Cắt Văn bản theo Phân cấp Tự nhiên
Hệ thống ưu tiên cắt theo ranh giới đoạn văn (`\n\n`), nếu đoạn văn quá dài sẽ cắt theo câu (`.`, `!`, `?`), và cuối cùng là theo khoảng trắng từ.

```python
import hashlib
import re
from typing import List, Dict, Any

CHARS_PER_TOKEN = 3.5
TARGET_CHARS = int(800 * CHARS_PER_TOKEN)     # ~2800 chars
MAX_CHARS = int(900 * CHARS_PER_TOKEN)        # ~3150 chars
OVERLAP_CHARS = int(150 * CHARS_PER_TOKEN)    # ~525 chars

def split_text_into_chunks(raw_text: str) -> List[Dict[str, Any]]:
    # Chuẩn hóa khoảng trắng dư thừa
    clean_text = re.sub(r'\r\n', '\n', raw_text)
    
    chunks = []
    start_idx = 0
    total_len = len(clean_text)
    chunk_index = 0

    while start_idx < total_len:
        end_idx = min(start_idx + TARGET_CHARS, total_len)
        
        # Nếu chưa chạm cuối văn bản, tìm điểm ngắt tự nhiên gần nhất
        if end_idx < total_len:
            # Ưu tiên tìm dấu xuống dòng
            split_pos = clean_text.rfind('\n', start_idx + OVERLAP_CHARS, end_idx)
            # Nếu không có, tìm dấu kết thúc câu
            if split_pos == -1:
                match = re.search(r'[.!?]\s', clean_text[start_idx + OVERLAP_CHARS:end_idx])
                if match:
                    split_pos = start_idx + OVERLAP_CHARS + match.end()
            # Nếu vẫn không có, tìm khoảng trắng từ
            if split_pos == -1:
                split_pos = clean_text.rfind(' ', start_idx + OVERLAP_CHARS, end_idx)
            
            if split_pos != -1:
                end_idx = split_pos

        chunk_text = clean_text[start_idx:end_idx].strip()
        
        if chunk_text:
            # Tạo chuỗi băm sha256 đảm bảo tính idempotent
            content_sha256 = hashlib.sha256(chunk_text.encode('utf-8')).hexdigest()
            token_count = int(len(chunk_text) / CHARS_PER_TOKEN)
            
            chunks.append({
                "chunk_index": chunk_index,
                "content": chunk_text,
                "token_count": token_count,
                "char_start": start_idx,
                "char_end": end_idx,
                "content_sha256": content_sha256
            })
            chunk_index += 1

        # Tiến con trỏ với bước nhảy có gối đầu (overlap)
        start_idx = max(start_idx + 1, end_idx - OVERLAP_CHARS)

    return chunks
```

### Bước 3: Đảm bảo Tính Bất biến (Idempotency) khi Lưu Trữ
Trước khi chèn vào bảng `document_chunks` và lưu vector vào ChromaDB:
- Luôn đối chiếu `(document_id, content_sha256)` theo chỉ mục `uq_chunk_doc_hash`.
- Nếu đã tồn tại phân đoạn có cùng mã băm, bỏ qua thao tác tạo embedding để tiết kiệm tài nguyên.

---

## Kiểm tra Kết quả (Verification)
1. Chạy hàm với văn bản mẫu 10,000 ký tự.
2. Kiểm tra độ dài từng phần tử `chunk['content']`: Đảm bảo không vượt quá 3,150 ký tự.
3. Kiểm tra phần đuôi của chunk `N` và phần đầu của chunk `N+1`: Xác nhận có đoạn trùng lặp khoảng 500 ký tự để bảo toàn ngữ cảnh.
