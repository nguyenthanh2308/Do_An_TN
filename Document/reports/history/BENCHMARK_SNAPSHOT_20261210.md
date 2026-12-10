# Báo cáo benchmark PHASE 7 — cập nhật 10/12/2026

Kết quả mới nhất: [tối ưu APIVN ngày 10/12/2026](#tối-ưu-apivn-ngày-10122026). Mẫu 5 câu đã đủ số lượng và có lượt nhanh hơn; **chất lượng học thuật và hiệu năng 10/15/20 câu trên bản này chưa được nghiệm thu**.

Mốc lịch sử 19/11/2026 về khả năng tạo đủ đề 10/15/20 câu, thời gian chờ quota và giới hạn chất lượng thủ công: [Kiểm thử tạo đủ đề 19/11/2026](GENERATION_COMPLETENESS_20261119.md). Các mục bên dưới giữ nguyên các phép đo trước để đối chiếu.

## 18/11/2026 — kiểm thử 20 câu trên bài giảng Pháp luật và sửa bộ chọn nguồn

Một job QA trên học liệu đã lập chỉ mục “Bài giảng Pháp Luật Đại Cương”, THEORY, 20 MCQ, ma trận 45% Trung bình / 45% Khá / 10% Giỏi, APIVN `deepseek-v4.1-flash`: `dcb9cc5a-d79c-48a1-acba-28574c457307` **SUCCEEDED 20/20** sau **1.079,22 giây**. 60/60 request APIVN trả HTTP 200, usage ghi nhận **220.286 token**, chờ pacing ứng dụng **633,41 giây**. Đề `38b1ad78-9ab3-4cad-908a-a74b55d068fb` giữ DRAFT. 20 trích dẫn đã lưu đều nằm trong vùng nguồn được phép. Đầu ra đủ số lượng nhưng **không đạt mục tiêu 20 câu trong 30 giây**.

Soát tay 20 câu: câu 10 và 19 cùng khai thác Khoản 2 Điều 51 Luật Hôn nhân và gia đình, làm giảm độ phủ kiến thức; các câu 13, 17, 18 gắn Apply nhưng thiên về nhận diện lại khái niệm/quy tắc từ tình huống. Câu 4 có đoạn trích dài mở đầu bằng Augustine trong khi hỏi Locke/Rousseau; cần giảng viên kiểm tra tính đủ căn cứ ở toàn đoạn. Vì vậy **20/20 là kết quả kỹ thuật, chưa phải 20/20 câu đạt chất lượng học thuật**. Một job không chứng minh độ ổn định hoặc p50/p90/p95.

Sau lượt này, test tái hiện chứng minh bộ chọn nguồn ưu tiên một nhận xét chung về “không phải khi nào kết quả ... trùng với mục đích” trước quy tắc có điều kiện và kết quả rõ ràng. Sửa điểm số nguồn cho câu vận dụng; kiểm thử hồi quy toàn backend sau sửa đầu tiên: **462 passed, 1 skipped, 13 subtests passed**. Lượt QA 5 câu Khá cùng bài giảng sau sửa đầu tiên, job `e8ac866b-11b8-4595-b484-433e376e8254`, chỉ **PARTIAL_FAILED 4/5** sau **348,68 giây**, 24 request APIVN, 194,46 giây chờ pacing. Slot còn thiếu bị loại vì sai Bloom, thiếu căn cứ hoặc lặp kiến thức. Đã phát hiện vòng cứu vẫn có thể lấy mệnh đề khác cùng chunk/đề tài đã dùng; sửa để ưu tiên chunk mới khi còn nguồn phù hợp, có regression test tái hiện. Chưa quy cải thiện cho sửa mới trước khi có kết quả model thật.

Lượt thử lại cùng cấu hình sau sửa đổi chunk, job `2c0b732e-2105-43d8-b688-80a2ee678822`: **SUCCEEDED 5/5** sau **204,81 giây**, 14 request APIVN, usage **53.975 token**, **104,86 giây** chờ pacing, 0 lỗi HTTP quan sát. Đề giữ DRAFT. Soát tay cho thấy câu 1–2 có tình huống và quy tắc tương đối rõ; câu 3–4 vẫn có dấu hiệu hỏi nhận diện thẩm quyền/loại trách nhiệm từ mô tả đã đủ nhãn, nên nhãn Apply cần giảng viên xem lại. Đây là một mẫu mới; chênh lệch 4/5 → 5/5 và 348,68 → 204,81 giây chưa đủ để khẳng định cải thiện ổn định. Backend sau sửa: **463 passed, 1 skipped, 13 subtests passed**.

Lặp bài 15 câu trên hai giáo án Tuần 9–10 sau cùng thay đổi, job `9df615cd-738d-49e2-bbf2-e78edb9845e4`: **PARTIAL_FAILED 10/15** sau **698,99 giây**, 46 request APIVN, usage **146.516 token**, **404,77 giây** chờ pacing; các slot 9, 11–14 không đạt. So với lượt trước cùng cấu hình **12/15** sau 854,76 giây/56 request, đầu ra ít câu hơn dù thời gian và request thấp hơn. Nhiều ứng viên bị `SEMANTIC_BLOOM_MISMATCH`, `SEMANTIC_DUPLICATE_KNOWLEDGE`, thiếu căn cứ hoặc không có output hợp lệ. Không có bằng chứng đủ để quy chênh lệch cho riêng thuật toán chọn nguồn vì model có biến thiên giữa hai lần. Sau quan sát này, phạm vi ưu tiên quy tắc và đổi chunk mới được thu hẹp về **một học liệu**; hành vi chọn nguồn nhiều học liệu quay về như trước. Bản thu hẹp chưa có phép đo model thật mới.

Sau thu hẹp phạm vi, **31/31 kiểm thử lập kế hoạch nguồn đạt**. Chưa chạy lại toàn bộ backend suite và chưa đo model thật trên nhiều học liệu với bản thu hẹp: lệnh test đầy đủ cần ghi Chroma/DB của dự án, trong khi phiên sandbox hiện chỉ cho đọc tại thư mục dự án; yêu cầu chạy ngoài sandbox bị hệ thống xét duyệt tự động từ chối do giới hạn sử dụng. Backend QA cổng 8001 đã dừng. Không dùng số liệu 463 tests của phiên trước làm bằng chứng cho bản sửa cuối.

Giảng viên xác nhận đề Lịch sử & Địa lí được kiểm tra **cả kiến thức và kỹ năng trong giáo án**. Các câu về đọc lược đồ hoặc đánh giá nguồn Internet vì vậy không bị loại chỉ vì thuộc nhóm kỹ năng; vẫn phải kiểm tra căn cứ, đáp án và mức Bloom của từng câu.

## Đợt kiểm thử 5/10/15/20 câu trên hai giáo án Tuần 9–10

Đầu vào cố định: “KHBD LS&ĐL 4 - Tuần 9.docx” và “KHBD LS&ĐL 4 - Tuần 10.docx”, THEORY, MCQ, ma trận 45% Trung bình / 45% Khá / 10% Giỏi. Chạy tuần tự trên backend QA riêng cổng 8001 với APIVN `deepseek-v4.1-flash`; embedding dùng Gemini. Bản mã đo đã mở tối đa năm vòng sinh, trong đó các vòng từ thứ ba chỉ cứu slot còn thiếu và đổi mệnh đề nguồn. Không hạ kiểm tra trích dẫn/đáp án/Bloom. Mỗi cỡ đề có đúng **một job**; các phép đo này không chứng minh tỷ lệ ổn định hoặc p50/p90/p95. Các đề lưu DRAFT.

| Cỡ đề | Job | Kết quả | Thời gian terminal | Request APIVN | Token ghi nhận | Chờ pacing ứng dụng | Trích dẫn ngoài vùng nguồn |
| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: |
| 5 | `775878db-d116-41e8-97fa-997fb2e34a5f` | **SUCCEEDED 5/5** | 76,98 s | 6/6 HTTP 200 | 18.166 | 43,47 s | 0 |
| 10 | `4cf085ab-12c5-44b8-b24f-de5855883e80` | **SUCCEEDED 10/10** | 463,97 s | 31/31 HTTP 200 | 73.466 | 311,38 s | 0 |
| 15 | `35c91184-5573-4ec5-a337-03e37ec481a6` | **PARTIAL_FAILED 12/15** | 854,76 s | 56/56 HTTP 200 | 170.808 | 492,36 s | 0 |
| 20 | `f067e684-e82a-4c87-ae0b-50cfd4fde6b8` | **PARTIAL_FAILED 15/20** | 1.148,41 s | 70/70 HTTP 200 | 235.728 | 667,74 s | 0 |

Job giảng viên cần điều tra `749a1345-2a17-4c30-882d-dbf6f98a72b9` đạt 7/10 trước sửa lượt cứu: thiếu một slot Trung bình và hai slot Khá; 25/25 HTTP 200, loại do thiếu căn cứ, trùng kiến thức hoặc không đúng thao tác Bloom. Trong lượt QA, 10 câu cần 31 request và hơn 7 phút; 15/20 câu dù 70 request và hơn 19 phút vẫn không đủ. Slot thiếu ở cỡ 15 là 10/13/14 (Khá); ở cỡ 20 là 14/16/17/18 (Khá) và 20 (Giỏi). Hai giáo án có nhiều chỉ dẫn dạy học, ít quan hệ nội dung độc lập để tạo thêm câu vận dụng/đánh giá khác nhau. Đây là kết luận từ mẫu trên; không quy mọi lỗi cho riêng model hay riêng học liệu.

Soát tay các đề đã lưu cho thấy hai tài liệu đều được dùng và không có trích dẫn từ dòng HS trả lời/mục tiêu bài học. Tuy nhiên một số câu mức Khá hỏi về **chọn nguồn Internet hoặc đọc chú giải lược đồ**, cần giảng viên xác nhận có nằm trong mục tiêu thi địa lí vùng Đồng bằng Bắc Bộ hay không. Một số câu đánh giá cũng có phương án nhiễu dễ loại; do đó 5/5 và 10/10 là **thành công kỹ thuật, chưa phải nghiệm thu học thuật**. Sau đợt đo đã bổ sung dừng khi hai vòng cứu liên tiếp không sinh thêm câu và thông báo số câu thiếu theo mức năng lực; hai thay đổi cuối này chỉ qua test hồi quy, chưa đo lại model thật. Backend cuối: **461 passed, 1 skipped, 13 subtests passed**.

## 17/11/2026 — điều tra job hai học liệu 9/10 và chạy lại trên mã mới

Job giảng viên `100cf1a4-db98-49fe-bf48-6c3efb211299` dùng “KHBD LS&ĐL 4 - Tuần 9.docx” và “KHBD LS&ĐL 4 - Tuần 10.docx”, THEORY, 10 MCQ, ma trận 4 Trung bình / 4 Khá / 2 Giỏi: **PARTIAL_FAILED 9/10** sau 398,64 giây. APIVN `deepseek-v4.1-flash` trả **28/28 HTTP 200**, usage ghi nhận 74.600 token, chờ pacing ứng dụng 231,74 giây. Slot 5 (Khá/Apply) bị loại qua ba vòng vì thiếu căn cứ, trùng kiến thức hoặc câu chưa thực sự vận dụng; không có bằng chứng 429 hay hết quota. Backend cổng 8000 đã khởi động lúc 12:21, trước khi bộ lọc nguồn được cập nhật lúc 14:12, nên job lúc 14:56 vẫn dùng mã cũ. Đối chiếu 11 chứng cứ đã lưu với bộ lọc hiện tại cho thấy **9/11 không còn đủ điều kiện làm nguồn**; đề cũ giữ DRAFT, không xem 9/10 này là đạt chất lượng.

Sửa thêm hai dạng rò lọc thấy trên giáo án: `| - HS trình bày` nằm giữa dòng bảng DOCX và dòng mục tiêu “Kể được/Nhận xét ... được/Đưa ra được”. Hai test tái hiện đều lỗi trước sửa và đạt sau sửa; toàn bộ backend đạt **457 passed, 1 skipped, 13 subtests passed**. Sau đó chạy đúng một job QA cùng hai tài liệu/cấu hình trên backend riêng dùng source policy v6: `77fa9427-d67b-4a27-8029-fadfa8a87fc5` **SUCCEEDED 10/10** sau **272,59 giây**, **20/20 HTTP 200** (APIVN), **53.993 token**, **169,08 giây** pacing. Đề `1e6a0fb7-c8ac-40d1-9318-b40a56d0f590` giữ DRAFT. Cả 10 câu dẫn nguồn từ đúng hai tài liệu đã chọn; toàn bộ trích dẫn nằm trong phạm vi được bộ lọc v6 cho phép và không chứa nhãn “HS trả lời/HS nêu/HS trình bày” hay mục tiêu bài học.

Soát tay kỹ thuật vẫn phát hiện các câu 6, 8, 10 nghiêng về kỹ năng đọc lược đồ/đánh giá nguồn Internet hơn kiến thức địa lí của vùng; giảng viên cần quyết định chúng có phù hợp mục tiêu kiểm tra hay không. Câu 9 nói như thể địa hình thấp, bằng phẳng tự nó gây khó khăn, trong khi đoạn trích chỉ khẳng định **điều kiện tự nhiên nói chung** có cả thuận lợi và khó khăn; quan hệ nhân quả cụ thể cần nguồn bổ sung hoặc sửa đáp án. Vì vậy **10/10 là thành công về số lượng và kiểm tra tự động, chưa được nghiệm thu học thuật**. Hai lượt dùng phiên bản mã khác nhau; không quy toàn bộ chênh lệch thời gian/số request cho một sửa đổi đơn lẻ và không tính p50/p90/p95 từ n=1 mỗi phiên bản.

## 17/11/2026 — kiểm thử trực tiếp qua giao diện sau sửa lọc nguồn

Đăng nhập bằng phiên QA của giảng viên sở hữu học liệu và thao tác trên giao diện Next.js: chọn đúng “KHBD LS&ĐL 4 - Tuần 9.docx”, THEORY, 10 câu MCQ, ma trận 5 Trung bình / 4 Khá / 1 Giỏi, rồi bấm tạo job. Frontend gọi backend FastAPI chạy mã mới trên cổng QA 8001; backend người dùng ở 8000 không bị thay đổi. Job `a37efa27-e98c-466b-b689-773c649fc581` kết thúc **SUCCEEDED 10/10**, 0 câu thất bại, sau **445,04 giây**. Generation và semantic review đều qua APIVN `deepseek-v4.1-flash`: **31/31 HTTP 200** (9 sinh, 22 soát xét), **86.603 token** do provider ghi nhận, **268,93 giây** chờ pacing ứng dụng. Đề `d563fa44-66bd-4f55-b226-c12a60b28283` giữ **DRAFT**. Giao diện mở đủ 10 thẻ câu và 10 vùng chứng cứ; không có nút tải PDF/DOCX trước duyệt, không có lỗi console trong lượt kiểm tra. Chưa thử thao tác duyệt/xuất vì đây là đề QA cần giảng viên soát.

Soát tay kỹ thuật 10 câu cho thấy đáp án đúng nhìn chung phù hợp với đoạn dẫn và không còn trích “HS trả lời” hoặc bước hoạt động lớp. Tuy vậy câu 1 và 7 cùng kiểm tra ý “chủ động phòng tránh khó khăn tự nhiên”; một số phương án nhiễu quá dễ loại vì chứa mệnh đề tuyệt đối; câu 8 suy rộng về san lấp bãi sông từ mệnh đề bảo vệ thiên nhiên; câu 9 đưa giống cây ưa lạnh/chịu úng vào tình huống rét và mưa nhưng không làm rõ ngưỡng chịu đựng. **10/10 là số câu qua kiểm tra tự động, chưa phải 10/10 câu được giảng viên nghiệm thu học thuật.** Mẫu này chỉ gồm một đề, một học liệu; chưa chứng minh tỉ lệ thành công ổn định ở môn khác, đề 20 câu hoặc chất lượng đề đã sẵn sàng xuất bản. Không tính p50/p90/p95 từ n=1.

## 17/11/2026 — job 9/10 trên giáo án Đồng bằng Bắc Bộ

Một lượt QA sau khi bỏ dòng “HS trả lời” và mục tiêu hoạt động, cùng cấu hình đề, job `927d8fd9-d76d-408d-a7b2-47d8d8f11503`: **PARTIAL_FAILED 7/10** sau 333,87 giây, 23/23 request HTTP 200, 65.240 token, 171,76 giây chờ pacing. Đạt 5 Trung bình / 1 Khá / 1 Giỏi; ba slot Khá còn thiếu vì đáp án chưa được chứng minh, sai mức Bloom hoặc model không trả câu hợp lệ. Soát tay phát hiện một câu Trung bình vẫn hỏi về hoạt động thảo luận nhóm thay vì kiến thức địa lí; vì vậy **7/10 tự động chưa phải 7 câu đạt chất lượng**. Sau lượt QA đã lọc thêm dòng hoạt động lớp và cắt tiền tố “GV chốt/GV mở rộng” để chỉ giữ mệnh đề giảng giải với offset gốc. Bộ lọc cuối còn 12 mệnh đề neo trên giáo án này; **chưa chạy model thật sau sửa cuối**. Không gộp hai lượt khác phiên bản code để tính p50/p90/p95.

Job `067d629b-f569-4930-98bf-1dfc11ed2d63`, học liệu “KHBD LS&ĐL 4 - Tuần 9.docx”, THEORY, 10 MCQ, ma trận 5 Trung bình / 4 Khá / 1 Giỏi, model APIVN `deepseek-v4.1-flash`: **PARTIAL_FAILED 9/10** sau 404,51 giây. 28/28 request HTTP 200, usage ghi nhận 73.258 token, 228,81 giây chờ pacing. Slot 9 (Khá) không qua kiểm chứng; lý do gồm `SEMANTIC_BLOOM_MISMATCH`, `SEMANTIC_CLAIM_INSUFFICIENT`, `HIGH_BLOOM_ANSWER_RESTATES_STEM` và thiếu output. n=1 nên không tính p50/p90/p95.

Soát nguồn sau job phát hiện nhiều câu đã lưu trích dòng “HS trả lời” hoặc mục tiêu hoạt động trong giáo án. Đây là đáp án mẫu/định hướng dạy học, **không phù hợp quy tắc sinh câu mới từ phần giảng giải**. Do đó 9/10 chỉ là số câu qua bộ kiểm tra tại thời điểm chạy, không phải 9 câu được nghiệm thu. Lượt cứu mới đổi mệnh đề ưu tiên khi lỗi là thiếu căn cứ hoặc sai Bloom, nhưng giữ mệnh đề khi chỉ cần sửa đáp án. Đề cũ giữ DRAFT để giảng viên kiểm tra; không sửa/xóa dữ liệu cũ.

## 17/11/2026 — hai lượt thử model thật trên ba chương Triết học

Cùng cấu hình: “Chương 08 - Lý luận nhận thức.docx”, “Chương 09 - Tự nhiên và xã hội.docx” và “Chương 10 - Hình thái kinh tế - xã hội.docx”; THEORY, 10 MCQ, ma trận 4 Trung bình / 4 Khá / 2 Giỏi. Generation và kiểm chứng đều qua APIVN `deepseek-v4.1-flash`, REST `httpx` 0.28.1; embedding đã có trong chỉ mục, không đo lại ở hai job này. Máy Windows 11, Ryzen 5 5600H, RAM khoảng 23,4 GiB. Ngân sách pacing của **ứng dụng** là 4 RPM/30.000 TPM, không phải quota tài khoản được APIVN xác nhận. Mỗi cấu hình chỉ thử một lần; hai lượt khác phiên bản code nên không tính p50/p90/p95 hoặc suy ra mức cải thiện ổn định. Mọi đề giữ DRAFT.

| Lượt | Job | Kết quả | Thời gian | APIVN request | Usage ghi nhận | Chờ pacing | Lỗi HTTP quan sát |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1: sau sửa prompt dùng chung và lọc nguồn chính | `b11db1f3-4971-427e-8f81-ef0019896882` | PARTIAL_FAILED **6/10**; 2 Trung bình, 3 Khá, 1 Giỏi | 383,20 s | 25 | 71.481 token | 209,82 s | 1 review HTTP 503 |
| 2: sau lọc cả nguồn mở rộng và retry review 502/503/504 | `37652c5c-3e9e-4b5e-847c-87ba0a0d6539` | PARTIAL_FAILED **7/10**; 3 Trung bình, 4 Khá, 0 Giỏi | 408,33 s | 27 | 72.630 token | 221,71 s | 0/27; tất cả HTTP 200 |

Lượt 2 không còn trích mục tiêu học tập/đề mục làm nguồn trong gói mở rộng và không gặp lỗi dịch vụ review; nhưng cả hai vị trí Giỏi không tạo được câu hợp lệ. Các lý do loại nổi bật gồm `HIGH_BLOOM_ANSWER_RESTATES_STEM` (7), `MISSING_SLOT_OUTPUT` (7), `LEXICAL_REVIEW_REQUIRED` (5), `SEMANTIC_CLAIM_INSUFFICIENT` (3). Soát tay bảy câu đã lưu còn thấy ít nhất ba câu mức Khá chỉ hỏi lại vai trò/cơ sở đã học hoặc lặp quan hệ ghi trong stem; **7/10 tự động không tương đương 7 câu được nghiệm thu chuyên môn**. Sau phép đo đã siết prompt sinh và giám khảo Bloom theo nguyên tắc dùng chung các môn; chưa có lượt model thật nào đo tác động của thay đổi cuối này. Không chạy lượt thứ ba vì phạm vi cho phép của người dùng là tối đa hai lượt.

**Kết luận:** chưa đạt 10/10, chưa đạt ma trận Bloom, chưa chứng minh độ chính xác hoặc tính ổn định. Vấn đề còn lại là chất lượng và độ đa dạng mệnh đề nguồn phù hợp mức cao cùng khả năng model suy luận đúng Bloom; tăng context đơn thuần không chứng minh sẽ giải quyết được. Test backend sau hai lượt và sửa prompt cuối: 452 passed, 1 skipped, 13 subtests passed.

## 17/11/2026 — kiểm tra hồi quy trên Chương 10 Triết học

Job thật `12561537-4f13-4a63-bd24-3bc5f26cf140`, một tài liệu “Chương 10 - Hình thái kinh tế - xã hội.docx”, THEORY, 10 MCQ, ma trận 4/4/2: **PARTIAL_FAILED 4/10** sau 681,68 giây. 46 lượt APIVN đều HTTP 200 (14 sinh, 32 soát xét); thời gian chờ quota 414,06 giây. Nguyên nhân loại chính ghi trong checkpoint: `SEMANTIC_CLAIM_INSUFFICIENT` 22 lần, `LEXICAL_REVIEW_REQUIRED` 11 lần, `SEMANTIC_BLOOM_MISMATCH` 7 lần. Ba trong bốn câu đã lưu trích mục tiêu học tập hoặc đề mục làm nguồn, nên 4/10 là kết quả kỹ thuật, **không phải 4 câu đã được nghiệm thu học thuật**.

Sau khi lọc lại mục tiêu học tập/đề mục, tài liệu này còn 4 mệnh đề ứng viên trong phần được phép dùng. Preflight mới từ chối yêu cầu 10 câu với mã `INSUFFICIENT_SOURCE_COVERAGE` trước khi gọi model; bài giảng Pháp luật dài vẫn qua preflight. Prompt mức Khá đã được sửa để hỗ trợ Apply hoặc Analyze theo quan hệ có trong nguồn, áp dụng chung cho các môn. Hai lượt model thật trên **ba chương** sau sửa được ghi ở mục trên; chúng chưa chứng minh tỷ lệ 10/10 hoặc chất lượng ổn định. Kết quả 450 passed là mốc test trước hai lượt đó.

## 16/11/2026 — APIVN DeepSeek trên học liệu thật

Đo tuần tự qua pipeline backend hiện tại, provider generation/review đều là APIVN `deepseek-v4.1-flash` (REST `httpx` 0.28.1); embedding dùng Gemini. Máy Windows 11, Ryzen 5 5600H, RAM khoảng 23,4 GiB theo cấu hình đã ghi ở phần môi trường bên dưới. Ngân sách **cấu hình ứng dụng** APIVN là 4 RPM/30.000 TPM; đây không phải xác nhận hạn mức thực của tài khoản. Các đề đều giữ DRAFT. Mẫu rất nhỏ và các vòng sửa code khác nhau, nên không tính p50/p90/p95 hoặc quy cải thiện toàn bộ cho một thay đổi đơn lẻ.

| Nguồn / phiên bản | Ma trận THEORY MCQ | Kết quả terminal | Thời gian | HTTP request APIVN | Usage ghi nhận | Thời gian pacing |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Chương 08 + 09 Triết học, trước sửa chọn nguồn đa tài liệu | 4 Trung bình / 4 Khá / 2 Giỏi | PARTIAL_FAILED 8/10, job `135d7103` | 331,25 s | 24/24 HTTP 200 | 62.211 token | 210,17 s |
| Bài giảng Pháp Luật Đại Cương, trước sửa gói nguồn frame | 4 / 4 / 2 | PARTIAL_FAILED 5/10, job `0c649dd7` | 614,95 s | 39/39 HTTP 200 | 117.602 token | 394,04 s |
| Cùng tài liệu/ma trận, sau sửa chọn nguồn và packet ID, trước sửa quote frame | 4 / 4 / 2 | PARTIAL_FAILED 7/10, job `88c6f1c0` | 450,51 s | 31/31 HTTP 200 | 100.952 token | 267,14 s |
| Cùng tài liệu/ma trận, sau chuẩn hóa frame và sửa bloom verifier | 4 / 4 / 2 | PARTIAL_FAILED 8/10, job `60f65d11` | 452,57 s | 28/28 HTTP 200 | 108.412 token | 268,40 s |
| Cùng tài liệu/ma trận, sau mở multi-candidate APIVN | 4 / 4 / 2 | PARTIAL_FAILED 9/10, job `a019fc07` | 398,07 s | 26/26 HTTP 200 | 105.120 token | 243,81 s |
| Cùng tài liệu/ma trận, bản chốt phân tán chunk và tối ưu neo quy tắc pháp lý | 4 / 4 / 2 | **SUCCEEDED 10/10**, job `70d8e7c4` | 498,52 s | 33/33 HTTP 200 | 129.840 token | 321,11 s |

Bài giảng Pháp Luật Đại Cương có 230 chunk, khoảng 625.646 ký tự được phép dùng và 2.010 mệnh đề qua bộ lọc lúc đo; số lượng này **không** chứng minh đủ căn cứ cho từng mức Bloom. Lượt 4 câu Khá trên Chương 09 chỉ đạt 0/4: tài liệu này có phần lớn là đề mục và câu hỏi ôn tập, chỉ ba câu giảng giải đầu chương thực sự được chọn làm mệnh đề chính. Một lượt chẩn đoán 4 câu Khá từ Bài giảng Pháp Luật Đại Cương đạt 0/4 trong 27,7 s với 2 request vì cả 8 ứng viên bị `rule_quote` của frame lệch chuỗi nguyên văn; không có lỗi ID ngoài packet hoặc thiếu citation trong lượt đó. Sau khi bỏ so chữ phụ trợ và giữ kiểm tra ID/citation + blind/claim review, lượt 4 câu Khá khác đạt 2/4 trong 69,04 s với 5 request, 19.824 token, 32,09 s pacing; hai câu còn lại bị loại do Bloom/lời giải chưa đủ căn cứ. Đây là **hai mẫu khác nhau**, chưa chứng minh tỷ lệ thành công ổn định.

Sau loạt cải tiến kỹ thuật (mở multi-candidate trên APIVN, chuẩn hóa frame ứng dụng pháp luật, phân tán chunk độc lập tránh trùng lặp chủ đề và tinh chỉnh hàm tính điểm quy tắc pháp lý), kết quả đo cuối cùng xác nhận job `70d8e7c4-df18-44ad-818a-beb052d9c617` đạt **10/10 câu hợp lệ**, đúng 100% ma trận quy định (4 Trung bình / 4 Khá / 2 Giỏi) với thời gian 498,52 giây:
- **Phân bổ Bloom thực tế:** 4 câu mức Biết/Hiểu (Mục đích quản lý, vị trí Luật Dân sự, điều kiện vi phạm pháp luật, quan điểm Cicero về luật và công lý); 4 câu mức Vận dụng (Tình huống Công ty X vi phạm trật tự xây dựng, Anh H bị xử phạt vi phạm giao thông, Anh T cố ý gây thương tích nhưng nạn nhân né được, Quyết định xử phạt của Chủ tịch UBND huyện P); 2 câu mức Đánh giá (Lập luận về giả định phức tạp trong Điều 51 Luật Hôn nhân & gia đình, lập luận về tự do ý chí và giới hạn xâm phạm quyền người khác theo Điều 3 BLDS 2015).
- **Loại bỏ hoàn toàn rò rỉ siêu dữ liệu:** 10/10 câu hỏi thuần túy kiến thức pháp lý và tình huống khép kín; không còn câu hỏi về tên tác giả, giáo trình, mục lục, trường đại học hay số trang.
- **Tính tự thân (Closed-book):** Toàn bộ tình huống đưa đầy đủ dữ kiện vào stem, không còn câu nào dẫn "theo giáo trình", "theo đoạn trích" hay gợi ý đáp án ngay trong câu hỏi.
- **Hạ tầng kiểm thử:** Bộ test suite backend tiếp tục duy trì **446 passed, 1 skipped, 13 subtests passed** (100% green). Đề thi tự động được lưu trạng thái DRAFT chờ giảng viên phê duyệt cuối cùng.

## 10/11/2026 — pilot sau P0–P3

[Báo cáo tiến độ, giới hạn và điều kiện tiếp tục](GENERATION_SPEED_QUALITY_PROGRESS_20261110.md). Mã tối ưu P0–P3 đạt **420 passed, 1 skipped, 13 subtests** backend; đây là kết quả kiểm thử phần mềm, không phải phép đo chất lượng đề. Frontend và backend đã kết nối trong pilot; không có bản build frontend mới được ghi nhận trong đợt này.

Một job browser thật với sáu học liệu QA, `BALANCED`, 5 MCQ, Bloom 20/60/20: **FAILED 0/5 sau 123,314 giây**. Bốn request Claude generation và một request Claude review qua 9Router trả HTTP 500; Gemini generation dự phòng trả một HTTP 200. Claude được giữ làm giám khảo nên câu chưa qua kiểm chứng không được lưu. Sáu response gồm năm HTTP 500 và một HTTP 200; provider 21,762 giây, pacing 56,142 giây, usage proxy 13.158 token. [Raw result](../../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/result.json), [job/checkpoint](../../evidence/multi-document-generation-20261110T014710Z-bc879a/repeat-01-balanced-mcq-5/job.json).

Một smoke số học công khai tới cùng route Claude cũng nhận HTTP 500 sau 1,909 giây; không gửi học liệu. Dừng trước 10/15/20 câu. **Chưa có câu để đánh giá đáp án/Bloom; chưa tính p50/p90/p95 hay công bố cải thiện thời gian.** P4 đồng thời chưa triển khai. Các mục dưới đây là lịch sử của phiên bản trước và không thay cho kết quả mới.

## 05/11/2026 — nhiều học liệu và giám khảo Claude

[Kết quả, AC và các vòng chưa đạt](MULTI_DOCUMENT_GENERATION_REPORT_20261105.md). Bản triển khai cuối có chọn 1–20 học liệu, source policy v3 và `GENERATION_REVIEW_PROVIDER=ninerouter`. Ma trận thử giữ nguyên 20/60/20; không dùng ngân hàng câu hỏi hoặc đổi tỷ lệ để bù số lượng.

| Mẫu / thời điểm | n | Kết quả tự động | Thời gian terminal | Request và usage proxy |
| --- | ---: | --- | ---: | --- |
| Sáu nguồn, 10 THEORY MCQ+TRUE_FALSE, trước chốt pin; toàn bộ request thực tế là Claude | 1 | PARTIAL_FAILED 5/10 | 249,701 s | 13 HTTP 200; 98.492 token |
| Sáu nguồn, 20 BALANCED MCQ, sau chốt pin và policy v3 | 1 | PARTIAL_FAILED 16/20 | 548,657 s | 17 HTTP 200; 171.110 token |

Lượt 20 cuối: 9 generation + 8 review, đều route `kr/claude-sonnet-4.5`. Provider 351,776 s, pacing 181,887 s. Số câu tự động theo năng lực 4/10/2, khác yêu cầu 4/12/4. Tỷ lệ slot thiếu 4/20 = 20%; tỷ lệ HTTP lỗi ghi nhận 0/17; job thiếu đề 1/1. Không quan sát 429/hết quota trong mẫu, không suy ra quota vô hạn. Nguồn của toàn bộ câu thuộc đúng sáu tài liệu đã chọn, quote và offset khớp; tất cả đề giữ DRAFT.

Soát kỹ thuật đủ 16 câu của lượt cuối: **6/16 dùng được nguyên trạng**, tương đương 6/20 yêu cầu; phân bổ thực dùng được 4/2/0, chưa khớp 4/12/4. Có câu không có đáp án hợp lệ và câu gán sai Bloom. [Rubric và nhận định từng câu](../../evidence/multi-document-generation-20261105T041752Z-e475d6/repeat-01-balanced-mcq-20/manual-review.json) do agent kỹ thuật thực hiện, chưa được giảng viên thẩm định.

**Chưa đạt số lượng, mục tiêu 20 câu dưới 30 giây hoặc nghiệm thu chất lượng.** Không tính p50/p90/p95 từ n=1 mỗi cấu hình. Soát kỹ thuật giấu đáp án/Bloom ghi riêng từng câu, không thay phiếu giảng viên. Lượt 10 chưa lặp lại sau chốt pin; khi đo, cả 13 request đã dùng Claude. Proof v1→v3 xác nhận vùng nguồn của sáu tệp không đổi. Không gọi hai phiên bản là cùng một phép đo lặp.

Một lượt 20 trước pin đạt 14/20 sau 393,157 s nhưng thực tế trộn Claude và Gemini, kèm hai HTTP 503 và một lỗi mạng không có HTTP response. Không dùng lượt đó chứng minh Claude nhanh hơn. Các vòng 5/10, 9/10 của người dùng, các vòng partial và control khác học liệu đều được giữ trong báo cáo liên kết.

Môi trường đo: Windows 11 / Ryzen 5 5600H / RAM 23,39 GiB; Python 3.13.15, httpx 0.28.1, ChromaDB 1.5.9, Pydantic 2.14.1; Chromium 151.0.7922.34 / Playwright 1.64.1. Generation/review dùng REST httpx qua 9Router, không dùng Anthropic SDK; model ID là alias tuyến, chưa chứng nhận độc lập backend model. Embedding `gemini-embedding-001`, dimension 768. Giữ cache giữa các lượt. Ngân sách app 4 RPM / 30.000 TPM cho ninerouter; không phải quota tài khoản xác minh live. Ngày đo 05/11/2026; timestamp, cấu hình và hash ở [metadata](../../evidence/multi-document-20261105/validation-metadata-deployed.json).

[Raw 10 câu](../../evidence/multi-document-generation-20261105T035515Z-c77669/repeat-01-theory-mixed-10), [raw 20 sau pin](../../evidence/multi-document-generation-20261105T041752Z-e475d6), [397 tests, 1 skip và 13 subtests](../../evidence/multi-document-20261105/regression-pinned-review.xml). Build frontend đạt. Các mục phía dưới là lịch sử, không phải trạng thái code/chất lượng hiện tại.


## Sau tối ưu worker/transport và chọn ứng viên — 04/11/2026

Browser thật chạy tuần tự cùng học liệu QA TXT 12.279 byte, 6 chunk; MCQ BALANCED 40/40/20. Model route ghi nhận `kr/claude-sonnet-4.5`, embedding `gemini-embedding-001`; môi trường Windows/Ryzen 5 5600H/RAM 23,39 GiB, Python 3.13.15/httpx 0.28.1, Chromium 151.0.7922.34/Playwright 1.64.1. Giữ cache giữa các lượt.

| Cỡ đề | n | Số câu qua tự động / trạng thái | Thời gian đến terminal | Request generation / usage token |
| --- | ---: | --- | ---: | ---: |
| 5 | 1 | 5/5 SUCCEEDED | 34,624 s | 1 / 9.153 |
| 10 | 1 | 10/10 SUCCEEDED | 135,773 s | 6 / 49.503 |
| 15 | 1 | 15/15 SUCCEEDED | 209,882 s | 8 / 68.223 |
| 20 | 1 | 20/20 SUCCEEDED | 322,981 s | 12 / 107.593 |

27/27 generation HTTP 200, không quan sát lỗi quota; terminal lỗi 0/4 trong **vòng cuối này**. Giữ các vòng trước, kể cả vòng 20 RUNNING đến timeout/hủy trước sửa lỗi unique thứ tự. Không dùng bốn cỡ đề khác nhau để tính p50/p90/p95; chưa đạt mục tiêu 30 giây hoặc benchmark thống kê. Soát cả 50 câu vẫn phát hiện đáp án/tình huống/Bloom cần sửa, mọi đề giữ DRAFT. [Báo cáo và mọi vòng đo](GENERATION_LADDER_OPTIMIZATION_20261104.md), [so sánh thô](../../evidence/generation-ladder-20261104T091734Z-4fe06f/comparison.json), [postcheck DB](../../evidence/generation-ladder-20261104T091734Z-4fe06f/postcheck.json). Các phần sau là mốc lịch sử, không phải code mới nhất.

## Quan sát UI thật 20 MCQ qua Kiro — 04/11/2026

Một job browser thật, 20 MCQ, BALANCED 40/40/20 trên học liệu QA TXT 6 chunk. Kết quả **PARTIAL_FAILED 13/20 sau 486,32 s**, không đạt số lượng hoặc thời gian mục tiêu. UI ở 95% trong 172,33 s, valid_count vẫn tăng 12 → 13 trong khoảng này.

13 generation requests đều HTTP 200, model ID checkpoint `kr/claude-sonnet-4.5`; tổng request latency 448,238 s, pacing 21,437 s, usage 141.246 token; 6 batch có lượt sửa. Không quan sát 429 hoặc hết quota ngày. Tỷ lệ slot không đạt 7/20 = 35%; tỷ lệ HTTP generation lỗi 0/13; job kết thúc một phần 1/1. Không đồng nhất các tỷ lệ này với tỷ lệ đúng chuyên môn.

Upload → READY 5,61 s có dùng cache còn lưu. Python 3.13.15/httpx 0.28.1, ChromaDB 1.5.9, Gemini embedding `gemini-embedding-001`; Chromium 151.0.7922.34/Playwright 1.64.1; Windows 11, Ryzen 5 5600H, RAM 23,39 GiB. Generation qua 9Router cục bộ, ngân sách ứng dụng 4 RPM/30.000 TPM; không phải hạn mức tài khoản xác minh trực tiếp từ nhà cung cấp.

**n=1, không tính p50/p90/p95 và chưa đạt benchmark.** Soát 13 câu còn lỗi về tính duy nhất đáp án, Bloom và dữ kiện tình huống. Hai file xuất QA chỉ có 13 câu; đề đã trả DRAFT. [Báo cáo UI](UI_20_QUESTIONS_REPORT_20261104.md), [số đo](../../evidence/ui20-20261104T074824Z/metrics.json), [checkpoint và tiến độ](../../evidence/ui20-20261104T074824Z/result.json), [soát nội dung](../../evidence/ui20-20261104T074824Z/manual-review.md). Giữ các phép đo lịch sử phía dưới theo cấu hình riêng, không gộp vào mẫu mới.

## Bổ sung Groq fallback và kiểm tra demo — 23/10

[Báo cáo đầy đủ](GROQ_FALLBACK_REPORT_20261023.md), [kết quả thô/checkpoint](../../evidence/groq-fallback-20261023/trials.json), [ảnh quota mới](../../evidence/groq-fallback-20261023/gemini-quota-20261023.png).

| Cấu hình/lượt | n và kết quả | Thời gian HTTP | Lỗi/giới hạn |
| --- | --- | ---: | --- |
| Groq smoke, primary outage giả lập | 1 lượt, 2/2 câu qua Groq thật | 2,26 s | Không chứng minh thời gian đề 20 câu |
| Groq byte-budget baseline | 1 job 20 câu bị hủy có chủ đích; giữ 10 câu | Hủy sau 517,70 s; terminal theo DB 525,59 s | Không loại baseline khỏi báo cáo; request đang bay có thể chưa có trong checkpoint |
| Groq tokenizer tối ưu | 1 job SUCCEEDED 20/20 | 247,91 s | 14 generation HTTP 200, 2 lỗi schema đã sửa, 21.415 total usage token |
| Gemini primary thật, Groq bật nhưng không cần dùng | 1 job SUCCEEDED 20/20 | 27,57 s | 4 generation HTTP 200, 0 repair, 139.557 total usage token |

Mỗi cấu hình chỉ n=1; không trình p50/p90/p95 như nghiệm thu. Thời gian gồm retrieval, pacing/retry và polling 3 s. Trạng thái lỗi Gemini trong lượt Groq được chèn trong QA, không phải cố dùng hết quota ngày; API Groq và embedding là thật/cache. Bộ test bổ sung fallback không gọi provider thật.

Groq đủ số lượng, nguồn đúng chuỗi/vùng, nhưng soát xét 20 câu phát hiện lệch ngữ cảnh môn học, suy diễn đáp án, Bloom sai và mã evidence lọt vào stem. Không công bố Groq tốt hơn Gemini hoặc đủ chất lượng dùng ngay. Chi tiết [quan sát thủ công](../../evidence/groq-fallback-20261023/manual-observations.json). Các bài thử trước bên dưới được giữ nguyên theo phiên bản.

Chưa đạt nghiệm thu benchmark toàn hệ thống. Bài thử mới nhất trên OS.pdf 185 trang đã index thành công và sinh đủ 20 câu trong cả ba job, nhưng p95 quan sát 42,82 giây vượt mục tiêu 30 giây. Soát xét mẫu còn phát hiện nguồn không hỗ trợ nội dung và nhãn Bloom chưa phù hợp. Dữ liệu bài thử cũ được giữ riêng ở các mục dưới; không gộp hai cấu hình.

## Bài thử bổ sung OS.pdf 185 trang — 23/10

[Báo cáo đầy đủ](OS_PDF_TEST_REPORT_20261023.md), [kết quả thô](../../evidence/os-pdf-20261023/generation-results.json), [telemetry generation](../../evidence/os-pdf-20261023/generation-provider.jsonl).

| Phép đo | Cỡ mẫu/kết quả | p50 | p90 | p95 | Lỗi và kết luận |
| --- | --- | ---: | ---: | ---: | --- |
| Index baseline | 1 PDF 185 trang; ERROR sau 45,80 s | — | — | — | 1 HTTP 429/45 embedContent; không hoàn thành |
| Index sau sửa batching/checkpoint/pacing | 1 PDF, 4.907.306 byte, 180 chunk; READY sau 442,51 s | — | — | — | 0 HTTP lỗi/23 batchEmbedContents; chưa phải bài 50 trang NFR1.1 |
| Sinh 20 câu từ OS.pdf READY | 3 job SUCCEEDED; 34,14/43,79/27,63 s | 34,14 s | 41,86 s | 42,82 s | 0/3 terminal lỗi; 1/13 generateContent HTTP 429, retry thành công; chưa đạt NFR1.2 |

Phân vị nội suy tuyến tính, n=3 chưa đủ 30 job theo SRS. Generation gồm retrieval, thời gian chờ/retry và polling. 429 thật là quota input token theo phút, có `RetryInfo` 15 s; không phải bằng chứng hết quota ngày. Giai đoạn generation còn có 20 HTTP batch embedding đều thành công: tổng 33 HTTP provider/1 lỗi (3,03%), khác tỷ lệ HTTP generation 1/13 (7,69%) và tỷ lệ lỗi job 0/3. Cache được giữ giữa các job, không gọi đây là ba phép đo cold-start.

Máy, model/adapter như bảng môi trường dưới. QA dùng backend 8001, frontend 3000, DB QA riêng; không thay `.env` production. Tất cả 105 nguồn khớp chuỗi và mask loại mục lục/câu hỏi ôn tập; mỗi đề có nguồn cả 7 chương, nhưng vẫn có lỗi ngữ nghĩa/Bloom theo [quan sát thủ công](../../evidence/os-pdf-20261023/manual-observations.json). PDF lỗi font đã được sửa và kiểm tra lại; 63/63 test, build frontend thành công. Không coi HTTP 200 hoặc REVIEWED trong bài QA là nghiệm thu nội dung.

## Môi trường và cách đo

| Mục | Giá trị |
| --- | --- |
| Ngày | 22–23/10/2026, Asia/Saigon |
| Máy | Windows 11 Home Single Language; AMD Ryzen 5 5600H; RAM 23,4 GiB; Radeon RX 5500M và AMD Radeon Graphics |
| Backend/frontend | Python 3.13.15; một FastAPI backend; PostgreSQL 18; ChromaDB 1.5.9; Next.js 16.4.2 |
| Generation / embedding | `gemini-3.5-flash-lite` / `gemini-embedding-001`, 768 chiều |
| SDK/adapter | REST qua `httpx` 0.28.1. Có cài `google-genai` 2.32.0, không dùng nó để thực hiện request hiện tại |
| Free Tier | Chủ dự án xác nhận không bật Billing; không tự chuyển API trả phí |
| Tải đo | Một client tuần tự, database và tài khoản QA riêng; không thử nhiều người đồng thời |
| Nguồn mới 23/10 | Học liệu tổng hợp 12.279 byte, 6 chunk, gồm kiến thức về phần mềm; không dùng ngân hàng câu hỏi |
| Thời gian generation | Từ trước POST tới polling thấy terminal, gồm chờ/retry; polling 3 s; giữ cả mẫu lỗi |
| Phân vị | Nội suy tuyến tính trên toàn bộ mẫu của từng cấu hình; n=3 chưa đủ kết luận theo SRS §9.7 |

[Ảnh quota ngày 22/10](../../evidence/gemini-free-tier-quota-2026-10-22.png): generation 15 RPM/250K TPM/500 RPD; Gemini Embedding 1 100 RPM/30K TPM/1K RPD. Đây là cấu hình project tại thời điểm chụp. Bài OS.pdf đã quan sát 429 thật ở embedding và generation theo phút nhưng chưa xác định chính xác mọi ngưỡng hoặc thử cạn quota ngày. Không áp quota của Gemini 3.8 Flash cho model đang dùng.

## Số liệu hiệu năng đã đo

| Yêu cầu | Ngày, cỡ mẫu và dữ liệu | p50 | p90 | p95 | Lỗi | Kết luận |
| --- | --- | ---: | ---: | ---: | --- | --- |
| NFR1.1 index 50 trang < 60 s | Chưa chạy bài đo 50 trang | — | — | — | — | Chưa kiểm chứng |
| NFR1.2 20 câu < 30 s, lịch sử | 22/10, n=1, tài liệu một chunk | 15,13 s | 15,13 s | 15,13 s | 1/1 PARTIAL_FAILED, chỉ 1/20 câu | Không đạt đầu ra; n=1 không đủ kết luận p95 |
| NFR1.2 v1 | 23/10, n=3, học liệu 6 chunk | 40,21 s | 42,38 s | 42,65 s | 3/3 partial; 18/18/19 câu | Không đạt |
| NFR1.2 v2 | 23/10, n=3, cùng học liệu | 33,68 s | 34,04 s | 34,08 s | 0/3 lỗi job; mỗi job 20 câu | Không đạt ngưỡng thời gian |
| NFR1.2 v3, bản cuối | 23/10, n=3, cùng học liệu | 33,79 s | 33,83 s | 33,83 s | 0/3 lỗi job; có một lượt repair schema thành công | Không đạt ngưỡng thời gian; chưa đủ 30 job |
| NFR1.3 retrieval < 2 s | 22/10, n=30, cùng tài liệu một chunk | 1.692,65 ms | 1.786,03 ms | 1.829,73 ms | 0/30 | Đạt trên mẫu hẹp; chưa đo lại đa chương sau sửa |
| NFR1.4 CRUD < 500 ms | 22/10, n=30, GET documents tuần tự | 50,90 ms | 61,50 ms | 126,09 ms | 0/30 | Đạt cho endpoint/tải đo này |

Retrieval ngày 22/10 có 2 query/lượt, 1 candidate/lượt; p95 embedding query xấp xỉ 1.761,2 ms. Lần upload học liệu QA 6 chunk ngày 23/10 quan sát READY sau khoảng 6,17 s; đây không phải phép đo tài liệu 50 trang.

Hai lượt diagnostic gọi trực tiếp pipeline ngày 23/10 cũng được giữ: baseline 2/20 trong 26,52 s và v1 trên nguồn cũ 15/20 trong 88,22 s. Chúng không được trộn với thời gian HTTP để tính p95.

## Số lượng và chất lượng bản cuối

Ba job đều có 20 câu, 5 câu mỗi loại và phân bố năng lực 8/8/4. Tổng 73 nguồn trích dẫn của 60 câu khớp nguyên văn với các chunk tương ứng. Các giá trị này xác minh cấu trúc, số lượng và vị trí nguồn, chưa xác minh nguồn hỗ trợ đáp án.

Kiểm tra thủ công bởi agent trên đề QA cuối phát hiện câu 16/20 chọn nguồn không hỗ trợ nội dung, câu 10/19 có nhãn Bloom đáng nghi. [Bằng chứng quan sát](../../evidence/generation-reliability-20261023/manual-observations.json). Chưa có rubric giảng viên hoặc gold labels; NFR2.1–NFR2.6 chưa được nghiệm thu. Không chuyển tỷ lệ khớp chuỗi thành tỷ lệ đáp án đúng hoặc Bloom đúng.

## Bằng chứng và khả năng tái chạy

- [Kết quả v1](../../evidence/generation-reliability-20261023/rich-v1-3.json), [v2](../../evidence/generation-reliability-20261023/rich-v2-3.json), [v3](../../evidence/generation-reliability-20261023/rich-v3-3.json).
- [JUnit 51 test](../../evidence/generation-reliability-20261023/pytest-51.xml), [UI Edge](../../evidence/generation-reliability-20261023/browser-v3.json).
- [Số đo CRUD 22/10](../../evidence/phase7-crud-30.json), [retrieval 22/10](../../evidence/phase7-retrieval-30.json), [job 20 câu 22/10](../../evidence/phase7-generation-20q-1.json).
- [Báo cáo trước cập nhật](../../evidence/generation-reliability-20261023/benchmark-before-20261023.md) được giữ nguyên.
- [`scripts/benchmark_nfr.py`](../../../scripts/benchmark_nfr.py) đo index/generation/retrieval/CRUD và không ghi đè file kết quả đã tồn tại. Dùng học liệu READY mới, một key khác cho mỗi job; giữ mẫu lỗi và partial. Cần ít nhất 30 job đa dạng để đánh giá SRS §9.7.

Chưa kết luận toàn PHASE 7 đạt. Các mốc còn mở: PDF 50 trang, ít nhất 30 job đa dạng, nội dung và Bloom được giảng viên chấm, context precision/recall có nhãn chuẩn.

## Quan sát phiên Kiro 20 MCQ ngày 28/10/2026

Một job trên học liệu 230 chunk yêu cầu 20 MCQ, profile THEORY, phân bố năng lực 40/40/20. Tại mốc quan sát khoảng 33 phút sau khi tạo, checkpoint ghi 16/20 câu hợp lệ, 4 câu thất bại, 22 lượt provider, 6 batch và 6 lượt sửa. Cả 22 sự kiện provider đã lưu đều là 9Router/Kiro HTTP 200, tổng `total_tokens` được ghi là 181.142. Job vẫn `RUNNING` ở 95%; đây **không phải** một phép đo thời gian hoàn thành. Sau khi tiến trình backend dừng và yêu cầu hủy đã được lưu, bước khôi phục đánh dấu job `CANCELLED`, giữ 16 câu đã lưu. Không dùng khoảng thời gian database còn hiển thị `RUNNING` sau khi tiến trình dừng để tính thời gian model.

Kiểm thử giả lập sau sửa: 20 slot đều hợp lệ cần 5 request Kiro với batch 4, so với 10 request với batch 2 trước sửa. Bộ 10 kiểm thử đơn vị riêng cho tuyến provider đạt; kiểm thử này không đo chất lượng, latency hoặc quota của model thật. Chưa chạy job 20 câu mới sau sửa. NFR1.2 vẫn **chưa đạt**; cần đo lại end-to-end và chấm thủ công câu hỏi, đáp án, nguồn, Bloom.

### Đo bổ sung khi 9Router mở lại

Ngày 28/10, chạy hai lượt trực tiếp cùng 4 slot MCQ trên bốn chunk (8–11) của học liệu Pháp Luật Đại Cương, profile THEORY, phân bố hai câu Trung bình, một Khá, một Giỏi. Chỉ bật Kiro `kr/claude-sonnet-4.5` trong tiến trình đo, không fallback Gemini/Groq; không tạo job hoặc đề trong database. Đây là phép thử nhỏ trên một chủ đề, không phải benchmark 20 câu end-to-end.

| Lượt | Thời gian tổng | Request Kiro | Token ghi nhận | Câu qua validator | Lỗi chính |
| --- | ---: | ---: | ---: | ---: | --- |
| Trước tinh chỉnh chất lượng | 53,18 s | 2 HTTP 200 | 18.308 | 3/4 | Evaluate thiếu tiêu chí ra quyết định ở cả hai lần thử |
| Sau tinh chỉnh chất lượng | 51,62 s | 2 HTTP 200 | 18.461 | 3/4 | Câu Khá lần đầu lặp đáp án trong stem; lần sửa thiếu độ phủ nguồn |
| Sau khi thêm feedback cho lượt sửa | 34,96 s | 1 HTTP 200 | 11.081 | 4/4 | Không có lượt sửa; feedback chưa được kích hoạt trong ca này |

Quan sát thủ công: câu Remember hỏi khái niệm nhà nước có đáp án được nguồn hỗ trợ. Câu gắn Understand ở lượt hai chủ yếu hỏi nhắc lại nguyên văn đặc điểm nên nhãn Bloom còn đáng nghi. Câu Analyze lượt một đưa gần hết nội dung đáp án vào stem; đã thêm kiểm tra từ vựng để loại kiểu câu này. Câu Evaluate lượt hai và ba có tiêu chí và hai phương án, nhưng tình huống vẫn thiên về chọn phương án lặp luận điểm nguồn, cần giảng viên thẩm định. Lượt ba tạo đủ 4/4 nhờ một response không cần sửa; không thể quy cải thiện này cho feedback sửa lỗi vì nó không chạy, và ba mẫu là quá ít để kết luận độ ổn định. **Không kết luận chất lượng đạt** từ số câu hợp lệ về cấu trúc. Mục tiêu sinh 20 câu dưới 30 giây chưa đạt trên bằng chứng hiện có; ngay cả lượt 4 câu nhanh nhất cũng mất 34,96 giây.

<!-- latency-20261209 -->
## Đo tốc độ APIVN ngày 09/12/2026

**Phạm vi:** tối ưu backend sinh đề; phép đo qua API HTTP và worker/database/provider thật, không phải lượt E2E giao diện. Cùng hai học liệu Chương 14 và Chương 15 của Triết học; các lượt 5 câu và 10 câu hỗn hợp giữ MCQ, THEORY và phân bố 45% Trung bình / 40% Khá / 15% Giỏi. Các đề QA giữ DRAFT.

Model `deepseek-v4.1-flash` qua APIVN, HTTP client `httpx 0.28.1`, Python `3.13.15`. Máy Windows, AMD Ryzen 5 5600H, 6 nhân/12 luồng, RAM hệ điều hành nhận 23,4 GiB; FastAPI/uvicorn 1 worker và frontend Next.js cùng máy. Ngân sách ứng dụng 4 RPM / 30.000 TPM giữ nguyên; đây không phải xác nhận quota tài khoản APIVN. Bản cuối có concurrency 2 (cấu hình 1–3), nhóm câu cơ bản tối đa 4, Khá tối đa 2, Giỏi tối đa 1; timeout tổng mỗi request 100 giây, tuyến sinh tối đa 2 lần thử.

| Phép đo | Kết quả tự động | Thời gian | Lượt provider ghi nhận | Đánh giá |
| --- | --- | ---: | ---: | --- |
| Trước sửa, 5 câu | PARTIAL_FAILED 4/5 | 1241.97 s | 32 | Còn thiếu 1 câu Khá |
| Thử song song đầu tiên, 5 câu | SUCCEEDED 5/5 | 105,14 s | 6 | **Không đạt sử dụng:** 4 câu tiếng Anh; không lấy làm mốc chất lượng |
| Sau kiểm tra tiếng Việt, 5 câu | SUCCEEDED 5/5 | 261.85 s | 9 | Tiếng Việt; 7/7 trích dẫn khớp; Bloom Khá còn cần soát |
| Lượt 10 câu bị dừng để sửa tiếp | CANCELLED, giữ 6/10 | Yêu cầu hủy ở 572.75 s | Ít nhất 15 | Có request đang chạy chưa ghi checkpoint; thời gian khôi phục sau khi tắt BE không phải latency model |
| Sau bỏ frame/chia nhóm, 10 câu | PARTIAL_FAILED 8/10 | 976.15 s | 39 | Chưa đạt: còn thiếu câu và thời gian dài |
| Bản giới hạn nhóm nhỏ, chẩn đoán 4 câu Khá | CANCELLED 1/4 | 395.05 s | 18 | Ma trận khác; không dùng thay bằng chứng đề hỗn hợp |
| Đối chứng 10 câu cơ bản (100% Trung bình) | SUCCEEDED 10/10 | 381.73 s | 20 | Ma trận khác; không dùng thay bằng chứng đề hỗn hợp |

Lượt 5 câu tiếng Việt nhanh hơn mốc trước sửa khoảng 78.9% và giảm 32 xuống 9 lượt gọi. Đây là so sánh các lượt độc lập với model có biến thiên, không chứng minh quan hệ nhân quả riêng của một thay đổi hoặc độ ổn định. Mỗi cấu hình chỉ có một mẫu hoàn tất; **chưa đủ mẫu để kết luận p50/p90/p95 đại diện, tỷ lệ thành công ổn định hoặc mọi đề 15–20 câu sẽ hoàn tất nhanh**.

Lượt 10 câu hỗn hợp ghi nhận 0 lỗi HTTP khác 200 và 3 lượt không có HTTP response trong 39 sự kiện (7.7% theo các sự kiện đã lưu); số thiếu câu là 2/10. Không ghi nhận HTTP 429 trong các sự kiện này. Đây là lỗi request quan sát, không phải tỷ lệ lỗi học thuật.

Đã code: xử lý song song tối đa hai nhóm với generator riêng; ghép/lưu có thứ tự và kiểm tra trùng; gom theo mức năng lực và giảm nhóm câu khó; làm rõ tình huống mới, nguyên tắc và kết luận cần suy ra; thử lại đúng các verdict lỗi định dạng; bỏ metadata khung vận dụng và kiểm tra mọi citation của câu Khá thuộc đúng gói nguồn được gửi; chỉ sinh hai phương án thay thế khi còn một slot; chặn câu tiếng Anh rõ ràng trước review; bổ sung kiểm tra tham chiếu đoạn trích không in trên đề; timeout tổng và số lần thử có giới hạn. Giữ kiểm chứng độc lập đáp án/Bloom/lời giải, offsets nguồn và kiểm tra owner.

Đã test offline: **344 passed, 24 subtests passed**, 30,68 giây, dùng khóa giả và `--noconftest`; phạm vi file/lệnh trong [bằng chứng test](../../evidence/latency-20261209/offline-verification.json). Đây là bộ hồi quy chọn lọc; không tuyên bố đã chạy lại toàn bộ integration suite có fixture dọn database. Các ca riêng kiểm tra giới hạn song song, thứ tự lưu, peer thành công khi peer lỗi, hủy, retry verdict sai, timeout, nguồn ngoài packet, thiếu frame nhưng vẫn phải qua blind/claim review và lỗi ngôn ngữ.

Đánh giá thủ công sơ bộ: lượt 5 câu tiếng Việt có hai câu Apply gần dạng nhắc lại luận điểm; câu Evaluate có tiêu chí nhưng đáp án đúng dài nổi bật. Trong 5 câu đầu của lượt 10 câu cuối, một câu hỏi “vì sao” có đáp án gần lặp lại kết luận; một lời giải suy ra nguyên nhân từ nguồn ngắn, và có câu dùng cách dẫn “theo quan điểm được nêu”. **Chưa có giảng viên chấm học thuật; trạng thái SUCCEEDED chỉ là đạt bộ kiểm tra tự động, không bảo đảm mọi câu hợp lý hoặc đúng Bloom.** Không tự duyệt hay xuất các đề QA.

Giới hạn nhóm 4/2/1 và hướng dẫn tách nguyên tắc–tình huống–kết luận chỉ được áp dụng từ lượt 4 câu Khá và đối chứng 10 câu cơ bản. Chưa đo lại ma trận 10 câu hỗn hợp sau bổ sung này; không dùng đối chứng cơ bản thay cho bằng chứng đó.

Đề đối chứng có 10/10 trích dẫn khớp nguyên văn, đủ bốn lựa chọn/một khóa mỗi câu, đúng owner, chỉ dùng hai tài liệu đã chọn và giữ DRAFT. Soát tay vẫn thấy câu 4 nêu tên Anhxtanh rồi hỏi lý thuyết gắn với ai; câu 9 không xác định rõ quan niệm được nhắc đến. Vì vậy đối chứng **đạt số lượng tự động nhưng chưa đạt chất lượng học thuật để dùng ngay**. [Bằng chứng soát đề](../../evidence/latency-20261209/control-quality-audit.json).

Chưa benchmark lại 15/20 câu bằng model thật trên bản cuối. Chưa đạt nghiệm thu hiệu năng/chất lượng toàn hệ thống; không tuyên bố đồ án hoàn thiện dựa trên lượt đo này. Không đo chi phí/số dư tài khoản APIVN từ dashboard và không suy ra giá tiền từ usage thiếu ở request timeout.

Bằng chứng: [d2a7d87e-526e-4866-9ffc-3d7782b449d8](../../evidence/latency-20261209/d2a7d87e-526e-4866-9ffc-3d7782b449d8.json), [d8acdf50-351d-48e3-95bd-e8791beb6b26](../../evidence/latency-20261209/d8acdf50-351d-48e3-95bd-e8791beb6b26.json), [lượt 10 câu bản cuối](../../evidence/latency-20261209/13547232-b90d-4741-842c-451a6f50d792.json), [mốc trước sửa](../../evidence/latency-20261209/baseline-52680f93.json), [lượt đầu chưa đạt ngôn ngữ](../../evidence/latency-20261209/290c9ccd-a49d-4fd9-8f9b-cd5e85203c27.json), [5 câu tiếng Việt](../../evidence/latency-20261209/d80c24b7-ac5d-43ee-8185-7d68a702bf00.json), [snapshot lượt đã hủy](../../evidence/latency-20261209/7a9537e1-129f-4b6a-8ba7-7720e98f401a-stopped-snapshot.json).
<!-- /latency-20261209 -->

<!-- latency-20261210 -->
## Tối ưu APIVN ngày 10/12/2026

Phạm vi là backend qua HTTP API, worker/database/provider thật; không phải E2E giao diện trong phiên này. Giữ MCQ, THEORY và ma trận 40% Trung bình / 40% Khá / 20% Giỏi. Tất cả đề QA giữ DRAFT. Các số đo cũ phía trên là lịch sử của các phiên bản khác.

Môi trường: 10/12/2026, Asia/Saigon; Windows 11 build 10.0.26300, AMD Ryzen 5 5600H (6 nhân/12 luồng), RAM 23,4 GiB; Python 3.13.15; REST `httpx 0.28.1`. APIVN `deepseek-v4.1-flash` sinh và kiểm chứng, Gemini `gemini-embedding-001` cho embedding; uvicorn 1 worker, frontend cùng máy. Ngân sách ứng dụng vẫn **4 RPM / 30.000 TPM**; không xác nhận đây là quota thật của tài khoản, không đổi model hoặc gói thanh toán. Nhóm tối đa 4 câu cơ bản / 2 Khá / 1 Giỏi, timeout tổng 100 s/request, tối đa 2 lần thử transport. Cấu hình local hiện dùng concurrency 3; mặc định trong code và `.env.example` vẫn 2 để các máy khác tự chọn 1–3 theo giới hạn provider.

| Lượt đo | Đầu ra tự động | Thời gian DB tạo → terminal | Sự kiện gọi APIVN | Timeout / HTTP 429 | Kết luận |
| --- | --- | ---: | ---: | --- | --- |
| Job người dùng `7ccabceb`, Chương 09 + 10, trước sửa bản nháp | PARTIAL_FAILED 4/5 | 634,629 s | 29 | 0 / 0 | Chưa đủ câu |
| QA `9179540c`, cùng nguồn/ma trận, bản sửa đầu | PARTIAL_FAILED 3/5 | 557,305 s | 29 | 2 / 0 | **Chưa đạt**; giảm thời gian nhưng ít câu hơn không phải thành công |
| QA `033f675c`, Bài giảng Pháp Luật Đại Cương, concurrency 2 | SUCCEEDED 5/5 | 446,542 s | 19 | 2 / 0 | Đủ số lượng; chưa đạt chất lượng thủ công |
| QA `a771c9a1`, cùng nguồn/ma trận/code, concurrency 3 | SUCCEEDED 5/5 | 272,849 s | 14 | 1 / 0 | Đủ số lượng, lượt này nhanh hơn; chưa đạt chất lượng thủ công |

Hai lượt Pháp luật có cùng nguồn, ma trận, kế hoạch nguồn ban đầu và SHA256 bốn file production. Lượt concurrency 3 giảm thời gian quan sát **38,90%**, số sự kiện gọi giảm **26,32%**. Tuy nhiên số timeout khác nhau và sửa bản nháp chỉ được kích hoạt ở lượt sau, nên không quy toàn bộ chênh lệch cho concurrency. Mỗi cấu hình chỉ **n=1**; chưa có p50/p90/p95 đại diện hoặc tỷ lệ thành công ổn định. Không gộp các corpus/cấu hình khác nhau để tính phân vị. Cache embedding được giữ giữa hai lượt Pháp luật. Chưa đo lại 10/15/20 câu trên bản cuối.

**Đánh đổi:** câu đầu được lưu sau 133,647 s ở concurrency 2 và 219,888 s ở concurrency 3. Worker chờ cả wave trước khi lưu; tổng thời gian giảm ở mẫu này nhưng thời gian thấy câu đầu tăng. Không gọi đây là cải thiện mọi khía cạnh trải nghiệm.

Các sự kiện APIVN gồm sinh câu và kiểm chứng (blind/claim); không phải tổng mọi HTTP Gemini embedding. Job `033f675c` có 17 phản hồi HTTP 200 và 2 timeout không có response (2/19 sự kiện, 10,53%); `a771c9a1` có 13 HTTP 200 và 1 timeout (1/14, 7,14%). Không ghi nhận HTTP 429; không suy ra tài khoản không có quota. Usage ở request timeout chưa biết, không tính tiền từ số token thiếu. `quota_wait_ms` và thời gian từng request có thể chồng lấp khi chạy song song, không cộng chúng để suy ra wall time.

Đã code/test: giữ tối đa hai bản nháp bị blind review loại trên mỗi slot trong checkpoint nội bộ; gửi bản nháp đã đối chiếu schema, slot, owner/source catalog và offsets để sửa một lần cho câu Khá thiếu Bloom trước khi quay về chọn nguồn mới. Chỉ tái sử dụng khi verdict trước xác nhận grounded/self-contained/citations-relevant; không đổi nhãn để bỏ gate. Payload bỏ lời giải cũ chưa được chấp nhận; nếu vượt budget thì bỏ phần bản nháp tùy chọn, giữ packet nguồn. Guard chỉ nhận diện hẹp nguồn nói về ý nghĩa lý thuyết; mệnh đề dấu phẩy không rõ vẫn được giữ đủ điều kiện. Không khẳng định guard loại hết các nguồn nghèo nội dung. Không thêm pha LLM hoặc vòng cứu. Trace ID vào telemetry; câu/bản nháp không được thêm vào schema API công khai.

Ở job `a771c9a1`, đúng một request slot 3 có repair_trace_id và câu sau sửa qua validator/được lưu; tổng 14 lượt đã bao gồm nó. Đây là bằng chứng wiring hoạt động, **không phải chứng minh đáp án sửa đúng học thuật**. Lượt Pháp luật concurrency 2 không kích hoạt cơ chế này. Bộ hồi quy chọn lọc cuối: **383 passed, 24 subtests passed trong 41,73 s**, khóa giả, `--noconftest`, không gọi model thật/không chạy fixture dọn database. Có kiểm thử nguồn ngoài catalog, packet budget, hủy trong lúc sửa, sửa tối đa một lần và fallback chọn nguồn khi vẫn hỏng. Không gọi đây là chạy lại toàn integration suite.

Audit nguồn Chương 09 + 10: toàn bộ 6 chunk tạo 104 catalog entries, chỉ 7 đủ điều kiện làm anchor, phần lớn là lịch sử/ý nghĩa của lý thuyết; chưa có bằng chứng nguồn này hỗ trợ đủ câu vận dụng đúng ma trận. Đây là quan sát corpus cụ thể, không phải kết luận mọi tài liệu ngắn đều không thể tạo câu.

**Soát thủ công và rủi ro còn mở:** cả hai đề Pháp luật có 9/9 trích dẫn khớp nguyên văn, đúng owner/tài liệu đã chọn, mỗi MCQ có 4 lựa chọn/một khóa, đủ ma trận 2/2/1. Các kiểm tra này không chứng minh tính đúng của suy luận. Ở lượt concurrency 2, câu 1 dẫn tới trích đoạn không in trên đề; câu 3 suy ra mất quyền lựa chọn từ điều khoản cố định mà thiếu dữ kiện quyết định. Ở lượt concurrency 3, câu 1–2 còn dẫn nguồn mơ hồ, câu 3 kết luận cả hợp đồng không phát sinh hiệu lực trong khi trích đoạn chỉ nói nguyên tắc không xâm phạm lợi ích, câu 5 lặp ví dụ và đưa định nghĩa/kết luận vào phần dẫn nên nhãn Evaluate đáng nghi. Cùng model sinh/chấm vẫn để lọt các lỗi này. Chưa có giảng viên chấm hoặc xác nhận pháp luật hiện hành; **chưa đạt chất lượng học thuật**, chưa duyệt/xuất đề QA.

Bằng chứng: [so sánh cùng nguồn](../../evidence/latency-20261210/comparison.json), [hồi quy cuối](../../evidence/latency-20261210/offline-verification.json), [audit nguồn nghèo](../../evidence/latency-20261210/sparse-corpus-audit.json), [mốc người dùng](../../evidence/latency-20261210/baseline-7ccabceb.json), [QA chưa đạt](../../evidence/latency-20261210/9179540c-f064-4a80-b41e-83ac64ad7f0e.json), [Pháp luật concurrency 2](../../evidence/latency-20261210/033f675c-216a-4111-ac13-0ad89baa55ae.json), [soát đề 2](../../evidence/latency-20261210/033f675c-216a-4111-ac13-0ad89baa55ae-quality.json), [Pháp luật concurrency 3](../../evidence/latency-20261210/a771c9a1-e327-47ab-927b-9d39eecfdd11.json), [soát đề 3](../../evidence/latency-20261210/a771c9a1-e327-47ab-927b-9d39eecfdd11-quality.json).
<!-- /latency-20261210 -->
