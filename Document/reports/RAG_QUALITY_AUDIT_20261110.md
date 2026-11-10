# Audit chất lượng sinh đề RAG

## A. Kiến trúc hiện tại

Upload → `ingestion.run_ingestion_pipeline` → tách chữ PDF/DOCX/TXT → chia theo đoạn và câu với offset → Gemini embedding theo lô → Chroma cosine và dữ liệu chunk trong PostgreSQL. Cấu hình mặc định là 800 token ước lượng, overlap 150, candidate K=20. PDF có khoảng trang, DOCX không có trang vật lý. Checksum tệp, ID tài liệu, ID chunk và phiên bản chỉ mục phục vụ đối chiếu, chưa có mô hình phiên bản giáo trình dùng chung giữa các lần upload.

`endpoints/jobs.create_generation_job` → job nền → `retrieve_broad_context_many` lọc tài liệu/owner, hợp nhất kết quả cosine theo truy vấn → chọn theo ngân sách → lập slot Bloom và gói nguồn → sinh JSON → kiểm kiểu dữ liệu và nguồn → kiểm chứng đáp án mù → đối chiếu quote/offset và chống trùng → checkpoint PostgreSQL và đề DRAFT. Giảng viên duyệt trước khi xuất đề. Hệ thống giữ câu đạt, sinh bù có giới hạn và xác thực lại đầu ra. Provider kiểm chứng cấu hình hiện tại là Gemini cùng tuyến sinh.

## B. Phát hiện và nguyên nhân

| Mức | Thành phần | Vấn đề | Bằng chứng | Nguyên nhân | Cách xử lý |
| --- | --- | --- | --- | --- | --- |
| High | P0 · Nguồn sinh | Trích dẫn tự khai có thể được gửi sang reviewer dù đoạn đó không xuất hiện trong request sinh | `llm_generator._validate_partial_output` từng đưa thẳng raw source vào danh sách. Regression dùng cùng chunk với quote ngoài catalog. Hậu kiểm của worker đã kiểm quote/offset và chính sách nguồn, nhưng diễn ra sau reviewer | Adapter chấp nhận hai dạng nguồn nhưng chỉ xác thực dạng ID với catalog | Đối chiếu cả dạng raw với catalog của request. Chi phí thấp, có thể loại đầu ra legacy dùng quote tự cắt |
| High | P0 · Kiểm định claim | Lời giải MCQ/Đúng-Sai nằm ngoài lượt kiểm chứng mù | `semantic_verifier._review_data` ẩn lời giải; `_explicit_key_conflict` chỉ kiểm nhãn đáp án rõ ràng; soát 05/11 ghi nhận một suy luận sai xuất hiện ở cả khóa và lời giải | Hai nhiệm vụ giải độc lập và kiểm định lời giải chưa tách riêng | Kiểm claim sau khi đã có verdict mù. Dùng evidence ID và quote nguyên văn, UNKNOWN chuyển rà. Chi phí thêm lượt model nếu không gộp được |
| High | P0 · Khả năng bỏ lọt | Model đồng ý đáp án/Bloom nhưng câu vẫn sai, mơ hồ hoặc thiếu tiền đề | Soát kỹ thuật đề 20 ngày 05/11 chỉ có 6/16 câu dùng nguyên trạng; dữ liệu thuộc cấu hình Claude cũ | Verdict cấp câu chưa yêu cầu chứng minh từng quan hệ quyết định; cùng model có thể lặp sai sót | Xây rubric và tập nhãn giảng viên, kiểm claim có dẫn nguồn, đo lỗi bỏ lọt |
| Medium | P1 · DOCX | Bảng được nối sau toàn bộ đoạn văn, làm thay đổi thứ tự | `extractor.extract_text_from_docx` duyệt riêng paragraphs rồi tables | Bộ trích chữ không đi theo thứ tự khối | Đọc xen kẽ khối, thử tài liệu có bảng, công thức và mục lồng. Thay đổi offset nên triển khai cho chỉ mục mới trước |
| Medium | P1 · PDF và metadata | Chưa xác minh khả năng giữ bố cục, công thức, bảng hoặc heading cho tài liệu đại diện | `extractor.extract_text_from_pdf` trả text theo trang; chunker có offset và trang, chưa có metadata chương/mục chuẩn | Trích text ưu tiên văn bản tuyến tính | Dựng fixture PDF có bảng/công thức rồi đo lỗi trước khi chọn parser |
| Medium | P1 · Phương án và khuôn | Điểm yếu nhiễu, độ nổi bật và lặp khuôn chưa được đo cấp đề | `mcq_option_issue` và reviewer hiện lọc một số lỗi phương án, trùng câu hoặc trùng kiến thức; chưa có nhãn chất lượng nhiễu hay thống kê khuôn | Kiểm trùng nội dung và kiểm khuôn đo hai thuộc tính khác nhau | Tạo rubric, đo mẫu stem và độ nhiễu theo lô. Giữ phân bố đáp án bằng hoán vị phương án |
| Medium | P2 · Token | Gemini gửi toàn bộ catalog đã chọn cho từng lần dựng payload, kể cả lượt sửa ít slot | `llm_generator` xây `chunks_text` trước `build_payload`; nhánh compact có cơ chế chọn packet riêng | Hai đường tạo payload chưa dùng chung chiến lược chọn nguồn | Thử A/B theo slot và chỉ bật nếu giữ đủ tiền đề, có đo token và độ đúng |

