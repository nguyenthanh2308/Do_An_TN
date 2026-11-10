# Sinh đề từ nhiều học liệu và kiểm tra chất lượng — 05/11/2026

**Tính năng nhiều nguồn đã triển khai; khả năng sinh đủ đề đúng đáp án và Bloom chưa đạt nghiệm thu.** Giữ nguyên số câu, ma trận 20/60/20 và các câu đạt ở DRAFT. Claude qua 9Router là tuyến sinh chính và được cố định làm giám khảo theo lựa chọn của chủ dự án. Tuyến sinh dự phòng vẫn giữ như trước; giám khảo không tự đổi khi generation chuyển tuyến. Không thêm Groq làm người chấm chéo, không bật API trả phí.

## Thay đổi nghiệp vụ và kỹ thuật

- Giao diện chọn 1–20 học liệu READY của chính giảng viên. API cũ `document_id` còn dùng được; API mới nhận `document_ids`. Không bắt ghép các tài liệu không liên quan vào cùng một câu.
- Hai bảng `job_documents` và `exam_documents` giữ toàn bộ tập nguồn. Mỗi chứng cứ trả tên tài liệu, chunk và vị trí ký tự từ PostgreSQL. RAG chỉ truy xuất trong tập nguồn đã chọn và kiểm tra từng chỉ mục trước khi gọi model.
- Ngân sách ngữ cảnh chia theo tài liệu/chương, giữ quote nguyên vẹn. Không đủ chỗ giữ một đoạn của mỗi nguồn thì báo `MULTI_DOCUMENT_BUDGET_TOO_SMALL`. Số chunk không dùng làm mức trần kiến thức.
- Theo xác nhận của chủ dự án, cho phép đoạn giảng giải dưới nhãn rõ “Gợi ý nghiên cứu”. Vẫn loại câu ôn tập, phương án, đáp án mẫu, nhãn đáp án inline và các đoạn trả lời tiếp theo. Bộ nhận diện là heuristic định dạng, chưa phải bộ phân loại ngữ nghĩa mọi dạng ngân hàng câu hỏi.
- Kiểm tra nội dung dùng hội thoại mới; giấu đáp án MCQ/TRUE_FALSE, lời giải và nhãn Bloom. `GENERATION_REVIEW_PROVIDER=ninerouter` cố định model kiểm chứng theo cấu hình Claude hiện tại. Lỗi mạng/quota/auth/budget của giám khảo có mã riêng, không kích hoạt generation failover hoặc gán cooldown cho provider sinh câu. UNKNOWN bị loại. Cùng model vẫn có thể mắc lại lỗi; verdict không thay giảng viên thẩm định.
- Giữ câu hợp lệ khi câu khác lỗi; chỉ sinh lại slot thiếu, giới hạn lượt sửa và sinh bù. Cấm hạ ma trận, lấy câu từ đề cũ hoặc nhận câu sai chỉ để đủ số lượng.
- Chính sách nguồn v3 thêm các ca phương án `A:`/`B:` viết liền, nhãn đáp án sau dấu gạch, footer Đúng/Sai và chỉ dẫn sau gạch Unicode. Test tái hiện đỏ → xanh; [proof](../../evidence/multi-document-20261105/source-policy-v3-range-proof.json) xác nhận vùng nguồn của sáu tài liệu gốc không đổi so với v1. Phép đo trước thay cờ pin không được ghi nhầm là chạy lại trên mọi byte code mới.
- Chặn trường hợp lời giải tự thừa nhận nguồn có lỗi/mâu thuẫn rồi vẫn dùng lỗi đó để chấm. `SOURCE_FACT_CONFLICT` chỉ phát hiện dấu hiệu rõ trong văn bản; không chứng minh mọi sự kiện của nguồn là đúng.

[Đặc tả bổ sung và AC](../../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md), [API](../../reference/api-contract.md), [hợp đồng câu hỏi](../../reference/question-contract.md).

## Đối chiếu chức năng với bằng chứng

