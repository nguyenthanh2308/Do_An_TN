# Kế hoạch tối ưu thời gian và chất lượng sinh đề — 09/11/2026

## 1. Mục tiêu và mốc hiện tại

Mục tiêu là sinh đủ số câu theo đúng dạng, ma trận Bloom và tập học liệu đã chọn, đồng thời giảm thời gian từ lúc POST job được chấp nhận đến trạng thái terminal. Không dùng ngân hàng câu hỏi có sẵn, không hạ ma trận để tăng tỷ lệ hoàn thành, không bỏ kiểm chứng Claude và không tự bật API trả phí. Đề vẫn là DRAFT cho đến khi giảng viên duyệt.

Mốc 20 câu BALANCED MCQ, sáu học liệu, Claude qua 9Router vừa sinh vừa kiểm chứng (05/11/2026): 16/20 câu tự động chấp nhận, 548,657 giây; 17 request HTTP 200; 351,776 giây ở provider và 181,887 giây chờ pacing. Soát kỹ thuật chỉ có 6/16 câu dùng được nguyên trạng theo đáp án, căn cứ, tính duy nhất và Bloom; chưa phải nhãn chuẩn của giảng viên. Đây là một lần đo, chưa có p95. Bằng chứng: [báo cáo](../reports/history/MULTI_DOCUMENT_GENERATION_REPORT_20261105.md), [quan sát](../evidence/multi-document-20261105/final-observations.json).

Đặc tả hiện đặt mục tiêu 20 câu p95 < 30 giây, đáp án đúng theo học liệu >= 95%, Bloom phù hợp >= 85%. Đây là mục tiêu phải báo đạt/chưa đạt theo phép đo; 30 giây hiện chưa khả thi với quan sát trên. Không sửa mục tiêu để hợp thức hóa kết quả. Tham chiếu [SRS mục 6 và 9](../specifications/SRS.md), [bổ sung nhiều học liệu](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md).

## 2. P0 — Đóng băng đầu vào và tìm đúng điểm nghẽn

**Thực hiện.** Chốt bộ học liệu, phiên bản chính sách nguồn, cấu hình 5/10/15/20 câu, profile THEORY/BALANCED, ma trận 20/60/20, provider/model và rubric. Dùng lại kết quả 05/11 làm mốc lịch sử, không coi các lần khác cấu hình là cặp A/B. Ghi riêng thời gian queue, retrieval, chuẩn bị prompt, pacing, generation, review, kiểm evidence/trùng lặp, checkpoint; số request/token/câu ứng viên/câu bị loại theo lý do và theo slot. Chỉ ghi metadata an toàn, không log khóa, prompt hay học liệu nguyên văn. Công bố rõ thời gian từ POST đến terminal và tỉ lệ PARTIAL_FAILED.

**Mẫu sẵn có.** `backend/app/services/job_runner.py` (`_save_checkpoint`, vòng batch, `stage_timings_ms`); `generation_fallback.py` (`record_response`, `GenerationBudget.reserve`); `semantic_verifier.py` (`verify_candidates`). [Hướng dẫn đo SRS](../specifications/SRS.md).

**Kiểm chứng / cổng.** Đối chiếu tổng thời gian thành phần với wall time, chấp nhận phần sai khác được ghi rõ; test metadata không chứa secret và vẫn phân biệt generation/review. Có bộ câu giảng viên gán nhãn, hoặc đánh dấu kết quả kỹ thuật là tạm thời. Không chạy benchmark mới trước khi cố định cấu hình.

## 3. P1 — Tăng tỷ lệ câu đúng ngay từ lượt sinh đầu

**Thực hiện.** Cải thiện `plan_source_focus` hiện có, không thêm lượt gọi LLM để lập kế hoạch. Với mỗi slot, chọn một gói chứng cứ từ đúng các học liệu đã chọn: câu/đoạn chính, tiền đề liên quan, khái niệm cần hỏi, thao tác Bloom cụ thể và quy tắc phân biệt đáp án đúng với phương án nhiễu. Dùng `preferred_evidence_ids`, `supporting_evidence_ids`, `learning_task` hiện có. Slot Apply/Analyze cần dữ kiện để áp dụng/so sánh; Evaluate cần tiêu chí và các lập luận/phương án để đánh giá; Create cần nhiệm vụ thiết kế và ràng buộc. Khi không tìm thấy căn cứ phù hợp, ghi thiếu căn cứ cho slot và thử gói nguồn khác; không suy diễn từ số chunk rằng tài liệu không đủ kiến thức.

