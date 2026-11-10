# Tra cứu cấu hình và giới hạn

Generation có thêm [Groq dự phòng](../specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md). Gemini là primary mặc định, embedding giữ nguyên. Ngày 28/10/2026, tuyến Kiro qua 9Router đã qua bảy unit test giả lập. Smoke test ban đầu có một MCQ hợp lệ sau một request HTTP 200; smoke test khi đặt Kiro lên đầu có một MCQ hợp lệ sau hai request HTTP 200, không gọi Gemini/Groq. `.env` máy thử hiện chọn Kiro làm primary theo yêu cầu người dùng. [FAQ Kiro](https://kiro.dev/faq/) không cho phép dùng subscription qua harness bên thứ ba để định tuyến request ngoài giao diện Kiro; không tính tuyến thử này vào năng lực demo. Đã đo đề 10/20 câu trên sáu học liệu ngày 05/11, nhưng chưa đạt số lượng/chất lượng; xem [kết quả nhiều nguồn](../reports/MULTI_DOCUMENT_GENERATION_REPORT_20261105.md). Chưa xác minh số dư quota live hoặc công suất đề ổn định. Xem [hướng dẫn demo](../how-to/prepare-ai-demo.md) trước khi lập ngân sách theo quota.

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
| `GENERATION_SEMANTIC_REVIEW_ENABLED` | `true` | Kiểm tra nội dung các ứng viên đã qua hậu kiểm cục bộ bằng một request riêng; dùng provider vừa sinh câu |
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

## Kiểm tra nội dung bằng model

Khi `GENERATION_SEMANTIC_REVIEW_ENABLED=true`, mỗi nhóm ứng viên hợp lệ có tối đa một request kiểm tra riêng. MCQ và TRUE_FALSE được kiểm tra trong hội thoại mới, ẩn đáp án đề xuất và nhãn Bloom. Câu tự luận gửi kèm đáp án mẫu và rubric. `GENERATION_REVIEW_PROVIDER=same` là mặc định tương thích: review dùng provider/model sinh câu. Giá trị `ninerouter` cố định giám khảo theo `NINEROUTER_GENERATION_MODEL`, kể cả khi generation chuyển sang dự phòng. Máy hiện tại chọn `ninerouter` theo yêu cầu giữ Claude kiểm chứng. Chọn provider riêng không biến verdict thành chứng nhận học thuật.

Request review dùng chung pacing, semaphore và ngân sách token/output/thời gian của provider. Review được tính vào `attempt_count` và usage; không có vòng retry riêng. Repair vẫn tối đa một lượt mỗi batch. `checkpoint_json.provider_events` đánh dấu `purpose=semantic_review`; checkpoint còn ghi `semantic_review_enabled` và `stage_timings_ms`.

Worker gọi `generate_questions(..., defer_semantic_repair=True)`. Slot bị verdict ngữ nghĩa loại được ghi `SEMANTIC_REPAIR_DEFERRED`, không sửa ngữ nghĩa ngay trong batch. Slot đó chuyển sang lượt sinh bổ sung hiện có, với kế hoạch nguồn được lập lại. Lỗi cục bộ/schema vẫn dùng tối đa một lượt repair mỗi batch. Gọi trực tiếp dịch vụ generation giữ mặc định `defer_semantic_repair=False`. Cờ này là tham số nội bộ, không phải biến môi trường hoặc tùy chọn API tạo job.

Lượt sinh bổ sung nhận lại lý do loại của đúng slot còn thiếu qua `repair_feedback`. Backend chỉ cho phép mã lỗi ngữ nghĩa xác định và hướng dẫn cố định; bỏ văn bản tùy ý, marker đã nhận câu, slot ngoài yêu cầu và lý do trùng. Không cộng lại feedback vào số lỗi hoặc thêm lượt retry.

Event review có thể ghi `actual_bloom_summary`: số ứng viên được nhận/bị loại theo Bloom và số bị loại chưa phân loại được. Đây là tổng hợp verdict, không lưu chuỗi suy luận của model.

Gemini review dùng `responseSchema` đã bỏ các ràng buộc wire `minimum`, `maximum`, `minItems`, `maxItems` để giảm độ phức tạp decoder. Kiểu, enum và trường bắt buộc vẫn được gửi; `ReviewVerdict` kiểm tra nghiêm tại backend như trước. [Probe tương thích dùng dữ liệu synthetic](../evidence/theory-optimization-20261105/gemini-synthetic-simple-schema.json) không chứng minh chất lượng câu hỏi thật hoặc mức Bloom.

Chỉ ba lỗi bao phủ từ vựng có thể chuyển sang review: `LOW_EVIDENCE_STEM_COVERAGE`, `LOW_EVIDENCE_ANSWER_COVERAGE`, `UNRELATED_EVIDENCE_QUOTE`. Chúng được ghi `LEXICAL_REVIEW_REQUIRED` và chỉ được nhận sau verdict hợp lệ. Thiếu verdict, lỗi provider hoặc đánh giá không xác định đều không cho phép nhận ứng viên. Khi tắt review, các lỗi này tiếp tục bị loại tại bước cục bộ. Mock không gọi review.

Các kiểm tra schema, slot, nguồn nguyên văn, vùng nguồn cho phép và cấu trúc Bloom vẫn có hiệu lực. Review không cho phép dùng câu hỏi/đáp án ôn tập làm căn cứ hoặc đổi ma trận để bù số câu. Nhãn Bloom chỉ được đổi trong tập mức mà slot cho phép. Chi tiết mã lỗi ở [hợp đồng câu hỏi](question-contract.md).

Verdict của model và bộ lọc heuristic đều có thể sai. Đề vẫn ở `DRAFT` và cần giảng viên duyệt; bật review chưa chứng minh chất lượng học thuật hoặc đạt benchmark.

Ảnh ngày 23/10 xác nhận Gemini generation 15 RPM/250K input TPM/500 RPD, embedding 100 RPM/30K TPM/1K RPD; Groq 30 RPM/8K TPM/1K RPD/200K TPD. Không dùng ảnh ngày trước hoặc biến cấu hình app như cam kết quota tương lai. [Bằng chứng và giới hạn](../reports/GROQ_FALLBACK_REPORT_20261023.md).

Đối tượng: người chuẩn bị môi trường demo và báo cáo thử nghiệm. Ràng buộc thiết kế lấy từ [SRS v1.4](../specifications/SRS.md) và [kiến trúc v1.3](../specifications/SYSTEM_ARCHITECTURE.md). Các model và quota bên dưới là quan sát trên project Free Tier ngày 22/10/2026, không phải hạn mức chung hoặc cam kết lâu dài.

## Biến cấu hình đã thống nhất trong hai tài liệu chuẩn

| Tên | Vai trò | Quy tắc |
| --- | --- | --- |
| `GEMINI_API_KEY` | Khóa gọi Developer API | Chỉ lưu ở backend; không gửi frontend, log hoặc commit |
| `GEMINI_GENERATION_MODEL` | Model sinh câu hỏi | Cấu hình theo model thực tế có quyền Free Tier |
| `GEMINI_EMBEDDING_MODEL` | Model tạo embedding | Kiểm tra tác vụ và chiều vector trước khi dùng |
| `EMBEDDING_DIMENSION` | Số chiều vector | `768`; đổi model không âm thầm đổi chiều |
| `RETRIEVAL_CANDIDATE_K` | Ứng viên tối đa cho mỗi query/chủ đề/tài liệu | `20` là mặc định thử nghiệm; hợp nhất nhiều tài liệu có thể vượt 20 ứng viên |

Backend hiện yêu cầu `DATABASE_URL`, `TEST_DATABASE_URL` và `JWT_SECRET` trong cấu hình môi trường. `JWT_SECRET` tối thiểu 32 ký tự; database test phải tách khỏi database ứng dụng. Không sao chép giá trị secret hoặc model ID từ tài liệu cũ. Xem [README chạy BE/FE](../../README.md) để tạo cấu hình từ `.env.example`.

## Chọn nhiều học liệu

Theo [bổ sung ngày 05/11](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md), request chọn đúng một dạng `document_id` hoặc `document_ids` có 1–20 UUID không trùng. Đây là giới hạn hợp đồng, không phải biến quota. Các nguồn phải cùng thuộc người gửi, còn hoạt động và `READY`.

Mục lục và vùng ôn tập được phân tích riêng từng tài liệu. Theo cho phép rõ ràng của người dùng ngày 05/11/2026, chỉ đoạn kiến thức trần thuật trong “Gợi ý nghiên cứu” được xét thêm. Câu hỏi, phương án MCQ, khóa đáp án và câu trả lời/bài giải mẫu vẫn bị loại. Đây là thay đổi phạm vi nguồn, không phải giảng viên xác nhận chất lượng.

Offset hoặc số chương giống nhau giữa hai file không dùng chung trạng thái lọc. Truy xuất kiểm tra chỉ mục từng tài liệu rồi hợp nhất ứng viên. Ngân sách context giữ ít nhất một chunk nguyên vẹn mỗi tài liệu, sau đó phân bổ lượt theo tài liệu/chương. Nếu không đủ, job nhận `MULTI_DOCUMENT_BUDGET_TOO_SMALL`; không tự bỏ nguồn hoặc cắt quote. QA lưu các vùng thực tế và phiên bản chính sách; checkpoint `source_policy_version`/`source_policy_summary` phân biệt chính sách backend đã dùng.

Planner ưu tiên phân bố kiến thức giữa các nguồn. Số chunk hoặc số mệnh đề heuristic không là trần số câu được nhận. Chọn nhiều nguồn không bảo đảm mỗi nguồn có câu được trích dẫn. Đối chiếu `selected_documents` với `sources[].document_id` để xem phần thực dùng. Nhiều nguồn có thể tăng số query, token và thời gian chờ; không suy ra cải thiện chất lượng hoặc thời gian từ số nguồn.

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

Lỗi dịch vụ giám khảo dùng các mã `SEMANTIC_REVIEW_UNAVAILABLE`, `SEMANTIC_REVIEW_RATE_LIMIT`, `SEMANTIC_REVIEW_QUOTA_EXHAUSTED`, `SEMANTIC_REVIEW_PROVIDER_ERROR`, `SEMANTIC_REVIEW_BUDGET_TOO_LARGE`. Worker dừng an toàn và giữ các câu đã kiểm chứng; không đổi giám khảo hoặc gán cooldown lỗi này cho provider sinh câu. Ngân sách review quá nhỏ không được giải quyết bằng cắt quote. Chưa triển khai chia nhóm review theo token.