Cosine chỉ xếp hạng ứng viên. Khả năng trả lời theo nguồn vẫn phụ thuộc căn cứ được chọn và bước kiểm chứng. Chưa có fixture đại diện để kết luận tỷ lệ cắt đứt luận điểm hay thất thoát công thức.

## C. Kế hoạch ưu tiên

1. P0 khóa trích dẫn vào catalog đã gửi. Hậu kiểm PostgreSQL giữ vai trò xác nhận nguồn trước khi lưu.
2. P0 thiết kế kiểm định claim cho lời giải sau verdict mù. Phân loại SUPPORTED, CONTRADICTED, NOT_ENOUGH_INFO, phân biệt phát biểu sai chủ ý với lời giải trình bày như kiến thức. Bất đồng khóa chuyển rà, tuyệt đối không tự đổi đáp án.
3. P1 xây tập nhãn giảng viên cho claim, phương án nhiễu, khuôn và bao phủ. Chỉ hiệu chuẩn trọng số, ngưỡng PASS/REPAIR/NEED_REVIEW sau khi có mẫu. Hard gate đứng trước điểm chất lượng.
4. P2 đo token và latency theo phiên bản, so sánh theo cùng cấu hình. Cache reviewer chỉ xem xét với fingerprint đủ question, options, sources, model, prompt và phiên bản kiểm định.

## D. Thay đổi mã

- `backend/app/services/llm_generator.py`: xác thực raw source bằng chunk ID, khoảng ký tự và quote trong catalog. Giữ đường `evidence_id` hiện có.
- `backend/tests/test_semantic_verifier.py`: regression cho quote tự khai cùng chunk nhưng ngoài catalog.
- `backend/tests/test_generation_reliability.py` và `backend/tests/test_phase7_regression.py`: phản hồi Gemini giả lập dùng `evidence_id` đúng như hợp đồng trên đường gọi thật. Các kỳ vọng về retry, giữ câu hợp lệ và quota giữ nguyên.
- Không cần migration hoặc thay đổi hợp đồng API. Câu hỏi đã lưu không bị viết lại.

## E. Đánh giá

Hồi quy backend trên bản cuối: **421 passed, 1 skipped, 13 subtests passed** trong 55,14 giây. Đây là thời gian chạy pytest. Regression mới xác nhận quote ngoài catalog bị loại trước reviewer.

Kết quả live cũ xem [báo cáo nhiều học liệu](history/MULTI_DOCUMENT_GENERATION_REPORT_20261105.md) và [pilot tối ưu](history/GENERATION_SPEED_QUALITY_PROGRESS_20261110.md). Pilot 10/11 lỗi provider và không tạo câu, nên không dùng để đo độ đúng. Chưa có phép đo Gemini-only trước/sau, gold labels giảng viên, precision/recall hoặc chi phí trên mỗi câu được duyệt.

## F. Phần còn mở

### Kiểm chứng lời giải sau lượt giải độc lập

`GENERATION_CLAIM_REVIEW_ENABLED=true` bật lượt kiểm định thứ hai cho các ứng viên đã qua lượt giải mù. Cờ này cần `GENERATION_SEMANTIC_REVIEW_ENABLED=true`. Lượt sau nhận lời giải, đáp án và chứng cứ đã đối chiếu của câu. Nó yêu cầu liệt kê từng khẳng định quan trọng và phân loại `SUPPORTED`, `CONTRADICTED`, `NOT_ENOUGH_INFO`. Backend đối chiếu ID chứng cứ của từng câu và nguyên văn quote, loại verdict thiếu hoặc sai, giữ câu đủ căn cứ và cho các slot bị loại đi qua cơ chế sinh bù hiện có. Đáp án do generator chọn không bị tự đổi. Telemetry phân biệt `blind_answer` và `claims` bằng metadata.

Cờ mặc định tắt để giữ tương thích với cấu hình hiện có. Khi bật, mỗi batch có câu qua lượt giải mù phát sinh thêm lượt kiểm định, có thể chia batch nếu quá ngân sách. Việc khớp quote xác nhận nguồn được dẫn; model vẫn có thể bỏ sót khẳng định hoặc diễn giải sai. Cần đối chiếu rubric giảng viên và đo quota, tỷ lệ loại nhầm, thời gian trên Gemini thật.

Cấu hình cục bộ đã bật cờ. Khởi động lại backend để nạp. Hồi quy bản này đạt **425 passed, 1 skipped, 13 subtests**. Bốn ca tích hợp giả lập Gemini xác nhận thứ tự hai lượt, chấp nhận nguồn hợp lệ và loại mã nguồn sai, mâu thuẫn, thiếu căn cứ.

Điểm chất lượng hiệu chuẩn, phát hiện khuôn cấp đề, cache verdict, lịch sử nội dung trước/sau repair và benchmark live vẫn cần triển khai hoặc xác minh. Checkpoint có lý do loại, slot, provider và thời gian. Cần thống nhất quyền truy cập và thời hạn giữ nội dung trước khi lưu lịch sử câu hoặc claim bị loại.
