# BỘ GIÁO DỤC VÀ ĐÀO TẠO - TRƯỜNG ĐẠI HỌC QUY NHƠN
## KHOA CÔNG NGHỆ THÔNG TIN - BỘ MÔN KỸ THUẬT PHẦN MỀM

# ĐẶC TẢ YÊU CẦU PHẦN MỀM (SOFTWARE REQUIREMENTS SPECIFICATION - v1.4)
## HỆ THỐNG SINH ĐỀ THI TỰ ĐỘNG VÀ CÂU TRẢ LỜI SỬ DỤNG RAG VÀ LARGE LANGUAGE MODELS

> Bổ sung triển khai 23/10/2026 theo yêu cầu mới của chủ dự án: đọc cùng [addendum generation dự phòng Groq Free Plan](changes/CHANGE_REQUEST_GROQ_FALLBACK_20261023.md). Addendum mở rộng quy tắc Gemini-only cho generation; không cho phép API trả phí, đổi embedding hoặc thay mục tiêu NFR. Nội dung baseline v1.4 bên dưới và bản Word chưa gộp thay đổi; không coi đây là GVHD đã phê duyệt lại.

> Yêu cầu mới ngày 26/10/2026: đọc cùng [bổ sung đề thi không sử dụng tài liệu](changes/CLOSED_BOOK_EXAM_20261026.md). Câu hỏi vẫn sinh mới từ học liệu nhưng bản đề phải tự đủ dữ kiện; nguồn chỉ phục vụ soát xét nội bộ. Bản Word baseline chưa gộp thay đổi này.

| Thông tin | Chi tiết |
| --- | --- |
| Sinh viên thực hiện | Nguyễn Minh Thành (Chuyên ngành: Kỹ thuật phần mềm) |
| Giảng viên hướng dẫn | ThS. Phạm Trần Thiện |
| Đơn vị đào tạo | Khoa Công nghệ Thông tin - Trường Đại học Quy Nhơn |
| Phiên bản đặc tả | v1.4 — Đặc tả đồng bộ với kiến trúc v1.3 ngày 16/10/2026 |
| Ngày hiệu chỉnh | 22/10/2026 |
| Trạng thái | Đã được giảng viên hướng dẫn chốt để triển khai; chưa triển khai/kiểm thử hoàn tất |
| Đối tượng trọng tâm | Giảng viên đại học/cao đẳng trong công tác soạn đề thi học phần; đa cấp học là hướng phát triển tương lai |


# 1. GIỚI THIỆU


## 1.1. Mục đích và trạng thái

Tài liệu đặc tả yêu cầu cho hệ thống hỗ trợ giảng viên sinh câu hỏi và đáp án từ học liệu. Bản v1.4 tham chiếu đề cương của Nguyễn Minh Thành và thống nhất với phương án kiến trúc v1.3 ngày 16/10/2026, đã được giảng viên hướng dẫn chốt để triển khai. Tài liệu xác lập các yêu cầu chính thức cho quá trình triển khai, nhưng chưa khẳng định hệ thống đã hoàn tất lập trình hay các chỉ tiêu thử nghiệm đã đạt thực tế. Những thông số thử nghiệm và mục tiêu đo lường được đánh dấu rõ; không suy diễn chất lượng AI chỉ từ việc JSON/trích dẫn hợp lệ.

## 1.2. Phạm vi sản phẩm

    Hệ thống là một ứng dụng web-based hoàn chỉnh hỗ trợ giảng viên tải lên tài liệu học liệu môn học (giáo trình, đề cương chi tiết học phần, slide bài giảng dạng .pdf, .docx, .txt). Hệ thống tự động bóc tách văn bản, chia chunks theo mục tiêu khoảng 800 token, overlap khoảng 150 token, lập chỉ mục ngữ nghĩa vào ChromaDB và sử dụng RAG kết hợp Gemini Flash (Free Tier) để sinh bộ câu hỏi kiểm tra mới cùng đáp án chi tiết và bằng chứng trích dẫn nguyên văn (evidence_quote).

    Ranh giới khép kín nghiêm ngặt (Strict Negative Scope - Tuân thủ cam kết Đề cương):

- **REQ-SCP-01:** Câu hỏi phải được sinh mới từ ngữ cảnh được truy xuất thuộc học liệu do giảng viên tải lên; tuyệt đối không sử dụng, không truy xuất, không tích hợp và không tái sử dụng ngân hàng câu hỏi có sẵn hoặc kho đề thi bên ngoài.
- **REQ-SCP-02:** Hệ thống KHÔNG thực hiện chấm điểm tự động bài thi của sinh viên.
- **REQ-SCP-03:** Hệ thống KHÔNG thực hiện OCR cho tài liệu scan; nếu tài liệu không trích xuất được văn bản hữu ích (số ký tự < 100) sẽ đặt trạng thái EXTRACTION_FAILED và dừng lại an toàn.
- **REQ-SCP-04:** Hệ thống KHÔNG tích hợp hệ thống quản lý học tập LMS (Moodle, Canvas, Google Classroom).
- **REQ-SCP-05:** Hệ thống KHÔNG xử lý câu hỏi dựa vào hình ảnh, đồ thị hình học, sơ đồ mạch điện phức tạp.
- **REQ-SCP-06:** Hệ thống KHÔNG dùng bất kỳ AI API trả phí nào; chỉ dùng Gemini Developer API Free Tier trong giới hạn project thực tế; không tự chuyển sang trả phí.

## 1.3. Định nghĩa và Từ viết tắt

| Thuật ngữ | Giải thích kỹ thuật |
| --- | --- |
| RAG | Retrieval-Augmented Generation — Kỹ thuật kết hợp truy xuất tri thức cục bộ với năng lực sinh văn bản của LLM. |
| LLM | Large Language Model — Mô hình ngôn ngữ lớn (Gemini Flash Model). |
| Embedding | Vector số học mật độ cao (768 chiều) đại diện cho ngữ nghĩa của phân đoạn văn bản. |
| Chunk | Một phân đoạn văn bản được chia nhỏ có trượt cửa sổ (overlap) từ tài liệu gốc. |
| Vector Database | Cơ sở dữ liệu chuyên dụng lưu trữ và tìm kiếm vector theo độ tương đồng Cosine (ChromaDB Local). |
| SRS | Software Requirements Specification — Tài liệu đặc tả yêu cầu phần mềm. |
| UC | Use Case — Ca sử dụng của người dùng hoặc hệ thống. |
| 3 Mức năng lực | Nhãn mục tiêu câu hỏi: trung_binh=Remember/Understand; kha=Apply/Analyze; gioi=Evaluate/Create. Không phải phép đo năng lực thực tế của từng sinh viên. |
| Thang Bloom | Thang phân loại mức độ nhận thức cải tiến (Anderson & Krathwohl, 2001) gồm 6 bậc: Remember, Understand, Apply, Analyze, Evaluate, Create. |
| Traceability | Mỗi câu hỏi được chấp nhận liên kết đến chunk nguồn và evidence_quote qua question_sources; có nguồn không tự chứng minh đáp án đúng. |


