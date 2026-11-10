# Báo cáo đối chiếu SRS — kiến trúc — triển khai (cập nhật 10/11/2026)

## Trạng thái hiện tại — 10/11/2026

[Kế hoạch tối ưu](../../planning/GENERATION_SPEED_QUALITY_PLAN_20261109.md) đã được triển khai về mã ở P0–P3: telemetry an toàn, chọn tiền đề có điều kiện, payload/batch theo ngân sách và kiểm chứng Claude chia lô có dừng an toàn. **420 passed, 1 skipped, 13 subtests** backend. [Báo cáo đợt này](GENERATION_SPEED_QUALITY_PROGRESS_20261110.md) ghi rõ AC, giới hạn và pilot.

| Lớp trạng thái | Bằng chứng | Kết luận |
| --- | --- | --- |
| Đã chốt đặc tả | SRS và addendum nhiều học liệu vẫn là ranh giới; giữ Claude kiểm chứng theo lựa chọn của chủ dự án | Không đổi mục tiêu 20 câu p95 <30 giây, ngưỡng đáp án/Bloom hoặc phạm vi nguồn; chưa suy ra GVHD duyệt thêm thay đổi này |
| Đã code | P0–P3; P4 chạy đồng thời chưa làm | Code không tự chứng minh nhanh/đúng hơn |
| Đã test | 420 backend test đạt, 1 skip; BE/FE thật submit job 5 câu và nhận terminal | Job QA `FAILED 0/5`; nguồn/owner/cổng DRAFT đúng ở phạm vi có thể kiểm khi không có câu |
| Đã đạt benchmark/chất lượng | [Pilot 5 câu](../../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/result.json) 123,314 giây; tuyến Claude qua 9Router 5 lần HTTP 500 | **Chưa đạt/chưa thể đo chất lượng:** dừng 10/15/20; không có p95 hoặc rubric giảng viên; không tuyên bố hoàn thiện |

Smoke số học công khai tới cùng route Claude cũng HTTP 500. Cần kiểm tra 9Router/Kiro và chỉ chạy tiếp khi route hoạt động; không coi số credit là bằng chứng model đáp ứng. Không xóa tài liệu/dữ liệu cũ hoặc tự chuyển API trả phí. Các phần sau giữ nguyên làm lịch sử theo phiên bản.

## Trạng thái hiện tại — 05/11/2026

Đã thêm chọn nhiều học liệu và giữ Claude kiểm chứng. **Chưa đạt nghiệm thu sinh đề đủ số lượng/đúng Bloom hoặc benchmark.** Xem một [báo cáo tập trung](MULTI_DOCUMENT_GENERATION_REPORT_20261105.md) để đọc kết quả mới; không cần đọc mọi thư mục evidence.

| Lớp trạng thái | Bằng chứng | Kết luận |
| --- | --- | --- |
| Đã chốt đặc tả | Chủ dự án xác nhận nhiều nguồn; cho phép đoạn giảng giải trong Gợi ý nghiên cứu, vẫn loại câu hỏi/đáp án mẫu; chọn giữ Claude kiểm chứng | [Addendum 05/11](../../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md). Chưa hợp nhất Word; không tự suy ra GVHD đã duyệt lại bổ sung này |
| Đã code | API `document_ids`, hai bảng liên kết, RAG theo owner/tập nguồn, ngân sách theo tài liệu, tên nguồn tại citation, policy v3, review giấu key/Bloom, feedback đúng slot và pin Claude | Đã triển khai trên máy; generation dự phòng giữ như trước, lỗi giám khảo không tự đổi giám khảo |
| Đã test | **397 passed, 1 skipped, 13 subtests**, build FE đạt; 11 ca browser API giả lập; browser thật upload sáu nguồn → tạo job → xem đề/nguồn; migration QA và digest dữ liệu cũ giữ nguyên | [JUnit](../../evidence/multi-document-20261105/regression-pinned-review.xml), [migration](../../evidence/multi-document-20261105/migration-main.json), [raw cuối](../../evidence/multi-document-generation-20261105T041752Z-e475d6/) |
| Đã đạt benchmark/chất lượng | 10 THEORY trước pin 5/10 sau 249,701 s; 20 MCQ sau pin 16/20 sau 548,657 s, mọi đề DRAFT | **Chưa đạt**; n=1 mỗi cấu hình, thiếu câu/ma trận và vẫn cần soát nội dung. Không công bố p50/p90/p95 hoặc coi verdict model là giảng viên duyệt |