**Mẫu sẵn có.** `llm_generator.py::plan_source_focus`, `_build_evidence_catalog`, prompt trong `generate_questions`; `rag/retriever.py::retrieve_broad_context_many`; [giải thích RAG và Bloom](../explanation/rag-bloom-and-review.md).

**Kiểm chứng / cổng.** Unit tests cho tài liệu một chunk, nhiều chương, nhiều tài liệu, nguồn sai owner, heading/đáp án mẫu bị loại, khoảng ký tự quote nguyên vẹn. Trên mẫu giảng viên gán nhãn, đo riêng tỷ lệ ứng viên vượt qua kiểm chứng ở lượt đầu và tỷ lệ Bloom đúng; giữ thay đổi chỉ khi không tăng câu sai nguồn/đáp án. Không đưa câu hỏi có sẵn vào prompt.

## 4. P2 — Giảm token mà vẫn giữ đủ căn cứ

**Thực hiện.** Đo token của prompt generation/review theo batch. Chỉ gửi các đoạn được planner chọn cho các slot của batch, kèm ID nguồn và quote nguyên văn; bỏ đoạn lặp, lịch sử không liên quan và trường JSON dư. Giữ catalog/offset trên server để hậu kiểm. Chọn kích thước batch theo token đầu vào cộng output dự trữ; nếu quá ngân sách thì chia batch trước khi gọi provider. Không cắt lặng lẽ quote, tiền đề, hoặc bỏ một tài liệu khỏi tập được chọn. Giữ toàn bộ câu đã qua kiểm chứng khi chia nhóm/sinh bù.

**Mẫu sẵn có.** `generation_fallback.py::compact_payload`, `GenerationBudget.reserve`; `semantic_verifier.py::build_review_payload`; `rag/budget.py`; [hợp đồng câu hỏi](../reference/question-contract.md).

**Kiểm chứng / cổng.** So sánh token/request, số request/job và thời gian provider+pacing trên cùng cấu hình; test prompt vẫn chứa đúng evidence IDs, không vượt context, trả lỗi rõ nếu không giữ được căn cứ. Không tự tăng RPM/TPM dựa vào credits hay số tài khoản; provider là thẩm quyền quota.

## 5. P3 — Kiểm tra rẻ trước, Claude kiểm chứng phần ngữ nghĩa

**Thực hiện.** Đặt các quy tắc tất định trước lần gọi Claude: cấu trúc MCQ/TRUE_FALSE/ESSAY, đúng một khóa MCQ, lời giải không mâu thuẫn trực tiếp với khóa, quote/chunk/offset nằm trong context và tập nguồn, trùng lặp bề mặt, loại câu/slot/Bloom được phép. Chỉ dùng quy tắc có thể chứng minh bằng code; vấn đề nhiều đáp án hợp lý, thiếu tiền đề, tính đúng kiến thức và Bloom thực tế vẫn để Claude kiểm chứng rồi giảng viên duyệt. Giữ lượt Claude trong hội thoại mới, giấu khóa/lời giải/Bloom MCQ/TRUE_FALSE. Gom ứng viên trong giới hạn token đầu ra; nếu review quá lớn, chia nhóm và giữ verdict hợp lệ đã có. Lỗi judge phải dừng an toàn, không nhận câu chưa kiểm chứng hay đổi sang Groq làm judge.

**Mẫu sẵn có.** `llm_generator.py::_validate_partial_output`; `verifier.py::verify_evidence_quote`, `check_duplicate_questions`; `semantic_verifier.py::build_review_payload`, `verify_candidates`, `review_verdicts`; [quy tắc kiểm chứng](../explanation/rag-bloom-and-review.md).