# 2. MÔ TẢ TỔNG QUAN HỆ THỐNG


## 2.1. Bối cảnh sản phẩm

    Hệ thống được xây dựng như một ứng dụng web độc lập, giao tiếp với Gemini Developer API Free Tier để sinh văn bản và tạo embedding. Hệ thống thay thế công đoạn soạn đề thi thủ công vất vả bằng quy trình bán tự động: giảng viên cung cấp học liệu và cấu hình ma trận đề thi theo 3 mức năng lực Bloom, hệ thống sinh đề thi nháp bám sát ngữ cảnh tài liệu, giảng viên xem xét, chỉnh sửa và xuất bản file hoàn chỉnh.


## 2.2. Tổng quan chức năng

| Mã | Tên chức năng | Mô tả tóm tắt | Ưu tiên |
| --- | --- | --- | --- |
| F1 | Quản lý tài liệu học liệu | Upload file giáo trình PDF/DOCX/TXT (<= 20MB), bóc tách text thuần, kiểm tra SHA-256 chống trùng. | Cao |
| F2 | Xử lý & lập chỉ mục RAG | Chunking theo mục tiêu khoảng 800 token, overlap khoảng 150 token, sinh embedding 768-dim, lưu trữ kép PostgreSQL & ChromaDB. | Cao |
| F3 | Sinh đề thi theo năng lực | Chức năng trọng tâm. Truy xuất rộng theo chủ đề ngay đầu, gom câu theo năng lực, kiểm tra schema và nguồn. | Cao (Cốt lõi) |
| F4 | Sinh đáp án chi tiết & bằng chứng | Sinh đáp án đúng, phương án nhiễu, lời giải thích và bắt buộc gắn evidence_quote trích dẫn nguyên văn. | Cao |
| F5 | Quản lý và Xuất bản đề thi | Lưu trữ quan hệ, xem trước, chỉnh sửa câu hỏi/đáp án thủ công; xuất bản đề thi PDF/DOCX. | Trung bình |
| F6 | Tài khoản và phân quyền | Admin cấp tài khoản giảng viên; giảng viên không tự đăng ký. Đăng nhập JWT, đổi mật khẩu lần đầu, bcrypt và cô lập dữ liệu theo owner_id. | Trung bình |


## 2.3. Đối tượng và Đặc điểm người dùng

| Nhóm người dùng | Đặc điểm & Yêu cầu sư phạm | Chức năng chính |
| --- | --- | --- |
| Giảng viên (Teacher) | Người dùng chính, giảng dạy các học phần đại học/cao đẳng, cần công cụ soạn đề thi học phần nhanh chóng, chính xác theo chuẩn đầu ra môn học. | F1, F2 (tự động), F3, F4 (tự động), F5 |
| Quản trị viên (Admin) | Cấp và quản lý tài khoản giảng viên; giám sát tài nguyên trong phạm vi bộ môn/khoa. | Tạo/xem danh sách/đặt lại mật khẩu giảng viên qua màn quản trị; F6 và các quyền admin đã nêu |


## 2.4. Ràng buộc công nghệ và vận hành

- RAG bắt buộc: mọi ngữ cảnh dùng sinh câu hỏi phải thuộc học liệu do giảng viên chọn; không dùng ngân hàng câu hỏi, kho đề bên ngoài hay kiến thức nền làm căn cứ độc lập.
- Backend Python/FastAPI, frontend Next.js/TypeScript/Tailwind CSS, PostgreSQL 18 và ChromaDB PersistentClient. Bản demo triển khai một backend instance, Uvicorn workers=1; BackgroundTasks chạy trong backend, tối đa một job sinh đề RUNNING, trạng thái/checkpoint ở PostgreSQL.
- Gemini Developer API Free Tier cho generation/embedding; không fine-tune hoặc chạy LLM local. GEMINI_GENERATION_MODEL và GEMINI_EMBEDDING_MODEL là cấu hình phải kiểm tra khả dụng/quyền Free Tier bằng project thực tế; không gắn cứng model đời cũ. Embedding 768 chiều nếu model hỗ trợ; đổi model phải re-index vào collection phiên bản mới.
- UTF-8 xuyên suốt. Heuristic 1 token ~ 3,5 ký tự chỉ dùng cắt sơ bộ, không bảo đảm giới hạn token chính xác. Cần kiểm chứng số token trước request theo mục 9.3.
- Chi phí API bằng 0 chỉ trong điều kiện Free Tier được đáp ứng. Hết quota phải chờ hoặc báo lỗi, không tự nâng cấp trả phí. Quota là hạn mức project/model/API thực tế, không giả định 15 RPM cố định.

# 3. YÊU CẦU CHỨC NĂNG CHI TIẾT



## F1 — Quản lý học liệu

Giảng viên tải PDF/DOCX/TXT có văn bản đọc được, tối đa 20 MiB (20 * 1024 * 1024 bytes). API xác thực, kiểm tra tệp, lưu documents và trả 202 với document_id/status=PROCESSING; BackgroundTasks trích xuất và lập chỉ mục sau đó. Nội dung dưới 100 ký tự không trắng đặt EXTRACTION_FAILED; scan không OCR. Ngưỡng ký tự chỉ kiểm tra kỹ thuật, không kết luận mức kiến thức. Lỗi indexing/provider đặt ERROR và mã lỗi riêng.

Mỗi document có owner_id, content_sha256, metadata tệp và trạng thái. Checksum chống upload trùng trong phạm vi chủ sở hữu; không tiết lộ tài liệu người khác. Chỉ owner/admin được xem, sửa, xóa mềm hoặc thử indexing lại. Học liệu đã dẫn trong đề được giữ nguồn; cập nhật tạo document_id mới.

## F2 — Chia chunks và lập chỉ mục