Đối chiếu AC, file và rủi ro nằm trong [báo cáo mới](MULTI_DOCUMENT_GENERATION_REPORT_20261105.md#đối-chiếu-chức-năng-với-bằng-chứng). Hồi quy gồm kiểm chứng giữ peer khi lỗi, owner/index hỏng, ngân sách thiếu, idempotency một/nhiều nguồn và clone/lịch sử. Skip migration rollback chỉ cho phép database QA được đánh dấu, không tính là đạt.

Soát kỹ thuật lượt 20 cuối: **6/16 câu dùng nguyên trạng**; hai câu mơ hồ, một câu không có đáp án hợp lệ và còn nhãn Bloom sai. Phân bổ dùng được là 4/2/0; các đề tiếp tục DRAFT.

Còn mở: đúng đáp án/Bloom đa môn và rubric giảng viên; số câu còn thiếu; thời gian; không có benchmark lặp đủ mẫu; heuristic nguồn chưa chứng minh phân biệt mọi bank không nhãn. Race hủy QUEUED với worker bắt đầu RUNNING chưa có regression đồng thời riêng. Các số đo phía dưới là mốc lịch sử, giữ nguyên để đối chiếu.


## Tối ưu và đo lại 5 → 10 → 15 → 20 câu — kết quả mới nhất 04/11/2026

[Báo cáo đầy đủ](GENERATION_LADDER_OPTIMIZATION_20261104.md), [bằng chứng vòng cuối](../../evidence/generation-ladder-20261104T091734Z-4fe06f/result.json).

| Lớp trạng thái | Bằng chứng mới nhất | Kết luận |
| --- | --- | --- |
| Đặc tả | Giữ request MCQ 40/40/20, câu mới từ học liệu, teacher duyệt trước xuất | Không đổi số lượng hoặc ma trận để làm phép đo đạt |
| Đã code | Sửa xung đột unique khi đánh lại số câu; guard worker; batch 5; JSON MCQ gọn; căn cứ theo Bloom; ứng viên repair có giới hạn | Lỗi chốt job đã có regression tái hiện đỏ → xanh, không chỉ sửa prompt |
| Đã test | **143 passed, 1 skipped, 13 subtests**; browser thật đủ **5/5 — 34,624 s; 10/10 — 135,773 s; 15/15 — 209,882 s; 20/20 — 322,981 s** | 4/4 job cuối SUCCEEDED, 50 câu/68 quote đúng document và offset; mọi đề DRAFT |
| Benchmark/chất lượng | n=1 mỗi cỡ; không tính p50/p90/p95; nội dung còn lỗi logic đáp án và Bloom | **Chưa đạt nghiệm thu**; đủ số câu tự động chưa chứng minh nội dung dùng được để thi |

Các vòng thiếu câu và vòng 20 timeout trước sửa được giữ đầy đủ; job QA bị kẹt đã phục hồi CANCELLED, giữ 17 câu. Báo cáo bên dưới là lịch sử theo phiên bản, không thay cho kết quả mới nhất này.

## Kiểm thử UI thật với yêu cầu 20 MCQ — 04/11/2026

[Báo cáo đầy đủ](UI_20_QUESTIONS_REPORT_20261104.md), [bằng chứng browser/checkpoint](../../evidence/ui20-20261104T074824Z/result.json).

| Mức trạng thái | Kết quả hiện tại | Giới hạn |
| --- | --- | --- |
| Đã chốt đặc tả | Giữ baseline và các bổ sung hiện có | Lượt QA không thay mục tiêu số lượng, thời gian hoặc chất lượng |
| Đã code | Luồng tài khoản, upload/index, RAG generation, soát nguồn, duyệt và tải PDF/DOCX đã có | Không sửa mã ứng dụng trong lượt này; thêm script kiểm thử browser |
| Đã test | Admin cấp teacher → bắt đổi mật khẩu → upload TXT READY 6 chunk → yêu cầu 20 MCQ 40/40/20 → theo dõi/refresh → xem nguồn → duyệt QA/tải hai tệp → chỉnh stem và về DRAFT | Một job thật trên học liệu QA kỹ thuật phần mềm; không phải mọi ca PHASE 7 |
| Đủ 20 câu | **Chưa đạt:** `PARTIAL_FAILED` 13/20, thiếu 7, sau 486,32 s | Trung bình 8/8, khá 5/8, giỏi 0/4; UI giữ 95% 172,33 s trong lượt bù |
| Chất lượng / benchmark | **Chưa đạt** | 13 generation HTTP 200, 0 lỗi quota quan sát; nội dung vẫn có nhiễu/Bloom/tình huống cần sửa. n=1 không tính p50/p90/p95 |

Hai tệp QA tải qua UI chứa đúng 13 câu đã lưu, không có lời giải/nguồn. REVIEWED chỉ tạm dùng để kiểm tra cơ chế xuất; đề cuối cùng đã về **DRAFT**. Bản 13 câu xuất được không chứng minh đạt yêu cầu đề 20 câu. Các mốc kiểm thử cũ bên dưới được giữ theo phiên bản, không đại diện cho code hoặc chất lượng hiện tại.

## Bổ sung cách ra đề theo môn — 26/10/2026

Theo [addendum](../../specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md), job mới không nhận `FILL_BLANK`, có `exam_profile=BALANCED|THEORY` và giữ tỷ lệ Bloom giảng viên chọn. API, job runner, prompt Gemini/Groq, UI và tài liệu tham chiếu đã cập nhật. Câu FILL_BLANK lịch sử và constraint DB vẫn được giữ. Bản Word SRS/kiến trúc baseline chưa hợp nhất addendum.

| Mức trạng thái | Bằng chứng | Đánh giá |
| --- | --- | --- |
| Đã chốt đặc tả bổ sung | [Điều chỉnh nghiệp vụ và AC](../../specifications/changes/EXAM_PROFILES_AND_FILL_RETIREMENT_20261026.md) | Phản ánh yêu cầu mới của chủ dự án; chưa suy ra GVHD đã phê duyệt bản Word mới |
| Đã code | Validator API, UI chọn profile và bỏ điền khuyết, prompt Gemini/Groq, thứ tự câu khi sinh bù | Đã triển khai; dữ liệu cũ giữ nguyên |
| Đã test | Frontend `npm run build` đạt; [pytest cuối](../../evidence/exam-profile-pytest-20261026.xml) 96/96 và 13 subtests trên DB QA mới; probe Gemini hai profile, mỗi profile 3/3 câu schema hợp lệ | Xem [báo cáo kiểm thử](EXAM_PROFILE_QUALITY_REPORT_20261026.md) |
| Đã đạt chất lượng/benchmark | **Chưa** | Probe còn 4/6 câu bậc cao có nhãn Bloom đáng nghi và 1 lỗi chính tả; chưa có bộ mẫu/rubric đa môn đủ lớn |


## Bổ sung đề thi không sử dụng tài liệu — 26/10/2026

Theo yêu cầu mới của chủ dự án, đề thi phải làm được khi thí sinh không có học liệu. [Change request](../../specifications/changes/CLOSED_BOOK_EXAM_20261026.md) ghi các AC REQ-CB-01..06; hai bản Word baseline chưa gộp thay đổi này.

| Trạng thái | Bằng chứng hiện có | Giới hạn |
| --- | --- | --- |
| Đã code | Prompt Gemini/Groq yêu cầu câu độc lập; Pydantic chặn tham chiếu nguồn ngoài đề; API duyệt/xuất kiểm lại câu đã lưu | Bộ lọc từ khóa không chứng minh câu đủ dữ kiện hay đáp án đúng về chuyên môn |
| Đã test | [Hồi quy cuối](../../evidence/closed-book-20261026/do_an_tn_cb_20261026_2754bdec/pytest.xml): 92/92 tests, 13 subtests; sáu lượt Gemini thật trên OS.pdf; một probe Groq phản biện 7 câu và một lượt Groq generation 4 câu | Chưa lặp E2E BE-FE sau thay đổi; sáu lượt Gemini là các phiên bản khác nhau, không gộp để tính benchmark |
| Đã đạt chất lượng/benchmark | Chưa | Gemini bản cuối 6/8 câu kỹ thuật đạt, Groq mẫu riêng 2/4; hai câu Gemini cần giảng viên xác nhận Bloom. Chưa có rubric GVHD/30 job đa môn |

[Báo cáo chất lượng đề không tài liệu](CLOSED_BOOK_QUALITY_REPORT_20261026.md) ghi lỗi từng lượt, số token, đề thử và rủi ro còn mở. Database cũ được giữ nguyên; kiểm thử migration chỉ chạy trên database QA mới được đánh dấu và kiểm tra trống.


## Bổ sung generation fallback Groq — trạng thái mới nhất

| Lớp/yêu cầu | Bằng chứng | Trạng thái và rủi ro |
| --- | --- | --- |
| Đặc tả baseline đã chốt | SRS v1.4/kiến trúc v1.3 giữ nguyên; [addendum Groq](../../specifications/changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md) do chủ dự án yêu cầu mới ngày 23/10 | Không suy ra GVHD đã duyệt lại. Word baseline chưa gộp addendum |
| Đã code | Router Gemini → Groq, prompt gọn, tokenizer/pacing, giữ slot tốt, model provenance, script preflight | Có mã và test; không thay embedding, không dùng trả phí hoặc xoay key |
| Đã regression | 77/77 mặc định; 14 ca mới và 63 ca cũ | [JUnit](../../evidence/groq-fallback-20261023/pytest-77.xml); không coi là đã phủ mọi nhánh UI |
| Đã test thật | Groq 20/20 trong 247,91 s; Gemini primary 20/20 trong 27,57 s; baseline Groq hủy giữ 10 câu | Các job/probe/ảnh quota được giữ tại [evidence](../../evidence/groq-fallback-20261023/); lỗi primary trong test Groq là giả lập có kiểm soát |
| Chất lượng/NFR | Đã đọc toàn bộ đề Groq: còn câu lạc môn, thiếu căn cứ, sai Bloom, evidence ID trong stem | Chưa đạt; n=1 mỗi cấu hình không đủ benchmark p95. Không duyệt hoặc xuất bản đề Groq thử |
| Kế hoạch demo | Gemini 15 RPM/250K input TPM/500 RPD; embedding 100/30K/1K; Groq 30/8K/1K/200K TPD | Ảnh ngày 23/10; script chỉ biết snapshot, không phải số dư live. Groq không cứu quota Gemini embedding |

[Báo cáo fallback](GROQ_FALLBACK_REPORT_20261023.md) và [hướng dẫn demo](../../how-to/prepare-ai-demo.md) là nguồn cho thay đổi mới. Các bảng bên dưới ghi lại mốc kiểm tra trước bổ sung này.

## Trạng thái theo bằng chứng

| Lớp | Trạng thái | Bằng chứng |
| --- | --- | --- |
| Đã chốt đặc tả | Có | SRS v1.4, kiến trúc v1.3 và kế hoạch đã được giảng viên hướng dẫn chốt |
| Đã code | Backend/Frontend, sửa ổn định sinh đề và hỗ trợ học liệu dài | Batch embedding/cache/checkpoint, nguồn lý thuyết theo chương, PDF nhúng font Unicode; không đổi yêu cầu đã chốt |
| Đã test | 63/63 backend; OS.pdf 185 trang READY; ba đề thật đều đủ 20 câu; Edge mở đúng đề/chứng cứ; build đạt | [Báo cáo OS.pdf](OS_PDF_TEST_REPORT_20261023.md), [JUnit mới](../../evidence/os-pdf-20261023/pytest-63.xml); kết quả cũ được giữ nguyên |
| Đã đạt benchmark | Chưa | OS.pdf generation p95 quan sát 42,82 s > 30 s; n=3 chưa đủ 30 job; 185 trang không thay bài đo 50 trang |
| Đã đạt chất lượng nội dung/Bloom | Chưa | Soát xét mẫu còn nguồn không hỗ trợ đáp án và nhãn Bloom chưa phù hợp; chưa có rubric giảng viên |

Không tuyên bố đồ án hoàn thiện hoặc toàn bộ PHASE 7 đã đạt. Bản báo cáo trước cập nhật được giữ tại [evidence](../../evidence/generation-reliability-20261023/sync-report-before-20261023.md).

## Bổ sung thử nghiệm OS.pdf 185 trang

| Yêu cầu/ticket | Bằng chứng test | Đạt/chưa đạt | File liên quan và rủi ro còn mở |
| --- | --- | --- | --- |
| P2-T1/T2/T3 — học liệu dài, index/resume | Baseline lỗi 429; sau sửa 180/180 chunk/vectors, READY 442,51 s; test giữ UUID khi retry | Đạt mẫu thật; chưa đạt benchmark chung | `ingestion.py`, `ai_client.py`; token chưa xác minh bằng tokenizer/model cho mọi input |
| P3-T1/T2 — truy xuất rộng và budget | 7 query chương + tiêu đề; mask mục lục/ôn tập; mỗi đề có nguồn cả 7 chương | Đạt các ca đã thử | `rag/source_policy.py`, `planner.py`, `retriever.py`, `budget.py`; nhận diện heading còn heuristic |
| P4-T1/T2/T3 — 20 câu và căn cứ | 3 SUCCEEDED, 60 câu, 105 nguồn khớp; có 429 generation chờ 15 s rồi thành công | Đạt kỹ thuật; chưa đạt nguồn/Bloom thực tế | [Quan sát](../../evidence/os-pdf-20261023/manual-observations.json): câu 11/15/17 nguồn chưa hỗ trợ, 10/11/19 Bloom chưa phù hợp |
| P5-T2 — xuất bản đề | 409 khi DRAFT, 200 PDF/DOCX sau duyệt QA; phát hiện rồi sửa mất dấu PDF; 3 PDF giữ đủ 20 stem | Đạt các ca đã thử | `exporter.py`, `app/assets/fonts/`, [export QA](../../evidence/os-pdf-20261023/unicode-export-results.json); chưa render Word riêng |
| P6-T3 — xem/chứng cứ/xuất | Edge mở đúng đề OS.pdf, 20 thẻ/20 panel nguồn, nút tải bật, không menu admin; build exit 0 | Đạt ca này | [UI](../../evidence/os-pdf-20261023/browser.json); không lặp toàn bộ E2E tài khoản/upload bằng UI |
| P7-T1 — regression | 63/63 mặc định và 63/63 đảo thứ tự module; 12 ca mới về học liệu dài/font | Đạt bộ ca hiện có | [JUnit](../../evidence/os-pdf-20261023/pytest-63.xml), [đảo module](../../evidence/os-pdf-20261023/pytest-63-reverse-modules.xml); không khẳng định mọi hoán vị/nhánh đã phủ |
| P7-T2 — NFR và chất lượng | Index n=1; generation n=3 p95 42,82 s; báo cả 429, không bỏ mẫu chậm | Chưa đạt nghiệm thu | [Benchmark](../BENCHMARK_REPORT.md); thiếu 50 trang chuẩn, 30 job đa môn, rubric/gold labels |

Bằng chứng lịch sử bên dưới mô tả bài thử trước OS.pdf, không phải kết quả của bản mới. Không sửa mục tiêu NFR để biến số đo thành đạt.

## Thay đổi sau lỗi sinh 20 câu

Baseline ngày 23/10 tái hiện chỉ 2/20 câu: một câu điền khuyết sai làm mất cả batch; các batch khác có thể chỉ trả một câu. Bản sửa giữ các câu hợp lệ, kiểm tra tương quan slot và sinh bổ sung đúng phần còn thiếu. Model chọn mã đoạn trích; backend lấy quote/offset nguyên văn rồi kiểm tra nghiêm ngặt. API chi tiết đề vẫn giữ cấu trúc nguồn đã chốt.

Tài liệu cũ một chunk tăng lên 15/20 sau sửa bước đầu; không ép đủ câu bằng cách bỏ kiểm tra trùng. Học liệu QA mới 6 chunk có ba lượt v1 18/18/19 câu, ba lượt v2 20/20/20 và ba lượt bản cuối v3 20/20/20. Tất cả lượt thử được giữ riêng theo phiên bản. Xem [số đo và giới hạn](../BENCHMARK_REPORT.md).

## Đối chiếu AC và bằng chứng

| Yêu cầu/ticket | Bằng chứng test | Đạt/chưa đạt | File liên quan, rủi ro còn mở |
| --- | --- | --- | --- |
| P7-T1 AC1 — suite tự động, báo nhánh chưa phủ | 51/51 mặc định ngày 23/10; 40/40 đảo module ở bản trước ngày 22/10 | Một phần | [tests](../../../backend/tests/); chưa kiểm tra toàn bộ 51 test theo mọi thứ tự hoặc mọi nhánh UI |
| P7-T1 AC2 — rubric giảng viên cho đáp án/Bloom | Agent đọc đề QA và ghi các lỗi nguồn/Bloom; chưa có phiếu giảng viên | Chưa đạt | [Quan sát](../../evidence/generation-reliability-20261023/manual-observations.json); đúng chuỗi nguồn không chứng minh đúng ngữ nghĩa |
| P7-T2 AC1/AC2 — phân vị, mẫu số, lỗi, không chọn lọc | Báo đủ 11 lượt thật đợt sửa, gồm các lượt partial; ba mẫu bản cuối p95 33,83 s | Một phần | [BENCHMARK_REPORT](../BENCHMARK_REPORT.md); chưa đủ 30 job, 50 trang, nhiều môn |
| Sinh đề theo slot và nguồn RAG | Ba job bản cuối: 20/20 câu, 5 mỗi loại, năng lực 8/8/4; 73 nguồn khớp chuỗi | Đạt kỹ thuật trên QA | [raw v3](../../evidence/generation-reliability-20261023/rich-v3-3.json); nguồn hỗ trợ đáp án/Bloom thực tế chưa đạt |
| Bảo toàn batch, slot thiếu, quota, kiểm trùng | 11 test mới: một câu sai không mất câu tốt; sửa slot thiếu; không nhận sai dạng; quota lúc repair vẫn giữ câu; cache; lỗi kiểm trùng không bị bỏ qua | Đạt trong regression | [test_generation_reliability](../../../backend/tests/test_generation_reliability.py); quota 429 vẫn là mô phỏng, chưa thử chạm quota ngày thật |
| Admin cấp tài khoản, đổi mật khẩu, owner, idempotency | Test cũ tiếp tục đạt trong bộ 51; E2E ngày 22/10 đã chạy luồng cấp tài khoản | Đạt trong các ca đã thử | [auth](../../../backend/tests/test_auth_and_rbac.py), [owner](../../../backend/tests/test_owner_isolation.py); chưa triển khai mạng/HTTPS |
| Một chunk, scan, index lỗi, không context, restart/hủy, nguồn xóa mềm | Các test tương ứng tiếp tục đạt trong bộ 51 | Đạt trong test | Hủy ngay khi provider đang chờ và UI soft-delete chưa có E2E riêng |
| DRAFT/REVIEWED và PDF/DOCX bản đề | Mỗi job bản cuối: DRAFT export 409; thao tác REVIEWED bằng tài khoản QA; tải hai định dạng 200 | Đạt luồng kỹ thuật | [đề mẫu QA](../../evidence/generation-reliability-20261023/sample-20-questions.pdf); REVIEWED trong bài test không phải giảng viên thẩm định nội dung |
| Frontend hiển thị đề nhiều câu | Edge: 20 thẻ câu, 20 mục nguồn; mở nguồn; có nút PDF/DOCX | Đạt ca xem đề | [UI evidence](../../evidence/generation-reliability-20261023/browser-v3.json); chưa tự động click hết các module |

## Việc còn mở trước nghiệm thu

1. Câu 16/20 của đề mẫu cuối có quote tồn tại nhưng không hỗ trợ nội dung được hỏi. Câu 10/19 có nhãn Bloom chưa phù hợp. Cần đánh giá và sửa nội dung theo rubric giảng viên; không dùng số câu kỹ thuật đạt để tính tỷ lệ đúng nội dung.
2. Mục tiêu sinh 20 câu dưới 30 giây chưa đạt: ba job bản cuối khoảng 33,75–33,84 giây, tính cả polling và retry. Chưa đủ 30 job để nghiệm thu p95.
3. Đã thử PDF 185 trang nhưng chưa đo bài 50 trang chuẩn, chưa có nhiều học liệu/môn học và gold labels cho context precision/recall. Các số đo CRUD/retrieval cũ chỉ áp dụng cấu hình đã công bố.
4. Đã quan sát 429 thật khi index và generation OS.pdf; retry generation thành công. Chưa xác minh toàn bộ ngưỡng quota hoặc thử cạn quota ngày. Không tự chuyển sang API trả phí.

SRS/kiến trúc và hai bản Word nguồn không bị đổi trong đợt sửa này. Trang [hợp đồng câu hỏi](../../reference/question-contract.md) giải thích adapter mã chứng cứ và dữ liệu chuẩn hóa; không thay hợp đồng API trả cho frontend. Không dùng Git, không xóa dữ liệu/tài liệu cũ. Test sử dụng các database QA riêng.

## Cập nhật tối ưu Kiro ngày 28/10/2026

Job thử 20 MCQ trên học liệu 230 chunk được hủy sau khi đã lưu 16/20 câu; checkpoint trước khi dừng ghi 22 lượt 9Router/Kiro HTTP 200 và 181.142 token. Đây là ca **chưa đạt** cả số lượng lẫn thời gian; không suy ra quota Kiro đã cạn từ các mã HTTP 200. Backend cũ đã dừng, bước khôi phục đặt trạng thái `CANCELLED` và giữ các câu đã lưu.

Đã code nhóm tối đa 4 slot mỗi lượt Kiro, output budget 4.096 token, chuyển provider ngay khi 9Router trả 429, giới hạn toàn bộ một request ở 90 giây và ghi thời gian request/chờ pacing vào checkpoint. Bài giả lập 20 slot hợp lệ dùng 5 request thay vì 10. Sau khi 9Router mở lại, ba lượt thử thật 4 MCQ trên cùng bốn chunk lần lượt đạt 3/4 trong 53,18 giây, 3/4 trong 51,62 giây và 4/4 trong 34,96 giây. Lượt cuối không cần sửa nên chưa chứng minh hiệu quả feedback mới. Đã thêm kiểm tra loại câu mức cao lặp đáp án trong stem và hướng dẫn sửa theo lỗi từng slot; 11 kiểm thử provider và 16 kiểm thử closed-book đạt. Các câu qua validator vẫn phải được giảng viên thẩm định ý nghĩa và Bloom. NFR1.2 và đánh giá nguồn/Bloom vẫn mở; xem [benchmark](../BENCHMARK_REPORT.md).

## Kiểm tra mốc 95% ngày 01/11/2026

Database cấu hình tại máy thử chỉ có ba job gần nhất: job 20 câu ngày 28/10 đã `CANCELLED` với 16/20 câu, job 10 câu `SUCCEEDED`, và job 20 câu trước đó `PARTIAL_FAILED`. Không có job mới đang `RUNNING`. Lúc kiểm tra, 9Router nhận kết nối còn backend cổng 8000 không chạy. Vì vậy màn hình cũ hiển thị 95% không chứng minh bản tối ưu mới lại bị kẹt. Frontend đã bổ sung cảnh báo khi polling không kết nối backend và ghi rõ “Tiến độ lúc hủy” cho job `CANCELLED`; `npm run build` đạt. Chưa có job 20 câu end-to-end mới để đo bản tối ưu.
