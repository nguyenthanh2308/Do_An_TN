# Kiểm thử generation dự phòng Groq — 23/10/2026

Đối tượng: người triển khai và giảng viên cần đối chiếu bằng chứng. Fallback Gemini → Groq đã chạy được qua API thật và giữ câu theo checkpoint. **Chưa đạt nghiệm thu chất lượng nội dung/Bloom hoặc tốc độ đề 20 câu khi dùng Groq.**

## Điều kiện và phạm vi

- Gemini generation: `gemini-3.5-flash-lite`, Free Tier; Groq generation: `openai/gpt-oss-120b`, Free Plan. Người dùng xác nhận không bật thanh toán cho cả hai. Không chọn API/model/tier trả phí.
- Embedding vẫn `gemini-embedding-001`, 768 chiều. Groq chỉ dự phòng generation, không chữa lỗi quota embedding/index/retrieval/kiểm trùng.
- Adapter REST dùng `httpx` 0.28.1. Tokenizer Groq `tiktoken` 0.14.0, `o200k_harmony`; không dùng SDK Groq/OpenAI để gửi request. `google-genai` 2.32.0 đã cài nhưng không phải adapter thực thi.
- Máy: Windows 11, Ryzen 5 5600H, RAM 23,4 GiB, Radeon RX 5500M; Python 3.13.15, PostgreSQL 18, Chroma 1.5.9. Không tải model hoặc chạy inference trên GPU local.
- Học liệu là OS.pdf 185 trang đã READY, 180 chunk. Context loại mục lục và câu hỏi ôn tập có sẵn; không dùng ngân hàng câu hỏi.
- Cổng QA 8002, DB `do_an_tn_test`, upload/Chroma/cache QA riêng. Pytest dùng `do_an_tn_phase7_tests`, vô hiệu hóa cả hai API key. Không xóa dữ liệu thử trước.
- Đo HTTP từ trước POST tới polling thấy terminal, mỗi 3 giây; gồm retrieval, quota và retry. Probe nhỏ chạy riêng để xác minh khóa; có một probe 97 token Groq trong giai đoạn thử, nên không gọi đây là benchmark tải cô lập nghiêm ngặt.

## Đã triển khai

1. Gemini vẫn là primary. Chỉ dùng Groq khi có key, bật fallback và primary gặp lỗi vận hành đủ điều kiện. JSON/schema sai không tạo vòng đổi provider vô hạn.
2. Bảo toàn câu primary đã được chấp nhận và chỉ chuyển slot còn thiếu. Nếu Groq lỗi ở nhóm sau, giữ kết quả hợp lệ của nhóm trước. Không đổi `Idempotency-Key`, không sinh lại câu đã lưu.
3. Groq dùng `json_schema`, `strict: true`, `reasoning_effort=low`, 1–2 slot/request. Tất cả object đóng `additionalProperties=false`, mọi property đều required. Kết quả vẫn qua Pydantic, nguồn và kiểm trùng; strict JSON không chứng minh đúng kiến thức.
4. Chọn quote ưu tiên và các câu lân cận của cùng chunk. Quote/offset không bị cắt hoặc viết lại. Request vượt budget bị từ chối hoặc chia nhóm slot nhỏ hơn.
5. Pacing mặc định Gemini 12 RPM/180.000 token ước lượng/phút; Groq 20 RPM/7.000 token budget/phút. Groq đếm bằng tokenizer tương thích, cộng 25% và 256 token headroom, dự trữ tối đa 1.536 output token. Cách đóng gói schema/message của Groq có thể khác local; `usage` thật là số đo cuối. Bộ điều phối giải phóng phần reserve thừa khi có usage.
6. Tôn trọng `retry-after`; tối đa ba retry transport sau lượt đầu. Ngân sách repair mỗi batch gốc vẫn tối đa một, chia sẻ giữa các provider. Token/requests của retry và repair đều tính riêng.
7. Lưu `provider_events`, `question_provenance` theo slot trong checkpoint. `provider_model` sau checkpoint là model thực tế hoặc `mixed`, không giả gán mọi câu cho Gemini.
8. Khóa đọc từ `.env` do người dùng tự nhập. Không ghi key/Authorization/prompt vào checkpoint hoặc báo cáo. Chỉ lưu HTTP/usage/rate headers đã chọn.