Giữ bước chia chunks, embedding và lưu ChromaDB ở mọi tài liệu; tài liệu ngắn có thể chỉ có một chunk. Thực hiện REQ-RAG-01 và REQ-IDX-01; lưu đầy đủ vị trí để dẫn nguồn. Backend chỉ đặt READY khi đủ chunks/vector đúng model/dimension. Upsert vector theo chunk_id để retry không nhân bản. Lỗi hoặc restart để ERROR/PROCESS_INTERRUPTED và cho người dùng chủ động lập chỉ mục lại; không cam kết phục hồi tự động.

## F3 — Sinh đề theo năng lực

Đầu vào chuẩn: document_id READY thuộc quyền, question_count từ 1 đến 50, ability_distribution gồm trung_binh/kha/gioi với tổng 100, question_types không rỗng trong MCQ/TRUE_FALSE/FILL_BLANK/ESSAY và language vi/en. Backend validate trước khi tạo job QUEUED, trả 202 cùng job_id. Truy xuất rộng theo nhiều chủ đề ngay từ đầu theo REQ-RAG-03, không dùng điều kiện tối thiểu 3 chunks.

Phân số câu theo năng lực bằng phần dư lớn nhất (hòa ưu tiên trung_binh/kha/gioi); phân đều theo danh sách loại câu đã chọn và thứ tự gửi. Lưu kế hoạch từng slot trong request_config. Gom câu theo nhóm có yêu cầu; số calls phụ thuộc token và kết quả, không bắt buộc 3. Sau khi kiểm tra cấu trúc, nguồn và trùng lặp, lưu câu hợp lệ làm nháp; hoàn tất SUCCEEDED/PARTIAL_FAILED/FAILED theo số câu thực tế. Câu cũ chỉ dùng đối chiếu trùng nội bộ, không làm nguồn sinh mới.

## F4 — Đáp án và bằng chứng

MCQ có 4 phương án khác nhau, đúng một phương án đúng; TRUE_FALSE có một phát biểu và đáp án TRUE/FALSE; FILL_BLANK có một ___ và đáp án; ESSAY có đáp án mẫu cùng rubric ít nhất một tiêu chí. Mỗi câu có explanation và sources liên kết một hoặc nhiều chunks thực sự có trong context. Backend kiểm tra quote/offset, Pydantic và quy tắc từng loại theo REQ-GEN-01/02.

Không chấp nhận câu thiếu evidence hợp lệ. Khớp quote chỉ xác nhận vị trí nguồn, không chứng minh suy luận/đáp án đúng. Phần câu bị từ chối được ghi nhận; không tự bù bằng kiến thức ngoài học liệu. Giảng viên kiểm tra relevance, correctness và Bloom.

## F5 — Quản lý, duyệt và xuất đề

Câu hỏi được hệ thống chấp nhận phải đạt schema, bằng chứng nguyên văn và kiểm tra trùng lặp; đây chưa phải xác nhận đáp án đúng. Giảng viên kiểm tra câu hỏi có trả lời được từ nguồn, đáp án, phương án nhiễu và nhãn Bloom. Đề lưu ở review_status=DRAFT; xác nhận đã duyệt đặt REVIEWED. Sửa nội dung/đáp án/nhãn hoặc sao chép đề đưa về DRAFT. Chỉ xuất PDF/DOCX của **bản đề thi** sau REVIEWED; đáp án, lời giải và nguồn vẫn được sinh/lưu, chỉ hiển thị cho giảng viên qua giao diện và GET chi tiết, không xuất thành file đáp án riêng. Rubric tự luận là gợi ý cho giảng viên, không triển khai chấm điểm tự động.

Owner/admin xem, chỉnh sửa, sao chép, xóa đề; mọi thao tác phải kiểm tra quyền phía server. Bản sao giữ nguồn và đặt DRAFT. Chỉnh sửa dùng expected_updated_at để tránh ghi đè phiên bản mới hơn; xung đột trả 409. Đánh dấu REVIEWED yêu cầu xác nhận người dùng đã kiểm tra nội dung/nguồn ở đúng phiên bản hiện tại. Không sửa dữ liệu bằng AI trong bước export.

## F6 — Xác thực và Phân quyền

- **Actor:** Giảng viên, Quản trị viên.
- **Đầu vào:** Email/mật khẩu đăng nhập; admin nhập email, họ tên và mật khẩu tạm thời khi cấp hoặc đặt lại tài khoản giảng viên.
- **Quy trình:** Tạo admin đầu tiên bằng lệnh bootstrap chạy cục bộ một lần, không có tài khoản/mật khẩu mặc định. Admin đăng nhập và dùng màn quản trị để tạo, xem danh sách, đặt lại mật khẩu giảng viên. Giảng viên không tự đăng ký; khi nhận mật khẩu tạm thời phải đổi trước khi dùng F1–F5.
- **Đầu ra:** Login trả JWT (HS256, tối đa 24 giờ) và cờ `must_change_password`; chỉ admin được gọi API quản lý tài khoản. Đổi mật khẩu thành công yêu cầu đăng nhập lại.
- **Quy tắc nghiệp vụ:** Mật khẩu tạm thời/mới dài 12–72 byte UTF-8; backend chỉ lưu bcrypt hash, không trả mật khẩu trong response/log. Admin chuyển mật khẩu tạm thời cho giảng viên ngoài hệ thống. Sau cấp/đặt lại, `must_change_password=true`; trước khi đổi, token chỉ được dùng cho API đổi mật khẩu. Đổi/đặt lại tăng `credential_version`, khiến JWT cũ hết hiệu lực. Không có self-registration, gửi email tự động hoặc quản lý học sinh. Dữ liệu học liệu/đề thi vẫn theo owner_id.

# 4. CA SỬ DỤNG

| Mã | Ca sử dụng | Điều kiện và kết quả chính |
| --- | --- | --- |
| UC01 | Đăng nhập | Email/mật khẩu hợp lệ cấp JWT; sai trả 401, quá tần suất trả 429. |
| UC02 | Upload và indexing | Giảng viên đăng nhập, file hợp lệ; nhận document_id PROCESSING, theo dõi READY hoặc lỗi có mã và thao tác thử lại. |
| UC03 | Sinh đề theo năng lực | Tài liệu READY thuộc quyền, cấu hình hợp lệ; nhận job_id, truy xuất rộng từ đầu và theo dõi số câu/status. |
| UC04 | Sửa và duyệt đề | Owner/admin xem nguồn, sửa nội dung, xác nhận duyệt; sửa đưa về DRAFT, duyệt đúng phiên bản đặt REVIEWED. |
| UC05 | Export | Giảng viên duyệt đề; tải bản đề thi PDF/DOCX từ dữ liệu đã lưu. DRAFT bị từ chối; không có file đáp án riêng. |
| UC06 | Quản lý đề | Xem danh sách phân trang, tìm kiếm, sao chép DRAFT hoặc xóa đề thuộc quyền. |
| UC07 | Admin cấp tài khoản giảng viên | Admin đăng nhập, nhập email/họ tên/mật khẩu tạm thời; hệ thống tạo role=teacher, `must_change_password=true`. Email trùng trả 409; teacher gọi API trả 403. |
| UC08 | Đổi/đặt lại mật khẩu | Giảng viên đổi mật khẩu tạm thời trước khi dùng hệ thống; admin có thể đặt lại mật khẩu tạm thời. JWT cũ hết hiệu lực sau mỗi lần đổi/đặt lại. |

