# Frontend — Exam Studio

Giao diện Next.js, TypeScript và Tailwind CSS kết nối backend FastAPI.
Đọc [README gốc](../README.md) để cài cấu hình, chạy BE/FE và cấp tài khoản.

## Chạy frontend đã cài dependencies

Mở PowerShell khi backend đã chạy ở cổng 8000:

```powershell
Set-Location C:\Users\MSI\Do_An_TN\frontend
$env:NEXT_PUBLIC_API_URL = "http://localhost:8000/api/v1"
npm.cmd run dev -- --hostname localhost --port 3000
```

Mở `http://localhost:3000`. Giữ cổng 3000 để khớp cấu hình CORS hiện tại.
Không đưa khóa AI hoặc JWT secret vào frontend.

## Kiểm thử và tài liệu

- [Checklist test tay](../Document/how-to/manual-test.md).
- [Chuẩn bị demo và quota](../Document/how-to/prepare-ai-demo.md).
- [Tham chiếu API](../Document/reference/api-contract.md).
- [Chạy bản build](../README.md#5-chạy-frontend-bằng-bản-build).

Các script hiện có: `dev`, `build`, `start`, `lint`.
Khi đổi `NEXT_PUBLIC_API_URL`, khởi động lại dev server hoặc build lại trước khi start.