**Kiểm chứng / cổng.** Test sai key, hai đáp án đúng, không có đáp án, quote đúng chữ nhưng suy luận sai, nhãn Bloom sai, JSON thiếu verdict, review timeout/429. Đo số request Claude tiết kiệm được và tỷ lệ lỗi bỏ lọt/loại nhầm theo rubric. Cùng Claude sinh và chấm có thể lặp lỗi; không gọi verdict là xác nhận của giảng viên.

## 6. P4 — Điều phối request sau khi P1–P3 chứng minh hiệu quả

**Thực hiện.** Nếu số liệu còn cho thấy chờ có thể giảm, thử tối đa hai batch độc lập đồng thời với slot/context riêng; checkpoint phải hợp nhất theo slot trong transaction, hủy job phải chặn commit muộn. Quản lý quota bằng một bộ điều phối dùng chung cho generation và review. Cơ chế hiện là rolling-minute trong một process và `provider_semaphore`; trước khi tăng concurrency hoặc chạy nhiều worker cần cơ chế giới hạn chia sẻ, tránh vượt quota. Không tăng batch cố định từ 5 lên 20 hay bỏ pacing. Dùng feature flag để quay lại vòng batch tuần tự ngay khi xuất hiện lỗi dữ liệu, quota hoặc chất lượng.

**Mẫu sẵn có.** `job_runner.py` vòng batch/checkpoint; `generation_fallback.py::GenerationBudget.reserve`; `semantic_verifier.py::verify_candidates`; `config.py` các ngân sách provider.

**Kiểm chứng / cổng.** Test race hủy/timeout/restart, idempotency, trùng slot, thứ tự đề, quota 429 và partial preservation. Đo tổng thời gian và lỗi của một job lẫn hai job đồng thời. Chỉ bật nếu không giảm tỷ lệ câu dùng được, không tăng lỗi quota và không làm sai checkpoint.

## 7. P5 — Thử nghiệm có đối chứng và quyết định nghiệm thu

Chạy từng mức 5 → 10 → 15 → 20 trên cùng bộ nguồn và cấu hình, sau mỗi phase chỉ thay một nhóm biến. Pilot tối thiểu ba lượt cho mỗi cấu hình để phát hiện hồi quy; không công bố p95 từ pilot. Khi ổn định, theo SRS chạy tối thiểu 30 job có đầy đủ log, không loại job chậm/lỗi. Muốn kết luận p95 riêng cho cấu hình 20 câu thì cần mẫu lặp đủ lớn của chính cấu hình đó, không gộp 5/10/15 vào phân vị 20 câu. Công bố p50/p90/p95, số câu đạt/được yêu cầu, tỷ lệ đủ đề và PARTIAL_FAILED, token, request, pacing, lỗi 429/quota, phân bổ Bloom thực tế, đánh giá thủ công của giảng viên và bất đồng nhãn. Ghi rõ model route qua proxy, không suy ra model phía sau đã được xác minh độc lập.

**Cổng hoàn thành.** Không coi 20/20 tự động là đạt nếu câu sai chuyên môn hoặc Bloom. Đạt chức năng khi đúng số câu, dạng, ma trận, nguồn và cổng DRAFT/REVIEWED; đạt chất lượng khi rubric giảng viên xác nhận các ngưỡng SRS (đáp án >=95%, Bloom >=85%); đạt hiệu năng chỉ khi p95 20 câu <30 giây theo đúng định nghĩa SRS. Nếu không đạt, ghi số thật và đề xuất GVHD xem lại mục tiêu, không tự sửa chuẩn. Toàn bộ test backend, build frontend, luồng BE+FE, benchmark và báo cáo đồng bộ phải chạy lại sau bản code cuối.

## 8. Thứ tự ưu tiên và điểm dừng

Ưu tiên P0 → P1 → P2 → P3; P4 chỉ là thí nghiệm có điều kiện vì quota và checkpoint. Sau mỗi phase, nếu tỷ lệ câu dùng được giảm hoặc lỗi nguồn tăng, quay lại cấu hình trước và giữ bằng chứng. Nếu P1–P3 vẫn không nâng chất lượng trên học liệu thật, dừng tối ưu tốc độ và rà rubric/độ đủ căn cứ với giảng viên trước khi tiếp tục. Chưa tuyên bố bất kỳ mục tiêu tốc độ hay chất lượng nào đã đạt chỉ từ kế hoạch này.
