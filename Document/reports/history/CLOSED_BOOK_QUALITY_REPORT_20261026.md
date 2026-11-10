# Kiểm thử chất lượng đề thi không tài liệu — 26/10/2026

## Phạm vi thử

- Nguồn: bốn chunk đã lập chỉ mục của OS.pdf 185 trang, tại chỉ số 80, 100, 140, 175 (trang 76–77, 96–98, 139–141, 180–182). Đọc chỉ từ database QA cũ; không sửa tài liệu hoặc database này.
- Yêu cầu mỗi lượt: 8 câu, bốn loại MCQ/TRUE_FALSE/FILL_BLANK/ESSAY, phân bổ năng lực 50/25/25. Model sinh: `gemini-3.5-flash-lite` qua REST; sáu lượt cùng nguồn nhưng **khác phiên bản prompt/bộ lọc**, không phải sáu mẫu độc lập cho benchmark.
- Đo `elapsed_seconds` quanh lời gọi generator, gồm repair nếu có. Không gồm upload, index, retrieval Chroma, lưu DB, polling API hay frontend. Không suy ra p95 NFR từ các số này.
- Chỉ dùng Gemini Free Tier đã được chủ dự án xác nhận không bật Billing. Một lượt Groq Free Plan `openai/gpt-oss-120b` phản biện đúng 7 câu của lượt 4 theo sự cho phép riêng của chủ dự án; đây là probe QA, không phải bộ duyệt tự động trong production.
- File JSON từng lượt giữ stem, đáp án, nguồn và metadata provider; không chứa API key. **Không phải đề đã được giảng viên duyệt.**

## Kết quả từng phiên bản

| Lượt | Thay đổi chính | Câu được backend nhận / 8 | Lời gọi Gemini | Thời gian | Tổng token provider trả | Quan sát chất lượng |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [1](../../evidence/closed-book-20261026/gemini-trial-1.json) | Prompt thi đóng ban đầu | 8 | 1 | 6,85 s | 7.867 | Có nhãn Bloom cao cho câu hỏi nhớ lại |
| [2](../../evidence/closed-book-20261026/gemini-trial-2.json) | Prompt Bloom chi tiết hơn | 8 | 1 | 6,63 s | 7.864 | Lỗi Bloom vẫn lặp; câu tự luận Evaluate thiếu dữ kiện |
| [3](../../evidence/closed-book-20261026/gemini-trial-3.json) | Bộ lọc Bloom cục bộ, một repair | 6 | 2 | 10,61 s | 14.644 | Loại hai slot Evaluate; còn đáp án điền khuyết không được quote hỗ trợ và TRUE_FALSE Analyze chép nguồn |
| [4](../../evidence/closed-book-20261026/gemini-trial-4.json) | Kiểm tra đáp án FILL_BLANK xuất hiện trong quote | 7 | 2 | 11,91 s | 14.251 | Vẫn có 5/7 câu sai nguồn/Bloom khi đọc thủ công; khớp chuỗi không bảo đảm ngữ nghĩa |
| [5](../../evidence/closed-book-20261026/gemini-trial-5.json) | Bộ lọc độ bao phủ nguồn cục bộ | 6 | 2 | 8,39 s | 14.073 | Nguồn câu tự luận đầy đủ hơn; còn điền một ký hiệu `m` không rõ nghĩa và TRUE_FALSE Apply chép nguồn |
| [6](../../evidence/closed-book-20261026/gemini-trial-6.json) | Chặn ký hiệu một chữ cái và TRUE_FALSE bậc cao chép nguồn | 6 | 2 | 9,01 s | 14.609 | Không thấy lỗi nguồn rõ ràng ở sáu câu; hai câu Bloom bậc cao còn cần giảng viên xác nhận |

Lượt 4 được [Groq phản biện độc lập](../../evidence/closed-book-20261026/groq-review-trial-4.json): HTTP 200, 2.659 total token, 7 câu. Groq đánh dấu `answer_supported=false` ở câu 3/4/5/6/8, trùng năm lỗi do người đọc phát hiện; câu 1/2 được đánh dấu đạt. Kết quả này chỉ chứng minh probe bắt được lỗi trên bảy câu đã thử, không chứng minh độ chính xác chung của model phản biện. Không tự động gửi các đề sau sang Groq từ kết quả probe này.

## Nhánh generation dự phòng Groq

[Một lượt Groq thật](../../evidence/closed-book-20261026/groq-generation-trial-1.json) trên cùng bốn chunk OS.pdf yêu cầu 4 câu, một câu mỗi loại, năng lực 50/25/25. `openai/gpt-oss-120b` trả HTTP 200 ở 3 request, tổng 5.439 token; backend nhận **2/4 câu** sau một repair, 8,53 s quanh lời gọi generator. MCQ Remember về tiến trình bị chặn và TRUE_FALSE Understand về chi phí polling/ngắt đều tự đọc được và có nguồn hỗ trợ trong mẫu này. Slot FILL_BLANK sai schema; slot ESSAY Evaluate bị loại vì độ bao phủ nguồn thấp. Đây là sinh đề dự phòng thật, tách khỏi probe phản biện 7 câu; chưa chứng minh chất lượng Groq với đề 20 câu hoặc nhiều môn.