| Yêu cầu / ticket | Bằng chứng test | Trạng thái | File và giới hạn |
| --- | --- | --- | --- |
| Nhiều nguồn, tương thích một nguồn, idempotency | `test_multiple_documents.py`: hai dạng input, cùng tập đảo thứ tự, hash job lịch sử, owner/READY/xóa mềm | Đạt các ca tự động | `schemas/job.py`, `endpoints/jobs.py`; không suy ra đã thử mọi tranh chấp đồng thời |
| Liên kết và lịch sử dữ liệu | Migration QA riêng; digest tám bảng cũ không đổi, 23/23 job và exam có backfill; FK RESTRICT/clone/đề cũ có test | Đạt migration đã thử | `0002_multiple_documents.py`, `document_association.py`; backup chưa diễn tập restore toàn bộ |
| Nguồn đúng tập đã chọn | `test_multi_document_rag.py`: index hỏng, sai metadata, sai owner, offset trùng tài liệu khác; UI thật kiểm quote/chunk/document | Đạt các ca kỹ thuật | `rag/retriever.py`, `rag/budget.py`, `verifier.py`; quote tồn tại chưa chứng minh đáp án đúng |
| Chỉ dùng giảng giải được phép | `test_study_explanations.py`: câu hỏi/options/answer inline, đóng trạng thái qua chunk, không lẫn tài liệu | Đạt các định dạng đã thử | `rag/source_policy.py`; định dạng không nhãn và mọi ngân hàng câu hỏi chưa thể chứng minh bằng heuristic |
| Cố định giám khảo khi generation chuyển tuyến | `test_review_provider_policy.py`: Gemini sinh → Claude kiểm chứng; 429/quota/auth/timeout/budget giám khảo; không cooldown producer/đổi giám khảo; giữ peer | Đạt trong test; lượt 20 cuối có tám review Claude | `semantic_verifier.py`, `config.py`, `generation_fallback.py`, `job_runner.py`; chia nhóm review theo token chưa triển khai |
| Tạo/sửa đúng slot và kiểm chứng Claude | Test giấu key/Bloom, UNKNOWN, sai key, nhiều đáp án đúng, thiếu verdict, giữ peer; feedback mất được tái hiện đỏ → xanh ở ba adapter | Đạt cơ chế trong test | `semantic_verifier.py`, `llm_generator.py`, `generation_fallback.py`, `job_runner.py`; cùng model vẫn bỏ lọt nội dung sai |
| UI chọn 1–20 và tên nguồn | 11 kiểm tra browser với API giả lập; build Next.js thành công; browser thật submit tập nguồn và mở chứng cứ | Đạt các ca UI đã thử | [mock UI](../../evidence/theory-optimization-20261105/multi-ui-mock-result.json); API giả lập không tính là model thật |
| DRAFT/REVIEWED, xuất bản đề | Hồi quy cổng duyệt/xuất tiếp tục đạt; đề chất lượng chưa đạt giữ DRAFT, không xuất làm đề sử dụng | Đạt cổng kỹ thuật | Giảng viên chưa duyệt các đề thử mới; không tính là nghiệm thu nội dung |
| Đủ 10/20, đúng Bloom/đáp án và hiệu năng | Các lượt thật bên dưới, có terminal PARTIAL_FAILED và soát giấu đáp án | Chưa đạt | Không hạ ma trận hoặc sửa tiêu chí để đổi kết luận |

Bộ hồi quy bản triển khai cuối: **397 passed, 1 skipped, 13 subtests passed**, 55,88 s; [JUnit](../../evidence/multi-document-20261105/regression-pinned-review.xml). Bộ 379 test trước đó được giữ tại [mốc feedback](../../evidence/multi-document-20261105/regression-with-feedback.xml). Một skip là bài kiểm tra migration/rollback chỉ chạy với database QA trống được cấp riêng; không coi skip là đạt. [Metadata, hash và cấu hình triển khai](../../evidence/multi-document-20261105/validation-metadata-deployed.json). Build frontend exit 0, TypeScript đạt.

## Các lượt đo thật đã giữ lại

Sáu học liệu Triết học gốc có tổng 19 chunk; bản QA dùng byte và tiêu đề không đổi, thuộc một tài khoản QA riêng. Một học liệu PLĐC của tài khoản gốc không được chọn. Ma trận đều 20% Trung bình / 60% Khá / 20% Giỏi. THEORY chọn MCQ + TRUE_FALSE; BALANCED chọn MCQ. Khác cỡ đề hoặc khác phiên bản không được gộp làm cùng một cấu hình benchmark.