UC03 — Luồng chính: (1) giảng viên chọn học liệu, số câu/loại câu/tỷ lệ năng lực; (2) server validate và lưu job; (3) BackgroundTasks chờ quyền chạy một job; (4) truy xuất ứng viên rộng cho các chủ đề trong toàn tài liệu; (5) chọn context trong token budget, sinh và hậu kiểm từng batch; (6) lưu checkpoint/đề DRAFT; (7) UI polling trạng thái và hiển thị số câu hợp lệ; (8) giảng viên xem nguồn, sửa/duyệt và export.

UC03 — Ngoại lệ: context chưa phù hợp -> CONTEXT_NOT_FOUND, không kết luận tài liệu thiếu kiến thức; index hỏng -> INDEX_INCONSISTENT và đề nghị lập lại index; một phần câu hợp lệ -> PARTIAL_FAILED và giữ nháp; không có câu -> FAILED. Lỗi quota áp dụng REQ-JOB-03. Hủy/khởi động lại áp dụng REQ-JOB-05/06. Sai quyền trả 404; cấu hình sai trả 422 trước tạo job. Thử lại/sinh bổ sung do giảng viên chủ động tạo job mới cho slot thiếu, không tự tiếp tục sau restart.

# 5. YÊU CẦU PHI CHỨC NĂNG



## 5.1. Hiệu năng và phạm vi đo

| Mã | Mục tiêu thực nghiệm | Ranh giới đo |
| --- | --- | --- |
| NFR1.1 | Index 50 trang p95 < 60 giây | Từ lúc nhận tác vụ sau upload đến READY; ghi model/quota và thời gian chờ API. |
| NFR1.2 | Sinh 20 câu p95 < 30 giây | Từ POST được chấp nhận đến terminal, gồm chờ/quota/retry; báo success/partial/failure riêng. |
| NFR1.3 | Retrieval p95 < 2 giây | Toàn bộ retrieval cho đề; ghi số query/ứng viên và báo riêng embedding query. |
| NFR1.4 | CRUD p95 < 500 ms | API không gọi LLM/indexing/export; ghi cấu hình tải đo. |

Đây là mục tiêu cần đo trước khi GVHD chốt ngưỡng nghiệm thu, không là SLA của Free Tier. Dùng quy trình REQ-EVAL-01..04; không suy ra đạt 30 giây từ số calls.

## 5.2. Chất lượng nội dung và đánh giá

| Mã | Mục tiêu | Cách kiểm chứng |
| --- | --- | --- |
| NFR2.1 | Tỷ lệ câu có nội dung được nguồn hỗ trợ >= 95% | Giảng viên chấm theo rubric trên bộ mẫu; kiểm tra nguồn hợp lệ là điều kiện kỹ thuật cho mọi câu được lưu. |
| NFR2.2 | Câu hỏi liên quan chủ đề/học liệu >= 90% | Số câu được đánh giá liên quan chia tổng số câu được đánh giá; công bố số mẫu. |
| NFR2.3 | Context precision/recall mục tiêu 0,85 | Chỉ tính khi có nhãn đoạn liên quan tham chiếu; ghi định nghĩa, phiên bản công cụ và dữ liệu. Chưa có gold labels thì chỉ báo quan sát, chưa kết luận đạt. |
| NFR2.4 | Nhãn năng lực/Bloom phù hợp >= 85% | So với rubric giảng viên theo mục 9.2. |
| NFR2.5 | Không còn câu bị gắn cờ trùng chưa xử lý trước duyệt | So stem chuẩn hóa và embedding, ngưỡng cosine 0,85 là giá trị thử; loại/sinh lại hoặc giảng viên quyết định trước REVIEWED. |
| NFR2.6 | Đáp án đúng theo học liệu >= 95% | Giảng viên kiểm tra đáp án và giải thích; không đồng nhất tỷ lệ này với điểm RAGAS. |

Các tỷ lệ là mục tiêu, chưa phải kết quả. RAGAS được dùng bổ trợ; phải công bố cách ánh xạ bài toán sinh câu hỏi, judge model, prompt, phiên bản và mẫu số. Có evidence_quote hoặc JSON hợp lệ không đồng nghĩa faithfulness/correctness đạt 100%.

## 5.3. Triển khai demo, bảo mật và sử dụng

- NFR3: một backend instance, workers=1, tối đa một job generation RUNNING. Không cam kết 100 người đồng thời, 10.000 tài liệu hoặc 1 triệu vector trong nghiệm thu demo; các mốc này chuyển sang hướng mở rộng sau benchmark.
- NFR4: HTTPS khi triển khai truy cập mạng, JWT và kiểm tra owner_id, hash mật khẩu bcrypt. Rate limit user: auth 10/phút, upload 10/phút, generation 5/phút, API đọc 100/phút; 429 kèm Retry-After. Điều phối provider riêng theo quota thực tế. API key chỉ ở server; không trả stack trace/key/đường dẫn nội bộ.
- NFR5: UI desktop/tablet hiển thị validation từng trường, status/counts, nguồn trích dẫn và lỗi có hướng xử lý. Poll mỗi 3 giây khi đang mở trang, dừng ở terminal, tăng khoảng chờ khi 429. Hiển thị kết quả một phần để người dùng quyết định thử lại; không mô tả PROCESS_INTERRUPTED là mất toàn bộ câu đã lưu.

# 6. MÔ HÌNH DỮ LIỆU VÀ HỢP ĐỒNG GIAO TIẾP


## 6.1. Hai kho lưu trữ và liên kết nguồn