## Đọc từng câu lượt cuối

| Slot | Nhận xét thủ công | Trạng thái |
| --- | --- | --- |
| 1 — MCQ Remember | Hỏi trạng thái bị chặn; đáp án và trích dẫn phù hợp, câu không cần xem tài liệu | Có thể giữ làm nháp |
| 2 — TRUE_FALSE Remember | Phát biểu về tiến trình con khớp nguồn; nhãn Remember đúng hơn Understand | Có thể giữ làm nháp |
| 3 — FILL_BLANK | Câu đầu thiếu nguồn bám sát; vòng repair vẫn bị loại vì độ bao phủ nguồn thấp | Không lưu |
| 4 — ESSAY Understand | Giải thích lão hóa, nguồn hỗ trợ đáp án | Có thể giữ làm nháp |
| 5 — MCQ Apply | Chọn chặn ngắt cho bài toán miền găng đơn lõi; nguồn hỗ trợ, nhưng tình huống gần ví dụ gốc | Cần giảng viên xác nhận Bloom |
| 6 — TRUE_FALSE Apply | Tình huống SMP/nhân không độc quyền mới có dữ kiện; đáp án FALSE phù hợp nguồn | Có thể giữ làm nháp |
| 7 — FILL_BLANK Evaluate | Hai lượt trả câu không có thao tác đánh giá/tiêu chí; bị loại | Không lưu |
| 8 — ESSAY Evaluate | Đánh giá rủi ro giả định thu hồi tài nguyên; ba quote hỗ trợ hệ quả tắc nghẽn sau này | Cần giảng viên xác nhận Bloom và mức tự đủ dữ kiện |

**Kết luận chất lượng:** bản cuối không có câu nào được tự động chuyển REVIEWED. Có 6 câu Gemini qua kiểm tra kỹ thuật, trong đó 4 câu không thấy lỗi rõ ràng khi soát xét nhanh, 2 câu cần giảng viên xem lại nhãn Bloom; Groq dự phòng chỉ đạt 2/4 câu trong mẫu riêng. Cả hai cấu hình đều thiếu câu so với yêu cầu; job cùng cấu hình có thể kết thúc `PARTIAL_FAILED`. Không bù slot thiếu bằng ngân hàng câu hỏi hoặc thông tin ngoài nguồn.

## Thay đổi và giới hạn

Prompt Gemini/Groq nhấn mạnh thi không tài liệu, thao tác Bloom thật và trích dẫn đủ. `question_quality.py` kiểm tra câu chép gần nguồn mà gắn Bloom cao, Evaluate thiếu tiêu chí, Create thiếu nhiệm vụ thiết kế, đáp án điền khuyết không nằm trong quote, ký hiệu một chữ cái mơ hồ và độ bao phủ từ khóa quá thấp giữa câu/đáp án với chứng cứ. Slot bị loại được đưa vào vòng repair hiện có, không tăng vô hạn request. Câu Remember/Understand chép gần nguồn có thể hạ về Remember khi slot cho phép.

Độ bao phủ từ khóa là **heuristic**, không chứng minh nguồn hỗ trợ đáp án; cách diễn đạt đồng nghĩa có thể bị loại nhầm. Groq probe cho thấy lợi ích của phản biện độc lập nhưng chưa đủ cỡ mẫu để triển khai như bộ duyệt tự động và sẽ tiêu thụ thêm quota. Giảng viên vẫn phải kiểm tra khả năng trả lời khi không có tài liệu, tính đúng của đáp án, độ nhiễu MCQ và Bloom trước khi xác nhận REVIEWED. Chưa chạy bài 30 job đa môn, chưa đánh giá bằng rubric/gold labels của giảng viên và chưa lặp E2E BE/FE cho thay đổi này.

Pytest sau cùng chạy trên database QA mới tên `do_an_tn_cb_20261026_2754bdec`; các fixture có thao tác dọn bảng chỉ làm việc trên database mới này. Database `do_an_tn` và `do_an_tn_test` có sẵn không bị xóa/sửa. Ca migration cũ từng thất bại trên một database QA mới vì fixture tạo bảng trước khi Alembic có `alembic_version`; test đã được khóa vào database QA được đánh dấu và rỗng, rồi stamp trước vòng downgrade/upgrade. Kết quả pytest cuối và JUnit nằm ở [bằng chứng hồi quy](../../evidence/closed-book-20261026/do_an_tn_cb_20261026_2754bdec/pytest.xml).