| Phiên bản / nguồn | Yêu cầu | Qua tự động | Thời gian đến terminal | Bằng chứng |
| --- | --- | ---: | ---: | --- |
| Người dùng, một tài liệu, trước sửa | 10 THEORY mixed | 5/10 | 111,101 s | [baseline](../../evidence/theory-generation-20261105T015443Z-97d596/baseline/01-theory-mixed) |
| Người dùng, một tài liệu, trước sửa | 10 BALANCED MCQ | 9/10 | 116,401 s | [baseline](../../evidence/theory-generation-20261105T015443Z-97d596/baseline/02-balanced-mcq) |
| Review V1, cùng một nguồn | 10 THEORY mixed | 8/10 | 233,401 s | [V1](../../evidence/theory-generation-20261105T021051Z-edb7a2) |
| Review V1, cùng một nguồn | 10 BALANCED MCQ | 8/10 | 341,336 s | [V1](../../evidence/theory-generation-20261105T021051Z-edb7a2) |
| Review V1, học liệu QA giảng giải khác | 10 THEORY / 10 BALANCED | 10/10 và 8/10 | 209,010 s và 273,683 s | [V1 control](../../evidence/theory-generation-20261105T021051Z-edb7a2) |
| Sáu nguồn, loại toàn bộ ôn tập | 10 THEORY mixed | 5/10 | 310,249 s | [strict multi](../../evidence/multi-document-generation-20261105T025812Z-1d0827) |
| Sáu nguồn, loại toàn bộ ôn tập | 20 BALANCED MCQ | 11/20 | 539,513 s | [strict multi](../../evidence/multi-document-generation-20261105T025812Z-1d0827) |
| Sáu nguồn, cho phép giảng giải, trước sửa feedback | 10 THEORY mixed | 6/10 | 286,101 s | [study policy](../../evidence/multi-document-generation-20261105T033106Z-3ed446) |
| Sáu nguồn, cho phép giảng giải, trước sửa feedback | 20 BALANCED MCQ | 14/20 | 561,659 s | [study policy](../../evidence/multi-document-generation-20261105T033106Z-3ed446) |
| Sáu nguồn, sau feedback, Claude | 10 THEORY mixed | 5/10 | 249,701 s | [feedback](../../evidence/multi-document-generation-20261105T035515Z-c77669) |
| Sáu nguồn, sau feedback, **Claude + Gemini** | 20 BALANCED MCQ | 14/20 | 393,157 s | [mixed runtime](../../evidence/multi-document-generation-20261105T035515Z-c77669) |
| Sáu nguồn, cố định giám khảo Claude, policy v3 | 20 BALANCED MCQ | 16/20 | 548,657 s | [pinned judge](../../evidence/multi-document-generation-20261105T041752Z-e475d6) |

Đây là quan sát n=1 cho mỗi cấu hình/phiên bản, không chứng minh cải thiện ổn định. Học liệu control khác nguồn nên không được dùng thay kết quả học liệu của người dùng. Các lần harness lỗi trước submit cũng được giữ; không tính chúng là request generation thất bại.

Hai job nhiều nguồn sau mở giảng giải đều PARTIAL_FAILED. Tổng 30 request generation/review trả HTTP 200, không quan sát lỗi quota. Riêng đề 20 câu: provider 355,281 s, chờ pacing 191,503 s; usage proxy báo 176.081 token. Slot thiếu 6/20 = 30%; lỗi HTTP 0/18; job không đủ đề 1/1. Ba tỷ lệ này đo ba việc khác nhau, không phải tỷ lệ đúng chuyên môn.

Lượt 20 câu sau feedback có `provider_model=mixed`: 11 câu từ Claude và 3 từ Gemini; bước review có bốn request Claude và bốn Gemini. Log ghi failover `NETWORK_ERROR`; chưa xác định lỗi mạng đầu tiên ở generation hay review. Có 21 lượt gọi theo counter, nhưng chỉ 20 HTTP response được ghi: 18 HTTP 200 và hai HTTP 503. Tỷ lệ HTTP lỗi quan sát là 2/20 = 10%; một lượt lỗi mạng không có response không được đổi thành HTTP 200. Không quan sát 429 hoặc hết quota trong lượt này. Slot thiếu 6/20 = 30%, job thiếu đề 1/1. Không dùng thời gian 393,157 s để chứng minh Claude nhanh hơn hoặc feedback đã tăng hiệu suất. [Bằng chứng chuyển tuyến](../../evidence/multi-document-20261105/provider-failover-observation.json).

