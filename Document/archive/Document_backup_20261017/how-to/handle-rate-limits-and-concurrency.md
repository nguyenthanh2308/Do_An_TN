# Cách Xử lý Giới hạn Tần suất (Rate Limits) & Kiểm soát Đồng thời

## Mục đích & Trường hợp Sử dụng
Hướng dẫn này dành cho kỹ sư phát triển backend khi tích hợp thư viện gọi API Google Gemini Free Tier. Mục tiêu là đảm bảo hệ thống không bao giờ bị gián đoạn do vượt quá hạn ngạch 15 RPM (Requests Per Minute) hoặc gặp sự cố `HTTP 429 Too Many Requests`.

---

## Điều kiện Tiên quyết
- Môi trường Python 3.11 với `asyncio`.
- Đã cài đặt SDK `google-genai`.
- Có API Key Gemini Free Tier hợp lệ trong biến môi trường `GEMINI_API_KEY`.

---

## Các Bước Thực hiện

### Bước 1: Khởi tạo Bộ đếm Đồng thời (Semaphore)
Để ngăn nhiều tác vụ chạy nền tranh chấp quota làm quá tải API cùng một thời điểm, chỉ cho phép duy nhất 1 cuộc gọi API diễn ra tại một thời điểm trong phạm vi tiến trình.

```python
import asyncio
from google import genai

# Giới hạn duy nhất 1 request gọi Gemini tại một thời điểm
gemini_semaphore = asyncio.Semaphore(1)
client = genai.Client(api_key="YOUR_GEMINI_API_KEY")
```

### Bước 2: Thiết lập Thuật toán Thử lại Lũy thừa (Exponential Backoff)
Tạo hàm wrapper bọc lấy lời gọi API với cơ chế bắt lỗi `HTTP 429` và thử lại tối đa 3 lần với thời gian chờ tăng dần: 2 giây, 8 giây, 32 giây.

```python
import asyncio
import logging
from google.genai.errors import APIError

logger = logging.getLogger(__name__)

async def call_gemini_with_backoff(prompt: str, model: str = "gemini-1.5-flash") -> str:
    delays = [2, 8, 32]
    
    async with gemini_semaphore:
        for attempt in range(len(delays) + 1):
            try:
                # Thực hiện gọi API đồng bộ trong thread pool nếu SDK chưa hỗ trợ native async
                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model=model,
                    contents=prompt,
                    config={"response_mime_type": "application/json"}
                )
                return response.text
            except APIError as e:
                # Kiểm tra mã lỗi 429 (Rate Limit) hoặc 503 (Service Unavailable)
                if e.code in (429, 503) and attempt < len(delays):
                    wait_time = delays[attempt]
                    logger.warning(
                        f"Gặp lỗi {e.code}. Thử lại lần {attempt + 1} sau {wait_time}s..."
                    )
                    await asyncio.sleep(wait_time)
                else:
                    logger.error(f"Lỗi không thể phục hồi từ Gemini API: {str(e)}")
                    raise e
```

---

## Kiểm tra Kết quả (Verification)
Chạy thử nghiệm mô phỏng gọi liên tục 5 requests đồng thời qua `asyncio.gather`:
- Quan sát log hệ thống: Các requests phải được xếp hàng tuần tự qua Semaphore, không xảy ra xung đột đồng thời.
- Nếu gặp mã `429`, hệ thống tự động tạm dừng đúng số giây quy định và tiếp tục xử lý thành công.

---

## Bảng Xử lý Sự cố (Troubleshooting)

| Triệu chứng | Nguyên nhân có thể | Cách khắc phục |
| :--- | :--- | :--- |
| Vẫn xuất hiện lỗi 429 sau 3 lần retry | Có tiến trình khác hoặc developer khác đang dùng chung một API Key | Tạo một Gemini API Key riêng biệt trên Google AI Studio |
| Tiến trình sinh đề thi bị treo lâu | Request trước đó gặp lỗi mạng nhưng không đặt timeout | Bổ sung tham số `timeout` trong cấu hình client gọi API |