Pacer/cooldown nằm trong RAM, chỉ áp dụng một tiến trình. Sau tín hiệu quota ngày, circuit breaker bảo thủ giữ provider 24 giờ; đây không phải thời gian reset chính thức. Restart mất counter/cooldown. Chưa có scheduler phân tán hoặc bảng số dư quota live.

Encoding được đối chiếu với [tokenizer GPT-OSS chính thức](https://github.com/openai/gpt-oss/blob/main/gpt_oss/tokenizer.py); cấu hình strict đối chiếu [Structured Outputs của Groq](https://console.groq.com/docs/structured-outputs). Việc đếm local còn chừa margin cho envelope, không gọi đó là phép đo token provider chính xác tuyệt đối.

## Regression

Backend bản cuối đạt **77/77** trong 35,38 s theo thứ tự mặc định, không lỗi/skip. Có 14 ca mới cho fallback, budget, retry, bảo toàn kết quả và provenance; 63 ca cũ tiếp tục đạt. JUnit: [mặc định](../../evidence/groq-fallback-20261023/pytest-77.xml), [đảo module](../../evidence/groq-fallback-20261023/pytest-77-reverse.xml). Hai thứ tự module không chứng minh mọi hoán vị/nhánh đã phủ. Không sửa frontend; các phép thử API không được gọi là đã lặp toàn bộ E2E bằng UI.

## Tất cả các lượt thử

Không gộp các phiên bản hoặc bỏ baseline chậm khỏi báo cáo.

| Lượt | Điều kiện | Kết quả | Thời gian quan sát | Bằng chứng |
| --- | --- | --- | ---: | --- |
| Groq smoke | Gemini quota ngày được giả lập; Groq thật; 2 câu mức trung bình, chương 3 | 2/2, HTTP 200, nguồn khớp | 2,26 s | `smoke.json` |
| Groq baseline | Pacing theo byte quá bảo thủ; đề 20 câu | Hủy có chủ đích, giữ 10 câu; startup xác nhận CANCELLED | Yêu cầu hủy sau 517,70 s; trạng thái terminal sau 525,59 s theo DB | `baseline-cancel-request.json`, `trials.json` |
| Groq tối ưu tokenizer | Giả lập primary hết quota ngày; Groq và embedding thật/cache; cùng PDF, 20 câu, 40/40/20, bốn dạng | SUCCEEDED 20/20; 5 mỗi dạng, năng lực 8/8/4 | 247,91 s, khoảng 4 phút 8 giây | `groq-api-results.json`, `trials.json` |
| Gemini primary, không giả lập lỗi | Groq được cấu hình nhưng không cần dùng; cùng PDF/ma trận | SUCCEEDED 20/20; 5 mỗi dạng, năng lực 8/8/4 | 27,57 s | `gemini-api-results.json`, `trials.json` |

Gemini hết quota ngày trong ca fallback là **lỗi chủ động chèn trong QA**, không phải cố dùng cạn quota Google. Không có nhánh giả lập này trong mã ứng dụng production. Probe kết nối riêng cho Gemini/Groq đều HTTP 200; một probe không chứng minh hạn mức hoặc chất lượng.

### Số liệu provider của hai job hoàn tất

| Chỉ số | Groq tối ưu | Gemini primary |
| --- | ---: | ---: |
| HTTP generation đã ghi checkpoint | 14 | 4 |
| HTTP generation lỗi | 0/14 | 0/4 |
| Repair prompt | 2, ở hai batch khác nhau | 0 |
| `INVALID_QUESTION_SCHEMA` đã ghi | 2, đã phục hồi | 0 |
| Tổng usage token provider trả | 21.415 | 139.557 |
| Nguồn khớp chuỗi/vùng cho phép | 26/26 | 38/38 |
| Chương có nguồn trong đề | Cả 7 | Cả 7 |
| Lỗi job terminal | 0/1 | 0/1 |

`usage` của Gemini/Groq không có cùng cơ chế quota/cache, nên không dùng bảng này để xếp hạng chất lượng hoặc giá. Prompt, số câu/request và thời gian chờ khác nhau. Baseline bị hủy có 8 HTTP 200/11.570 token trong checkpoint của 10 câu; có thể còn request đang bay/chưa checkpoint lúc dừng. Không coi các số này là toàn bộ usage của baseline.

Mỗi cấu hình hoàn tất chỉ có n=1. **Không công bố p50/p90/p95 như kết quả nghiệm thu**; cần ít nhất 30 job đa dạng theo SRS. Lượt Gemini 27,57 s không xóa các mẫu chậm ngày trước. Groq 247,91 s vượt mục tiêu 30 s; trong tình huống primary thật phải retry trước khi failover, tổng thời gian còn có thể dài hơn.

## Đánh giá thủ công Groq: chưa đạt

Agent đã đọc cả 20 stem, đáp án và 26 nguồn của đề `8b9fc987-e65e-4913-ae59-25697d781c43`. Chưa có rubric giảng viên/gold labels. Các ví dụ dưới không phải tỷ lệ lỗi thống kê của mọi model hoặc mọi học liệu.

| Câu | Lỗi quan sát | Ảnh hưởng |
| --- | --- | --- |
| 4 | Đáp án bổ sung cách so từ điển và điều kiện autosave không có trong quote | Chi tiết chưa được nguồn chứng minh |
| 12 | Diễn giải tiêu chí xử lý deadlock thành chính sách ưu tiên lập lịch | Lệch ngữ cảnh kiến thức |
| 16 | Biến ví dụ dining philosophers trong đồng bộ tiến trình thành bàn luận làm việc học thuật độc lập/hợp tác | Câu hỏi lạc khỏi môn hệ điều hành |
| 20 | Tự khẳng định ưu/nhược điểm độ trễ và bảo mật của filesystem mà quote không hỗ trợ | Đáp án có suy diễn chưa được chứng minh |
| 10/15/18/19 | Hỏi nhớ lại nhưng gán Analyze/Apply/Evaluate/Create | Enum hợp lệ nhưng sai thao tác tư duy |
| 16/17 | Stem chứa mã evidence nội bộ | Không nên duyệt/xuất nguyên trạng; cần sửa hoặc sinh lại |

[Quan sát chi tiết](../../evidence/groq-fallback-20261023/manual-observations.json). Đề Groq thử nghiệm vẫn để DRAFT; không thực hiện REVIEWED/xuất bản chỉ để tuyên bố thành công. Fallback đủ số câu không có nghĩa câu đúng nguồn/Bloom. Context gọn giúp quota nhưng có thể mất ngữ cảnh bao quanh; cần bổ sung chủ đề/chương và kiểm chứng ngữ nghĩa trước nghiệm thu.

## Quota Gemini/Groq cho kế hoạch demo

| Provider/tác vụ | RPM | TPM | RPD | TPD | Độ chắc chắn |
| --- | ---: | ---: | ---: | ---: | --- |
| Gemini 3.5 Flash Lite | 15 | 250.000 input token/phút | 500 | Không có trong ảnh | Ảnh đúng project do người dùng gửi ngày 23/10 |
| Gemini Embedding 1 | 100 | 30.000 | 1.000 | Không có trong ảnh | Ảnh hiển thị dùng RPD “–”, không coi là 0 |
| Groq GPT-OSS 120B | 30 | 8.000 | 1.000 | 200.000 | Ảnh organization; HTTP thật xác nhận TPM=8.000 và RPD=1.000 |

Gemini trong ảnh: 6/15 RPM, 201,26K/250K TPM, 52/500 RPD. Tại mốc ảnh, 201,26K là khoảng 80,5% trần token/phút, không phải phần trăm ngày. Số dư không cố định sau khi chụp. Không thể truy vấn đầy đủ quota Google live chỉ bằng một Gemini API key; preflight không giả vờ đã làm điều đó.

- Nếu chỉ chia RPD: `(500 − 52) / 4 = 112` đề hoặc `/8 = 56` đề. Đây là ví dụ kế hoạch tại mốc ảnh, không phải năng lực bảo đảm; còn TPM/RPM, repair/retry và client khác.
- Nếu tạm dùng 21.415 **total usage token**/đề Groq để tính bảo thủ, `200.000 / 21.415 ≈ 9` đề/ngày khi không có việc khác. Groq có thể không tính cached token vào rate limit; chưa trừ cache hoặc suy ra số dư TPD từ header. Không cam kết tạo được 9 đề.
- Với bản thử này, Gemini primary dùng bốn HTTP generation nhưng khoảng 139.557 total usage token/đề; token/phút mới là giới hạn cần lưu ý khi bấm sinh liên tiếp. TPM của Gemini là input, không lấy toàn bộ total usage làm phép đo input chính xác.
- Groq không cứu được quota embedding đã hết. Dù tài liệu READY, query mới và kiểm trùng stem mới vẫn có thể cần Gemini embedding.

Xem [hướng dẫn demo](../../how-to/prepare-ai-demo.md): index trước, một job mỗi lần, ngừng benchmark/client khác, kiểm tra Limits trước buổi demo và chừa thời gian chờ. Hạn mức là giới hạn chứ không phải SLA; không bảo đảm nhà cung cấp không lỗi.

## Truy vết yêu cầu và kiểm thử

| Yêu cầu/ticket | Bằng chứng | Trạng thái | File/rủi ro còn mở |
| --- | --- | --- | --- |
| Generation dự phòng | Smoke thật; Groq API 20/20; primary giả lập lỗi chỉ trong QA | Đạt các ca đã thử | `generation_fallback.py`; chưa thử mọi nguyên nhân outage ở API thật |
| Không mất câu tốt, slot thiếu, lỗi provider sau | Test primary partial, transport, Groq lỗi nhóm sau, schema unknown ID | Đạt regression | `test_generation_fallback.py`; câu chưa checkpoint có thể mất khi process bị dừng |
| Quota pacing/retry | Tokenizer GPT-OSS; test rolling minute/oversize/Retry-After; baseline chậm được giữ | Đạt ca thử, chưa phải chống mọi 429 | Một tiến trình; không biết số dư của client khác |
| Provenance model | DB ghi Groq cho job fallback và Gemini cho job primary; checkpoint từng slot | Đạt | `job_runner.py`; hỗn hợp model có test metadata, chưa có job mixed thật |
| Tài khoản/owner/schema/export cũ | Full suite mới; các ca cũ tiếp tục đạt | Xem JUnit | Không sửa frontend hoặc render/export đề Groq chưa đạt nội dung |
| Kế hoạch demo | Ảnh quota mới, probe hai provider 200, script preflight | Có bằng chứng cấu hình/kết nối | Snapshot không phải số dư live, embedding vẫn phụ thuộc Gemini |
| NFR/chất lượng | n=1 mỗi cấu hình; Groq 247,91 s; lỗi nguồn/Bloom thủ công | Chưa đạt nghiệm thu | Không thay tiêu chuẩn 30 s hoặc gọi mô hình 120B là bằng chứng chất lượng |

## Tài liệu và bằng chứng

[Addendum thay đổi](../../specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md) nêu ngoại lệ Groq Free Plan cho quy tắc Gemini-only. Đây là yêu cầu mới của người dùng, không đánh dấu GVHD đã duyệt lại. Bản Word baseline đọc kèm addendum, chưa gộp thay đổi.

[Evidence](../../evidence/groq-fallback-20261023) lưu ảnh quota, smoke, kết quả thô, checkpoint/provenance, quan sát nội dung, preflight và JUnit. Không chép `.env`, khóa, browser profile hoặc nguyên văn toàn bộ giáo trình vào evidence. Không dùng Git, không xóa dữ liệu/tài liệu cũ.