PostgreSQL 18 lưu users, documents, document_chunks, generation_jobs, exams, questions, answers và question_sources; ChromaDB lưu vector 768 chiều, ID vector là chuỗi UUID của document_chunks.id. PostgreSQL là nguồn nghiệp vụ chính, Chroma là index có thể dựng lại. Collection có manifest embedding_model/dimension/index_version; đổi model phải tạo index mới và re-embed.

Quan hệ: users 1-n documents/exams/jobs; documents 1-n chunks/jobs/exams; exams 1-n questions; questions 1-n answers; questions n-n chunks qua question_sources. owner_id/document_id phải nhất quán; không cho dẫn nguồn thuộc tài liệu khác. Chi tiết bảng tương ứng ở kiến trúc mục 3.1.

## 6.2. Ràng buộc chung

question_sources có khóa (question_id, chunk_id, evidence_start, evidence_end), khóa ngoại tới câu/chunk, CHECK offset hợp lệ và backend kiểm tra quote khớp nguồn. document_chunks có UNIQUE(document_id,chunk_index), UNIQUE(vector_id); metadata gồm chunk_id/document_id/owner_id và model/dimension. documents có checksum duy nhất trong phạm vi owner khi chưa xóa mềm. generation_jobs có UNIQUE(owner_id,idempotency_key), requested_count 1..50, counters không âm và không vượt số yêu cầu. questions có UNIQUE(exam_id,order_index); nhãn chuẩn theo 9.2.

Các trường bổ sung của generation_jobs: request_config JSONB bất biến, request_hash VARCHAR(64), checkpoint_json JSONB lưu batch/slot đã chấp nhận, cancel_requested_at TIMESTAMPTZ, next_retry_at TIMESTAMPTZ, repair_count INT DEFAULT 0. Trạng thái chỉ gồm QUEUED/RUNNING/SUCCEEDED/PARTIAL_FAILED/FAILED/CANCELLED; PROCESS_INTERRUPTED, CONTEXT_NOT_FOUND, INDEX_INCONSISTENT và FAILED_PROVIDER là error_code, không phải status. Không có các trường lease/heartbeat trong phương án BackgroundTasks một tiến trình. exams bổ sung review_status nhận DRAFT/REVIEWED và updated_at phục vụ kiểm tra xung đột phiên bản.

Nguồn đã dẫn không xóa cứng; sửa học liệu tạo document_id mới. Đặt tài liệu READY sau khi đối chiếu đủ vector/chunks. Upsert theo chunk_id để thử lại idempotent; index lỗi/thiếu báo INDEX_INCONSISTENT. Chỉ dùng tài liệu chưa xóa mềm cho job mới.

## 6.3. Request, response và schema

POST /api/v1/generation-jobs nhận Idempotency-Key (8–100 ký tự), body document_id UUID, question_count integer 1..50, ability_distribution gồm ba số nguyên 0..100 tổng 100, question_types danh sách không trùng/không rỗng trong MCQ/TRUE_FALSE/FILL_BLANK/ESSAY, language vi/en. Trả 202 với job_id/status/requested_count/request_id và Location. Cùng owner/key/payload trả cùng job (202 đang xử lý, 200 terminal); payload khác trả 409.

GET job trả status, progress_percent, valid_count, failed_count, error_code, error_message, next_retry_at và exam_id. Status terminal gồm SUCCEEDED/PARTIAL_FAILED/FAILED/CANCELLED. Lỗi xử lý sau 202 thể hiện trong polling HTTP 200. Lỗi HTTP có {code,message,request_id,details}. Không có quyền trả 404; token sai/thiếu trả 401; request sai 422; file quá lớn 413; sai định dạng 415; tài liệu chưa READY/xung đột trả 409; rate limit 429 có Retry-After.

Hợp đồng đầu ra batch là {questions:[...]}. Mỗi phần tử có question_type, ability_level, bloom_level, stem, options, answer_text, explanation, rubric, sources. sources có chunk_id, evidence_quote, evidence_start/end và ít nhất một phần tử; server cấp UUID câu hỏi, không nhận UUID câu do LLM tự tạo. Trường ngoài schema hoặc text sau strip rỗng bị từ chối. Schema JSON và quy tắc từng loại ở kiến trúc mục 6.3 là hợp đồng dùng chung, không có định nghĩa khác ở SRS.

Endpoint và status code thực hiện theo kiến trúc mục 6.1: login, upload/list/chunks/retry-index, create/get/cancel job, list/get/update/copy/delete/review/export exam. Danh sách phân trang page>=1, page_size mặc định 20 tối đa 100. PUT/review dùng expected_updated_at; xung đột trả 409. GET chi tiết trả JSON kèm review_status cho giảng viên; endpoint export chỉ nhận format=pdf/docx và yêu cầu REVIEWED.

Hợp đồng tài khoản: `POST /api/v1/admin/teachers` nhận `{email,full_name,temporary_password}` và trả 201 không có mật khẩu; `GET /api/v1/admin/teachers` trả danh sách phân trang; `POST /api/v1/admin/teachers/{id}/reset-password` nhận `{temporary_password}` và trả 200; cả ba chỉ admin gọi được (teacher nhận 403). `POST /api/v1/auth/change-password` nhận `{current_password,new_password}` và trả 200, yêu cầu đăng nhập lại. Login trả thêm `must_change_password`; khi cờ này true, API nghiệp vụ trả 403 `PASSWORD_CHANGE_REQUIRED`. Email trùng trả 409, mật khẩu sai hoặc không hợp lệ trả 401/422 tương ứng. Chi tiết trường và ràng buộc theo kiến trúc mục 6.1.

# 7. ĐẶC TẢ MÀN HÌNH GIAO DIỆN


| Mã màn hình | Tên màn hình | Mô tả tính năng giao diện | Ca sử dụng |
| --- | --- | --- | --- |
| SC01 | Màn hình Đăng nhập | Form nhập email và mật khẩu, xử lý xác thực và lưu JWT token. | UC01 |
| SC02 | Quản lý Tài liệu | Bảng danh sách học liệu giáo trình, nút Upload file (.pdf, .docx, .txt), hiển thị trạng thái indexing và nút lập chỉ mục lại khi ERROR. | UC02 |
| SC03 | Cấu hình Sinh đề thi | Chọn tài liệu nguồn, số câu hỏi (1..50), thanh trượt phân bổ 3 mức Bloom, chọn dạng câu hỏi. | UC03 |
| SC04 | Xem & Chỉnh sửa Đề thi | Hiển thị danh sách câu hỏi kèm nhãn năng lực, đáp án, lời giải thích, nguồn và trạng thái DRAFT/REVIEWED; nút xác nhận đã duyệt. | UC03, UC04 |
| SC05 | Danh sách Đề thi | Quản lý toàn bộ đề thi đã lưu: tìm kiếm, sao chép (clone), xem chi tiết, xóa đề thi. | UC06 |
| SC06 | Xuất bản Đề thi (Export) | Hộp thoại chọn PDF hoặc DOCX của bản đề thi; chỉ cho tải khi REVIEWED. Đáp án và nguồn chỉ hiện trong màn soát xét của giảng viên. | UC05 |
| SC07 | Quản trị tài khoản giảng viên | Chỉ admin xem danh sách, tạo tài khoản và đặt lại mật khẩu tạm thời; không có nút tự đăng ký. | UC07, UC08 |
| SC08 | Đổi mật khẩu lần đầu | Giảng viên nhập mật khẩu tạm thời và mật khẩu mới; trước khi hoàn tất không truy cập F1–F5. | UC08 |