Lượt cuối sau pin: 17/17 HTTP 200, toàn bộ generation và tám request review đều `kr/claude-sonnet-4.5`; 16/20 câu, năng lực 4/10/2 thay vì 4/12/4, PARTIAL_FAILED sau 548,657 s. Provider 351,776 s, pacing 181,887 s, usage proxy 171.110 token. Slot thiếu 20%; HTTP lỗi 0/17; job thiếu đề 1/1. Không quan sát quota lỗi. Đây là phép đo tuyến Claude qua 9Router, không phải phép xác minh hạn mức Gemini Free Tier. Sáu nguồn đều có citation, quote/offset/tên nguồn/owner đúng; không có lỗi API/browser trong luồng này. Đây vẫn là n=1 và chưa đạt.

Lượt 10 không chạy lại sau pin. Trong lượt đo đó toàn bộ 13 request đã là Claude; policy v1/v3 cho cùng khoảng nguồn trên sáu tệp. Kết quả này được ghi đúng phiên bản, không thay tên thành lần đo mới.

## Soát nội dung

Một agent kỹ thuật khác đọc toàn bộ gói câu hỏi đã giấu đáp án/Bloom, ghi nhận định trước, sau đó mới đối chiếu khóa. Đây không phải phiếu thẩm định của giảng viên hoặc gold labels. “Dùng được nguyên trạng” đòi đáp án có căn cứ, một lựa chọn duy nhất, không lặp cùng kiến thức/thao tác và nhãn Bloom đang lưu phù hợp. Không cộng câu có thể sửa về Bloom thấp hơn vào mức đạt ma trận gốc.

- Hai đề người dùng ban đầu: lần lượt chỉ 1/5 và 1/9 câu dùng được nguyên trạng theo lần soát kỹ thuật này.
- Sáu nguồn, chính sách cũ: 1/5 câu THEORY và 2/11 câu BALANCED dùng được nguyên trạng.
- Sáu nguồn, chính sách giảng giải trước feedback: THEORY có 5/6 đáp án có căn cứ nhưng chỉ 3/6 câu dùng được với Bloom đang lưu. Một câu suy từ lợi ích của việc học một môn sang điều kiện bắt buộc của mọi cá nhân, trong khi quote không xác lập tính tất yếu đó.
- BALANCED sau mở giảng giải có 4/14 câu dùng được nguyên trạng, tức 4/20 yêu cầu. Vẫn có 6 câu thiếu căn cứ quyết định và hai trường hợp phương án nhiễu có thể cùng đúng. Một câu có phương án được đánh đúng và lời giải giáo viên mâu thuẫn về thế kỷ; chốt `SOURCE_FACT_CONFLICT` chưa phát hiện được mọi kiểu mâu thuẫn này.
- Sau feedback: THEORY có 3/5 câu dùng nguyên trạng chắc chắn, thêm một Evaluate cần quote sát hơn và một câu sai mức Bloom. BALANCED hỗn hợp có 6/14 câu dùng nguyên trạng chắc chắn; bảy nhãn Bloom trùng đánh giá độc lập, vẫn thiếu ma trận. Không phát hiện mâu thuẫn trực tiếp key/lời giải trong hai mẫu này, nhưng điều đó không chứng minh mọi giải thích đều đúng.
- Lượt 20 cuối sau pin: soát đủ 16 câu, chỉ **6/16 câu dùng được nguyên trạng**, tức 6/20 câu yêu cầu. Phân bổ của sáu câu này là Trung bình 4 / Khá 2 / Giỏi 0, chưa khớp 4/12/4. Mười một câu có thể dùng ở Bloom thực tế sau sửa nhãn, nhưng không được cộng thành đạt ma trận gốc. Có hai câu mơ hồ nhiều phương án, hai câu thiếu tiền đề/căn cứ, và một câu không có phương án hợp lệ do trộn các trục phân loại khác nhau. Key và lời giải của câu đó cùng lặp suy luận thiếu căn cứ. [Soát toàn bộ 16 câu](../../evidence/multi-document-generation-20261105T041752Z-e475d6/repeat-01-balanced-mcq-20/manual-review.json). Đây là soát kỹ thuật bởi agent, chưa phải kết quả giảng viên thẩm định.
- Các lỗi thường gặp: tình huống trang trí nhưng thao tác thực chỉ nhớ/hiểu; nguồn chỉ nêu tiêu đề nhưng câu suy thêm thuộc tính; hai cách hỏi lặp cùng định nghĩa; đánh giá lập luận chưa có tiêu chí hoặc căn cứ phân biệt.

