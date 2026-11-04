# Tra cứu cấu hình và giới hạn

Generation có thêm [Groq dự phòng](../specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md). Gemini là primary mặc định, embedding giữ nguyên. Ngày 28/10/2026, tuyến Kiro qua 9Router đã qua bảy unit test giả lập. Smoke test ban đầu có một MCQ hợp lệ sau một request HTTP 200; smoke test khi đặt Kiro lên đầu có một MCQ hợp lệ sau hai request HTTP 200, không gọi Gemini/Groq. `.env` máy thử hiện chọn Kiro làm primary theo yêu cầu người dùng. [FAQ Kiro](https://kiro.dev/faq/) không cho phép dùng subscription qua harness bên thứ ba để định tuyến request ngoài giao diện Kiro; không tính tuyến thử này vào năng lực demo. Chưa đo đề nhiều câu hoặc quota theo đề. Xem [hướng dẫn demo](../how-to/prepare-ai-demo.md) trước khi lập ngân sách theo quota.

## Generation fallback và pacing

| Biến | Mặc định | Quy tắc |
| --- | --- | --- |
| `GROQ_API_KEY` | Trống | Chỉ backend `.env`; thiếu key thì không gọi Groq |
| `GROQ_GENERATION_MODEL` | `openai/gpt-oss-120b` | Model được người dùng chọn; chỉ Free Plan đã xác nhận |
| `NINEROUTER_API_KEY` | Trống | Khóa thử nghiệm 9Router; chỉ backend `.env`, không dùng để dự trù năng lực demo |
| `NINEROUTER_GENERATION_MODEL` | `kr/claude-sonnet-4.5` | Tuyến Kiro cố định, không dùng combo có thể tự chuyển sang provider trả phí |
| `NINEROUTER_FALLBACK_ENABLED` | `false` | Không dùng Kiro làm fallback khi Gemini là primary; không ảnh hưởng lựa chọn primary nêu dưới |
| `GENERATION_PRIMARY_PROVIDER` | `gemini` | Chọn `ninerouter` trên máy thử để gọi Kiro trước, rồi Gemini → Groq khi lỗi vận hành; `.env` máy hiện tại đã chọn tuyến này theo yêu cầu người dùng |
| `GENERATION_FALLBACK_ENABLED` | `true` | Sau lỗi vận hành của primary, thử các provider dự phòng đã có key theo thứ tự cấu hình |
| `GENERATION_QUOTA_PACING_ENABLED` | `true` | Giới hạn theo tiến trình; không điều phối đa worker/client khác |
| `GEMINI_GENERATION_RPM_BUDGET` | `12` | Ngân sách app, dưới snapshot trần 15 RPM |
| `GEMINI_GENERATION_TPM_BUDGET` | `180000` | Ước lượng bảo thủ gồm phần dự trữ output; quota Google thực là input TPM |
| `GROQ_GENERATION_RPM_BUDGET` | `20` | Ngân sách app, dưới snapshot trần 30 RPM |
| `GROQ_GENERATION_TPM_BUDGET` | `7000` | Dưới trần 8.000 TPM; không tính đây là context window |
| `GROQ_MAX_COMPLETION_TOKENS` | `1536` | Dự trữ output cho từng request 1–2 slot, gồm phần reasoning theo provider |
| `NINEROUTER_GENERATION_RPM_BUDGET` | `4` | Mức pacing nội bộ thử nghiệm; không phải quota Kiro |
| `NINEROUTER_GENERATION_TPM_BUDGET` | `30000` | Trần token bảo thủ theo ứng dụng; không phải quota Kiro |
| `NINEROUTER_BATCH_SIZE` | `5` | Số slot tối đa mỗi request Kiro; nhóm có thể tách nhỏ nếu vượt ngân sách context |
| `NINEROUTER_MAX_COMPLETION_TOKENS` | `4096` | Output tối đa cho từng request Kiro; tăng theo nhóm 4 slot |
| `NINEROUTER_WALL_TIMEOUT_SECONDS` | `90` | Giới hạn thời gian toàn bộ một request 9Router, kể cả stream kéo dài; quá hạn sẽ chuyển provider nếu khả dụng |

Groq dùng `tiktoken==0.14.0`, encoding `o200k_harmony` cho model GPT-OSS; cộng 25% và 256 token để chừa envelope, rồi đối chiếu usage thật. Nếu tokenizer chưa sẵn sàng, dùng ước lượng byte bảo thủ, có thể chậm hơn. 9Router/Kiro dùng endpoint OpenAI-compatible cục bộ; bản đang thử trả SSE và có thể bọc JSON trong Markdown, backend đã xử lý cả hai. Không tải model/GPU local. Quota ngày vẫn do provider thi hành; không có bộ đếm số dư account live.

`provider_model` sau checkpoint là model thực tế hoặc `mixed`; `checkpoint_json.question_provenance` ghi từng slot. API/exam schema không đổi. Cooldown quota ngày bảo thủ 24 h và lỗi tạm sau retry 60 s nằm trong RAM, mất khi restart; không đại diện thời điểm reset provider.

Từ bản tối ưu ngày 28/10, Kiro trả 429 sẽ chuyển sang Gemini ngay nếu Gemini khả dụng, không chờ toàn bộ `Retry-After` của 9Router. Một request 9Router bị giới hạn tổng thời gian 90 giây; timeout cũng chuyển provider nếu khả dụng. `checkpoint_json.provider_events` ghi `request_latency_ms` và `quota_wait_ms` để tách thời gian gọi model với thời gian pacing. Thay đổi này cần khởi động lại backend; các job đang chạy từ tiến trình cũ không nhận mã mới. Bài thử giả lập 20 slot hợp lệ giảm từ 10 xuống 5 request Kiro; đây chưa phải đo hiệu năng hoặc tỷ lệ câu hợp lệ trên model thật.

Nếu một slot bị loại, lượt sửa nhận phản hồi ngắn theo mã lỗi chất lượng. Bộ kiểm tra cũng loại MCQ bậc cao khi đáp án đúng gần như chỉ lặp lại nội dung stem; đây là bộ lọc từ vựng bảo thủ, không thay thế việc giảng viên soát xét ngữ nghĩa.

Ảnh ngày 23/10 xác nhận Gemini generation 15 RPM/250K input TPM/500 RPD, embedding 100 RPM/30K TPM/1K RPD; Groq 30 RPM/8K TPM/1K RPD/200K TPD. Không dùng ảnh ngày trước hoặc biến cấu hình app như cam kết quota tương lai. [Bằng chứng và giới hạn](../reports/GROQ_FALLBACK_REPORT_20261023.md).

Đối tượng: người chuẩn bị môi trường demo và báo cáo thử nghiệm. Ràng buộc thiết kế lấy từ [SRS v1.4](../specifications/SRS.md) và [kiến trúc v1.3](../specifications/SYSTEM_ARCHITECTURE.md). Các model và quota bên dưới là quan sát trên project Free Tier ngày 22/10/2026, không phải hạn mức chung hoặc cam kết lâu dài.

## Biến cấu hình đã thống nhất trong hai tài liệu chuẩn

| Tên | Vai trò | Quy tắc |
| --- | --- | --- |
| `GEMINI_API_KEY` | Khóa gọi Developer API | Chỉ lưu ở backend; không gửi frontend, log hoặc commit |
| `GEMINI_GENERATION_MODEL` | Model sinh câu hỏi | Cấu hình theo model thực tế có quyền Free Tier |
| `GEMINI_EMBEDDING_MODEL` | Model tạo embedding | Kiểm tra tác vụ và chiều vector trước khi dùng |
| `EMBEDDING_DIMENSION` | Số chiều vector | `768`; đổi model không âm thầm đổi chiều |
| `RETRIEVAL_CANDIDATE_K` | Ứng viên tối đa cho mỗi query chủ đề | `20` là mặc định thử nghiệm; không vượt số chunks hiện có |

Backend hiện yêu cầu `DATABASE_URL`, `TEST_DATABASE_URL` và `JWT_SECRET` trong cấu hình môi trường. `JWT_SECRET` tối thiểu 32 ký tự; database test phải tách khỏi database ứng dụng. Không sao chép giá trị secret hoặc model ID từ tài liệu cũ. Xem [README chạy BE/FE](../../README.md) để tạo cấu hình từ `.env.example`.

## Điều phối embedding đã code, cập nhật sau thử OS.pdf

| Biến | Mặc định | Ý nghĩa |
| --- | ---: | --- |
| `EMBEDDING_BATCH_SIZE` | 8 | Số đầu vào tối đa mỗi HTTP synchronous `batchEmbedContents` |
| `EMBEDDING_REQUESTS_PER_MINUTE` | 80 | Ngân sách theo số đầu vào/phút, không chỉ số HTTP |
| `EMBEDDING_TOKENS_PER_MINUTE` | 24000 | Ngân sách token ước lượng/phút, heuristic ký tự có hệ số 1,25 |
| `EMBEDDING_CACHE_DIRECTORY` | `data/embedding_cache` | Cache vector theo nội dung/model/dimension, không lưu API key hoặc nguyên văn đầu vào |

Đây là ngân sách ứng dụng bảo thủ, không phải hạn mức Google đã xác minh. Dùng một worker trong demo; limiter/semaphore chỉ điều phối trong một tiến trình. Client khác dùng cùng project vẫn có thể gây 429. Cache/manifest lưu sau từng lô, retry giữ UUID chunk; chưa thêm chính sách TTL/xóa cache khi xóa học liệu. Không thay đổi biến production để chạy bài QA.

## Giới hạn và trạng thái

| Tham số | Giá trị/ý nghĩa |
| --- | --- |
| Upload | PDF/DOCX/TXT; tối đa 20 MiB |
| Văn bản trích xuất | Dưới 100 ký tự không trắng → `EXTRACTION_FAILED`; không OCR |
| Chunk | Mục tiêu khoảng 800 token, overlap khoảng 150; tài liệu ngắn có thể một chunk |
| Trần token chunk | Mốc 900 sau khi xác minh token; 1 token ≈ 3,5 ký tự chỉ là ước lượng cắt sơ bộ |
| Context | Chọn theo ngân sách gồm prompt, nguồn, schema, output dự trữ và headroom; không cố định số chunks |
| Generation | 1–50 câu mỗi yêu cầu; tối đa một job `RUNNING` trong demo |
| Provider concurrency | Một lượt gọi Gemini tại một thời điểm cho generation/embedding trong một tiến trình |
| Quota Gemini | Theo [ảnh project ngày 22/10/2026](../evidence/gemini-free-tier-quota-2026-10-22.png): `gemini-3.5-flash-lite` 15 RPM/250K TPM/500 RPD; Gemini Embedding 1 100 RPM/30K TPM/1K RPD. Không áp hạn mức này cho model khác hoặc project khác. |
| Lỗi tạm thời | Tối đa ba retry sau lượt đầu; 2/8/32 giây + jitter 0–1 giây; tôn trọng `Retry-After`/`RetryInfo` dài hơn. Embedding 429 không có hint chờ tối thiểu 60 s. |
| Lỗi cấu trúc | Tối đa một repair prompt mỗi batch, tính riêng vào quota |
| Poll UI | Mỗi 3 giây khi đang xem job; dừng ở trạng thái terminal; tăng khoảng khi `429` |

## Mục tiêu đo, chưa phải kết quả

| Chỉ số | Mục tiêu thực nghiệm |
| --- | --- |
| Index 50 trang | p95 < 60 giây |
| Sinh 20 câu | p95 < 30 giây, tính từ POST được nhận đến trạng thái terminal, gồm chờ/quota/retry |
| Retrieval một đề | p95 < 2 giây; báo riêng thời gian embedding query |
| CRUD không gọi LLM/index/export | p95 < 500 ms |

Backend hiện cấu hình `gemini-3.5-flash-lite` cho generation và `gemini-embedding-001` cho embedding 768 chiều; REST adapter dùng `httpx` 0.28.1. Bài [OS.pdf 185 trang](../reports/OS_PDF_TEST_REPORT_20261023.md) đã READY sau 442,51 s và có ba job 20/20 SUCCEEDED, nhưng còn lỗi ngữ nghĩa/Bloom; p95 quan sát 42,82 s vượt 30 s. Không coi trạng thái job là nghiệm thu chất lượng. Xem [benchmark](../reports/BENCHMARK_REPORT.md) và [hướng dẫn quota](../how-to/run-generation-job.md).