# 8. MA TRẬN TRUY VẾT YÊU CẦU (TRACEABILITY MATRIX)

| Mã chức năng | Ca sử dụng liên quan | Yêu cầu phi chức năng (NFR) | Bảng CSDL liên quan | Mức ưu tiên |
| --- | --- | --- | --- | --- |
| F1 — Quản lý học liệu | UC02 | NFR1.1, NFR3, NFR4 | documents | Cao |
| F2 — Lập chỉ mục RAG | UC02 | NFR1.1, NFR3 | document_chunks, ChromaDB | Cao |
| F3 — Sinh đề thi theo năng lực | UC03 | NFR1.2, NFR1.3, NFR2.1, NFR2.4 | generation_jobs, exams, questions | Cao (Cốt lõi) |
| F4 — Sinh đáp án & bằng chứng | UC03 | NFR2.1, NFR2.2, NFR2.5, NFR2.6 | answers, question_sources | Cao |
| F5 — Quản lý & Export đề thi | UC04, UC05, UC06 | NFR1.4, NFR5 | exams, questions, answers | Trung bình |
| F6 — Tài khoản & phân quyền | UC01, UC07, UC08 | NFR4 | users | Trung bình |


# 9. QUY TẮC THỐNG NHẤT VÀ TIÊU CHÍ CHẤP NHẬN

## 9.1. Phạm vi

- REQ-SCP-01: chỉ sinh câu hỏi mới từ học liệu giảng viên chọn qua RAG; không dùng ngân hàng câu hỏi có sẵn hay đề cũ làm nguồn sinh.
- REQ-SCP-02: không chấm bài thi tự động.
- REQ-SCP-03: không OCR tài liệu scan; lỗi trích xuất là lỗi kỹ thuật, không đánh giá mức kiến thức.
- REQ-SCP-04: không tích hợp LMS.
- REQ-SCP-05: không xử lý câu dựa trên hình ảnh/đồ thị phức tạp.
- REQ-SCP-06: chỉ dùng Gemini Free Tier đủ điều kiện project; không tự chuyển trả phí/local. Tiểu học/THCS/THPT là future work.

## 9.2. Nhãn chuẩn và ánh xạ Bloom

| ability_level | Bloom được phép | Ý nghĩa mục tiêu câu hỏi |
| --- | --- | --- |
| trung_binh | Remember, Understand | Nhận biết/giải thích nội dung nguồn. |
| kha | Apply, Analyze | Vận dụng/phân tích có căn cứ trong học liệu. |
| gioi | Evaluate, Create | Đánh giá/tổng hợp/tình huống có căn cứ suy luận từ học liệu. |

Các nhãn là mục tiêu thiết kế, không tự chứng minh năng lực thực tế của người học. Medium/Good/Excellent chỉ là tên hiển thị tiếng Anh, không phải giá trị lưu/API.

## 9.3. REQ-RAG-01 đến REQ-RAG-07

Các bước 1 đến 7 dưới đây tương ứng lần lượt REQ-RAG-01..07 và được áp dụng thống nhất tại kiến trúc mục 4.2:

1. Luôn chia học liệu thành chunks theo ranh giới Đoạn -> Câu -> Từ; mục tiêu khoảng 800 token, overlap khoảng 150 token. Tài liệu ngắn hơn mục tiêu được giữ thành một chunk; không cắt vụn để đạt số lượng tối thiểu. Số token ước lượng phải có cờ token_count_is_estimate; trần token chỉ được xác nhận bằng phép đếm tương thích model.
2. Từ đầu mỗi job, lập kế hoạch chủ đề bằng tên tài liệu, chương/mục và nội dung nguồn được trích xuất. Nếu không có mục lục, chọn đoạn đại diện phân bố theo vị trí để lập kế hoạch; không khẳng định đã bao phủ toàn bộ kiến thức. Giảng viên có thể điều chỉnh chủ đề sau khi xem kết quả.
3. Truy xuất rộng ngay ở lượt đầu: tìm trên toàn bộ tập chunks thuộc tài liệu đã chọn theo nhiều query chủ đề. Không chỉ tìm ở vài chunks đầu hoặc đợi lần tìm hẹp thất bại. Mỗi query lấy tối đa RETRIEVAL_CANDIDATE_K ứng viên, mặc định thử nghiệm 20 và không vượt số chunks hiện có; cấu hình và kế hoạch thực tế phải được lưu để tái lập.
4. Tài liệu có số chunks <= RETRIEVAL_CANDIDATE_K: xét toàn bộ chunks làm ứng viên. Tài liệu dài: hợp nhất các kết quả từng query, loại trùng chunk_id và đoạn overlap, xếp hạng theo cosine similarity kết hợp phân bổ chủ đề. Nếu API Chroma trả distance d, similarity=1-d. Điểm similarity thấp tạo cảnh báo độ tin cậy; không tự kết luận tài liệu thiếu kiến thức chỉ vì điểm hoặc số chunks thấp.
5. Chọn các chunks làm context riêng cho từng nhóm câu hỏi trong ngân sách token; không cố định số context chunks là 6 và không gửi toàn bộ giáo trình vào một prompt. Ngân sách phải bao gồm system prompt, context, schema, token đầu ra dự trữ và headroom cấu hình. Khi quá giới hạn, chia lượt sinh hoặc giảm phần context trùng; không cắt mất nguồn âm thầm.
6. Mọi query đều lọc document_id và owner_id phía Chroma; chỉ dùng tài liệu READY, chưa xóa mềm. Câu hỏi chỉ được dẫn các chunk_id thực sự có trong context đã gửi. Một câu hỏi có thể dẫn nhiều chunks qua question_sources; lưu evidence_quote, evidence_start/end và vị trí trang/ký tự.
7. Nếu không có ngữ cảnh phù hợp để sinh câu có nguồn hợp lệ, phản hồi CONTEXT_NOT_FOUND với thông báo “Chưa tìm được ngữ cảnh phù hợp cho yêu cầu tạo câu hỏi này; vui lòng kiểm tra chủ đề hoặc thử lại”. Không kết luận học liệu thiếu kiến thức. Nếu có một phần câu hợp lệ, giữ phần đó và báo số câu còn thiếu; không bù từ nguồn bên ngoài. Nếu PostgreSQL có chunks nhưng index thiếu/hỏng, dùng INDEX_INCONSISTENT và yêu cầu lập chỉ mục lại, không báo CONTEXT_NOT_FOUND.