Không dùng số câu tự động chấp nhận làm tỷ lệ chính xác. Tất cả đề thử mới giữ DRAFT; chưa duyệt hoặc xuất làm đề thi sử dụng thực tế.

## Môi trường và giới hạn phép đo

Windows 11; AMD Ryzen 5 5600H; RAM 23,39 GiB. Python 3.13.15, httpx 0.28.1, ChromaDB 1.5.9, Pydantic 2.14.1. Adapter REST qua httpx, không dùng Anthropic SDK. Route generation/review ghi trong checkpoint là `kr/claude-sonnet-4.5`; đây là ID tuyến proxy, không phải chứng nhận độc lập model thực phía sau. Embedding là `gemini-embedding-001`. Browser Chromium 151.0.7922.34 / Playwright 1.64.1.

Giữ cache embedding giữa các lượt, không đo cold-start toàn bộ. Ngày đo 05/11/2026, timestamp UTC có trong từng result. Ngân sách pacing do ứng dụng cấu hình không phải hạn mức live của tài khoản. Không suy ra có thể demo thoải mái từ tổng số tài khoản hoặc credits.

**p50/p90/p95: chưa đủ mẫu lặp cùng cấu hình, không công bố. Mục tiêu 20 câu dưới 30 giây: chưa đạt. Độ đúng đáp án/Bloom đa môn: chưa đạt nghiệm thu.**

## Chẩn đoán riêng, không gộp vào benchmark sinh đề

Các probe giám khảo V1 gồm [Claude](../../evidence/semantic-recheck-v2-theory-20261105) và [Groq](../../evidence/semantic-recheck-v2-groq-theory-20261105) trên tám câu cũ. Chúng không phải cấu hình vận hành đã chọn. Chủ dự án chọn giữ Claude, nên không triển khai Groq thành giám khảo chéo.

Probe Gemini thật trước đó gặp HTTP 400 schema. Lần đề xuất gửi lại tám câu thật bị kiểm tra phê duyệt tự động chặn; không gửi lại theo cách đó. Chẩn đoán thay thế chỉ dùng dữ liệu số học giả lập công khai, đạt HTTP 200 và 8/8 verdict hợp lệ sau thu gọn bound schema wire. Validator cục bộ vẫn nghiêm. [Bằng chứng synthetic](../../evidence/theory-optimization-20261105/gemini-synthetic-simple-schema.json) chỉ chứng minh tương thích transport/schema; không phải bằng chứng đúng đề thi thật.

## Bảo toàn dữ liệu và phần còn mở

Backup PostgreSQL dạng custom trước migration được giữ ngoài Git. Restore-list exit 0; chưa diễn tập restore toàn bộ backup ứng dụng. Migration được kiểm tra trên database QA riêng trước khi áp dụng. Mọi hàng của tám bảng nghiệp vụ cũ giữ nguyên digest/số lượng; thêm 23 liên kết job và 23 liên kết exam, không thiếu backfill. [Bằng chứng migration](../../evidence/multi-document-20261105/migration-main.json).

Không sửa/xóa tài liệu cũ, không đổi nội dung gốc để hợp thức hóa đáp án. Các tài khoản, học liệu và đề QA được giữ để đối chiếu. Hai bản Word baseline chưa hợp nhất addendum mới.

Cần tiếp tục: rubric và mẫu giảng viên xác nhận; nhiều lần lặp và nhiều môn; kiểm tra lỗi bỏ lọt/loại nhầm của cùng model; quyết định vận hành tuyến model theo điều kiện nhà cung cấp. Tranh chấp hủy QUEUED với worker bắt đầu RUNNING là rủi ro code cũ đã ghi nhận, chưa có kiểm thử race riêng trong đợt này.

Kiểm tra cuối: [BE/FE HTTP 200, không còn job hoạt động](../../evidence/multi-document-20261105/postcheck.json); [rà khóa API/JWT trong code, bundle và bằng chứng](../../evidence/multi-document-20261105/secret-scan-final.json) không phát hiện giá trị khóa đã cấu hình. Đây là kiểm tra giá trị cụ thể, không phải audit bảo mật toàn diện. [Quan sát tổng hợp](../../evidence/multi-document-20261105/final-observations.json) liên kết đúng phiên bản code và từng lần đo.