Giảng viên chịu trách nhiệm lựa chọn học liệu phù hợp và kiểm tra nội dung; hệ thống kiểm tra khả năng đọc/lập chỉ mục, tìm căn cứ và giữ truy vết. Không dùng điều kiện tối thiểu 3 chunks. Truy xuất rộng làm tăng tập ứng viên, không bảo đảm mọi câu AI sinh đều đúng hoặc mọi chủ đề đã được bao phủ.

REQ-IDX-01: mỗi chunk lưu chunk_id, document_id, chunk_index, content, token_count và token_count_is_estimate, page_start/end (có thể NULL với DOCX/TXT), char_start/end, content_sha256, vector_id, embedding_model/dimension và indexed_at. Offset Unicode đầu bao gồm/cuối không bao gồm, dựa trên chuỗi gốc lưu PostgreSQL. Kiểm chứng token tương thích model, tính countTokens vào quota áp dụng và cache theo model/checksum; vượt giới hạn thì chia nhỏ, không xác nhận được thì TOKEN_BUDGET_UNVERIFIED.

## 9.4. REQ-JOB-01 đến REQ-JOB-06

REQ-JOB-01: lưu job/checkpoint trong PostgreSQL; BackgroundTasks trong một instance, workers=1 và một job generation tại một thời điểm. REQ-JOB-02: trạng thái/counters theo số câu hợp lệ; không mất phần đã lưu khi một batch lỗi. REQ-JOB-03: rate limit/quota và retry có giới hạn. REQ-JOB-04: số lượt generation theo batch/token, không cố định 3. REQ-JOB-05: hủy có xác nhận và giữ nháp. REQ-JOB-06: xử lý restart và thử lại chủ động, không tự tiếp tục job cũ.

Quy tắc vận hành chi tiết dùng chung với kiến trúc mục 4.4:

API ghi generation_jobs vào PostgreSQL với trạng thái QUEUED trước khi trả HTTP 202. FastAPI.BackgroundTasks chạy tác vụ bất đồng bộ trong chính backend; triển khai demo dùng một instance, Uvicorn workers=1. Một semaphore cho phép tối đa một job sinh đề RUNNING; các job khác chờ trong bộ nhớ với trạng thái QUEUED. Một semaphore provider dùng chung cho generation/embedding giới hạn một lượt gọi provider tại một thời điểm. Đây là cơ chế demo trong một tiến trình, không phải hàng đợi bền vững hoặc cơ chế phục hồi tự động.

Sau mỗi batch, lưu kết quả hợp lệ và checkpoint vào PostgreSQL trong giao dịch ngắn; không giữ giao dịch mở trong lúc chờ Gemini. Khi khởi động lại backend, đối chiếu job QUEUED/RUNNING còn dang dở: nếu valid_count=requested_count và kết quả hợp lệ đã lưu đầy đủ thì hoàn tất SUCCEEDED; nếu 0 < valid_count < requested_count thì PARTIAL_FAILED; nếu valid_count=0 thì FAILED. Các job chưa đủ kết quả nhận error_code=PROCESS_INTERRUPTED. Không tự chạy lại job cũ; giảng viên chọn thử lại hoặc sinh bổ sung, tạo job mới cho các slot còn thiếu và giữ bản nháp đã có.

Tương tự, tài liệu PROCESSING bị gián đoạn được chuyển ERROR với PROCESS_INTERRUPTED, cho phép giảng viên bấm lập chỉ mục lại. Không cần worker riêng, Redis hoặc Celery trong phạm vi hiện tại. Không khai báo lease/heartbeat hoặc tự tiếp tục sau restart khi chưa triển khai cơ chế đó.

Không cố định quota là 15 RPM. Đọc và cấu hình hạn mức thực tế theo project/model/API trong AI Studio: RPM, TPM, RPD và các giới hạn liên quan; áp dụng cho lượt sinh, embedding, đếm token, retry và repair theo quota của từng API. Hạn mức user trong ứng dụng không thay quota provider. Đổi key cùng project không tạo quota mới.

Gom nhiều câu trong mỗi request theo nhóm năng lực có số câu > 0; không bắt buộc đúng 3 calls. Token budget, context theo chủ đề, sửa lỗi hoặc sinh bổ sung có thể làm tăng số lượt. Đây không phải Gemini Batch API. 429 ngắn hạn/5xx/lỗi mạng tạm thời: tối đa 3 retry sau lần gọi đầu, backoff 2/8/32 giây cộng jitter 0–1 giây; tôn trọng thời gian chờ dài hơn trong Retry-After/thông tin retry của provider. 401/403/model không tồn tại không retry tự động. Hết quota ngày: PROVIDER_QUOTA_EXHAUSTED, kết thúc job và cho thử lại khi quota phục hồi; không chuyển sang API trả phí/local. Tối đa một repair prompt cho batch sai cấu trúc, đếm riêng bằng repair_count.

Hủy QUEUED đặt CANCELLED; tác vụ khi được đánh thức phải đọc lại trạng thái và dừng. Hủy RUNNING ghi cancel_requested_at; không gọi thêm request và không ghi thêm kết quả của request đang bay sau khi thấy cờ hủy. Giữ các câu đã lưu như nháp. API không cam kết hủy được request đã đến Gemini. Khi backend khởi động lại, xử lý cờ hủy trước quy tắc PROCESS_INTERRUPTED và đặt CANCELLED.

Mỗi request mới có Idempotency-Key và request_hash; cùng owner/key/payload trả cùng job, khác payload trả 409. Idempotency ngăn job/kết quả nội bộ trùng, không bảo đảm Gemini chỉ thực hiện đúng một lần khi mạng mất response.

## 9.5. Gemini và bảo mật cấu hình

- REQ-GEM-01: GEMINI_API_KEY chỉ ở server/.env, không gửi frontend, không ghi log hoặc commit. Model ID ở GEMINI_GENERATION_MODEL/GEMINI_EMBEDDING_MODEL và được ghi trong manifest/báo cáo.
- REQ-GEM-02: chỉ dùng model thực tế khả dụng trong Free Tier. BE/FE được phát triển với model ID qua cấu hình và mock để kiểm thử nghiệp vụ. Khi tích hợp BE với Gemini, chạy smoke test tối thiểu cho generation, embedding 768 chiều và structured output; nếu sai phải dừng tích hợp chức năng liên quan. Sau khi BE/FE hoàn chỉnh, kiểm thử end-to-end và đo quota/giới hạn thực tế theo project/model/API. Ghi model ID, quyền Free Tier, tác vụ hỗ trợ và quota đã quan sát vào báo cáo; không suy rộng từ một request thử thành công.
- REQ-GEM-03: chỉ gửi text/context được chọn; không dùng Web Search hoặc File Search thay pipeline RAG tự xây. Đổi embedding model tạo collection mới và re-index.
- REQ-GEM-04: thông báo việc gửi học liệu đến dịch vụ AI; chỉ dùng học liệu có quyền, không upload dữ liệu cá nhân nhạy cảm. Không tự nâng cấp hoặc fallback trả phí/local khi lỗi quota.

## 9.6. Chấp nhận câu hỏi và duyệt đề

- REQ-GEN-01: validate schema batch và request theo mục 6.3; UUID được server cấp, không tin định danh do LLM sinh.
- REQ-GEN-02: quote khớp chunk trong context đã gửi; đúng cấu trúc từng loại câu. Không có nguồn hợp lệ thì không lưu như câu được chấp nhận.
- REQ-GEN-03: kiểm tra trùng stem/embedding trong cùng đề; tối đa một vòng sinh bổ sung khi còn quota, sau đó báo số thiếu. Ngưỡng 0,85 là tham số thử nghiệm cần đánh giá.
- REQ-GEN-04: Câu hỏi được hệ thống chấp nhận phải đạt schema, bằng chứng nguyên văn và kiểm tra trùng lặp; đây chưa phải xác nhận đáp án đúng. Giảng viên kiểm tra câu hỏi có trả lời được từ nguồn, đáp án, phương án nhiễu và nhãn Bloom. Đề lưu ở review_status=DRAFT; xác nhận đã duyệt đặt REVIEWED. Sửa nội dung/đáp án/nhãn hoặc sao chép đề đưa về DRAFT. PDF/DOCX chỉ là bản đề thi đã REVIEWED, không chứa đáp án/lời giải/rubric/nguồn; đáp án và nguồn vẫn xem được trong GET chi tiết cho giảng viên. Không xuất file đáp án hoặc JSON nháp ở bản hiện tại. Rubric tự luận là gợi ý cho giảng viên, không triển khai chấm điểm tự động.

## 9.7. Đánh giá và giới hạn demo

REQ-EVAL-01: đóng băng bộ học liệu/requests, rubric và gold labels trước báo cáo chất lượng. REQ-EVAL-02: giảng viên đánh giá nội dung/Bloom; ghi người đánh giá, mẫu số và cách xử lý bất đồng nếu có nhiều người. REQ-EVAL-03: đo hiệu năng đầy đủ và công bố cấu hình. REQ-EVAL-04: liên kết mỗi yêu cầu với UC/API/bảng/test và bằng chứng pass/fail; chưa thử phải ghi chưa thử, không tự đánh dấu đạt.

Các mốc 50 trang lập chỉ mục p95 < 60 giây, 20 câu p95 < 30 giây, retrieval p95 < 2 giây và API CRUD p95 < 500 ms là mục tiêu thực nghiệm, chưa phải kết quả đạt được hoặc SLA của Free Tier. Đo generation từ lúc POST được chấp nhận đến trạng thái terminal, gồm chờ job, quota và retry; retrieval đo toàn bộ bước thu thập/xếp hạng context cho một đề và báo riêng thời gian embedding query. Nếu báo p95 chỉ trên job thành công, phải ghi rõ mẫu số và báo đầy đủ tỷ lệ lỗi/partial cùng số câu hợp lệ.

Thử tối thiểu 30 job với học liệu/môn học, số câu, tỷ lệ năng lực, loại câu, model IDs, cấu hình retrieval/token, quota, máy chủ, số người dùng và thời điểm đo đã ghi nhận. Không loại job chậm/lỗi khỏi báo cáo. Nếu không đạt, trình kết quả và giới hạn tài nguyên để GVHD chốt ngưỡng phù hợp; không coi giảm số calls là bằng chứng đạt thời gian.

Kiểm thử bắt buộc: học liệu một chunk; tài liệu nhiều chương; query nhiều chủ đề; index thiếu/hỏng; scan không text; vượt context; 429/quota ngày; lỗi JSON; evidence đúng chuỗi nhưng đáp án sai; hủy; restart backend; sai owner; nguồn bị xóa mềm; idempotency và sinh một phần. Đánh giá nội dung bằng rubric của giảng viên, báo riêng chỉ số RAGAS và tỷ lệ đánh giá thủ công. Các mốc 100 người đồng thời, 10.000 tài liệu, 1 triệu vector thuộc hướng mở rộng, không là điều kiện nghiệm thu cấu hình demo một tiến trình.

## 9.8. Lịch sử và trạng thái

v1.4 ngày 16/10/2026 thống nhất với kiến trúc v1.3: giữ chunking/truy vết, truy xuất rộng ngay đầu, tác vụ nền đơn giản, model/quota cấu hình, duyệt DRAFT/REVIEWED và hợp đồng dữ liệu chung. Các bản trước được giữ để đối chiếu. Đặc tả yêu cầu đã được giảng viên hướng dẫn chốt để triển khai; chưa có kết quả benchmark thực tế hoặc kiểm thử hoàn tất hệ thống.

Cập nhật ngày 22/10/2026: file xuất chính thức chỉ là đề thi PDF/DOCX; đáp án vẫn được sinh, lưu và xem khi giảng viên soát xét. Kiểm thử tích hợp đầy đủ model/quota Free Tier thực hiện sau khi có BE/FE; smoke test kết nối/schema/dimension vẫn thực hiện lúc nối BE với Gemini. Admin cấp và đặt lại tài khoản giảng viên qua màn quản trị; không mở đăng ký công khai.

