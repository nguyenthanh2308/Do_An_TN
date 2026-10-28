# Kiểm thử thủ công qua giao diện

Dùng checklist này sau khi đã [chạy BE/FE và kiểm tra health](../../README.md).
Mục tiêu là ghi nhận hành vi trên bản đang chạy, không suy ra toàn bộ AC đã đạt.

## Chuẩn bị dữ liệu riêng

- Dùng tài khoản giảng viên test do admin cấp. Không sửa tài khoản đang dùng để demo.
- Chuẩn bị TXT ngắn nhưng trên 100 ký tự không trắng và có nội dung chuyên môn.
- Chuẩn bị PDF có lớp chữ, PDF scan không text, file sai định dạng và file trên 20 MiB.
- Kiểm tra quota trước khi chạy nhiều lượt. Upload/index và generation thật đều có thể tiêu thụ quota.
- Ghi ngày, model thực tế nếu xác minh được, trình duyệt, cấu hình đề, document/job/exam ID và thời gian chờ.
- Không chụp mật khẩu, Authorization header, localStorage, file `.env` hoặc API key.

## 1. Tài khoản và phân quyền

- [ ] Trang đăng nhập không có liên kết tự đăng ký.
- [ ] Admin thấy mục quản trị và cấp được một tài khoản giảng viên mới.
- [ ] Giảng viên đăng nhập lần đầu phải đổi mật khẩu, chưa truy cập được chức năng khác.
- [ ] Mật khẩu dưới 12 ký tự hoặc vượt 72 byte UTF-8 bị từ chối. Dùng ASCII 12–72 ký tự cho luồng thành công.
- [ ] Sau đổi mật khẩu, đăng nhập lại bằng mật khẩu mới. Mật khẩu cũ không đăng nhập được.
- [ ] Giảng viên không thấy mục quản trị. Đổi mật khẩu chủ động và đăng xuất hoạt động.
- [ ] Admin reset mật khẩu của tài khoản test; lần đăng nhập tiếp theo lại yêu cầu đổi mật khẩu.
- [ ] Hai giảng viên test không thấy học liệu hoặc đề của nhau.

Không coi việc ẩn menu là kiểm chứng bảo mật API. Ca gọi API sai owner cần kiểm thử riêng, không sửa ID hoặc xóa dữ liệu thật.

## 2. Upload và lập chỉ mục

- [ ] Upload TXT/DOCX/PDF hợp lệ được nhận; trạng thái chuyển từ PROCESSING sang READY.
- [ ] Dùng Làm mới để cập nhật danh sách; ghi thời gian chờ thực tế.
- [ ] Tài liệu ngắn vẫn được xử lý. Một chunk không phải lý do tự động từ chối tạo đề.
- [ ] PDF scan không text báo EXTRACTION_FAILED; hệ thống không tự OCR.
- [ ] File sai định dạng hoặc trên 20 MiB bị từ chối, không được báo upload thành công.
- [ ] Tài liệu lỗi có nút Thử lại. Không kỳ vọng retry sửa được PDF scan vẫn không có chữ.
- [ ] Chỉ xóa tài liệu test chưa được dùng bởi đề cần giữ. Ghi nhận nếu backend từ chối vì ràng buộc dữ liệu.

## 3. Cấu hình và theo dõi job

- [ ] Chỉ chọn được học liệu READY để sinh đề.
- [ ] Thử 5 câu, một hoặc nhiều dạng MCQ/TRUE_FALSE/ESSAY, tỷ lệ 40/40/20. UI không có điền khuyết; gửi `FILL_BLANK` trực tiếp qua API phải trả 422.
- [ ] Thử `BALANCED` với học liệu có quy tắc vận dụng và `THEORY` với học liệu lý thuyết; soát xét câu cơ bản, câu bậc cao, chứng cứ và dữ kiện tự đủ trên đề. Không đưa tệp câu hỏi mẫu vào học liệu nguồn.
- [ ] Số câu ngoài 1–50, không chọn dạng câu hoặc tổng tỷ lệ khác 100% không gửi được job hợp lệ.
- [ ] Job hiển thị trạng thái, phần trăm tiến độ và số câu hợp lệ/thất bại.
- [ ] Chờ đến SUCCEEDED/PARTIAL_FAILED/FAILED/CANCELLED rồi ghi lại kết quả; không chỉ ghi lượt thành công.
- [ ] Nếu có lỗi, ghi mã lỗi và thông báo đã che dữ liệu nhạy cảm.
- [ ] Thử hủy một job test. Ghi thời điểm nhấn và thời điểm CANCELLED; không kỳ vọng hủy request provider tức thì.
- [ ] Nếu job có đề được giữ lại, mở và kiểm tra số câu thực tế trong đề.

Không restart backend để thúc job đang chờ quota. Ca restart có kiểm soát chỉ chạy trên môi trường QA riêng.

## 4. Soát xét và xuất bản

- [ ] Đề mới có trạng thái DRAFT; hai nút tải PDF/DOCX bị khóa.
- [ ] Mỗi câu hiển thị dạng, Bloom, phần dẫn và đáp án/rubric tương ứng.
- [ ] MCQ có bốn lựa chọn, đúng một lựa chọn được đánh dấu đúng; giảng viên vẫn kiểm tra tính đúng đắn chuyên môn.
- [ ] Mở Xem chứng cứ nguồn. Đối chiếu quote và vị trí ký tự trong chunk; không nhầm offset chunk với số trang PDF.
- [ ] Đọc học liệu gốc để xác nhận nguồn thực sự hỗ trợ câu hỏi và đáp án. Khớp chuỗi không chứng minh đúng ngữ nghĩa.
- [ ] Đọc riêng bản đề như một thí sinh không có học liệu: không có “theo tài liệu/bài giảng”, mã chunk hoặc tham chiếu đến đoạn/hình/bảng ngoài đề; dữ kiện tình huống nằm ngay trong câu.
- [ ] Sửa stem của đề test rồi lưu; nội dung được giữ và đề ở DRAFT. Chứng cứ không tự sửa theo stem.
- [ ] Sau khi đã kiểm tra nội dung, xác nhận duyệt; đề chuyển REVIEWED.
- [ ] Tải PDF và DOCX. Mở file, kiểm tra tiếng Việt, số câu, thứ tự và bố cục.
- [ ] Bản xuất chỉ có đề thi, không có đáp án, rubric hoặc nguồn; không có nút tải file đáp án/JSON.
- [ ] Sửa stem sau REVIEWED: đề về DRAFT, nút tải lại bị khóa đến khi duyệt lại.
- [ ] Clone đề test tạo bản sao độc lập ở DRAFT. Chỉ xóa bản sao/test không cần giữ.

Nếu đang dùng đề do AI sinh chưa được thẩm định, giữ DRAFT. Chỉ duyệt mẫu QA khi đã kiểm tra và ghi rõ mục đích thử luồng xuất.

## 5. Các ca cần môi trường QA riêng

Không gây hỏng index hoặc tiêu cạn quota thật chỉ để thử nút trên giao diện.
Những ca sau cần fixture/injection hoặc bài kiểm thử có kiểm soát:

- Index thiếu/hỏng, không có context phù hợp, JSON sai và nguồn sai.
- Giả lập 429/quota ngày, lỗi provider, job sinh một phần và restart giữa batch.
- Gọi API sai owner, truy cập admin bằng token teacher, xuất DRAFT trực tiếp qua API.
- Gửi lại Idempotency-Key, sửa/duyệt với `expected_updated_at` cũ và kiểm tra xung đột.

Xem [kế hoạch phase 7](../planning/IMPLEMENTATION_PLAN.md), [báo cáo đồng bộ](../reports/REPORT_DONG_BO.md) và [evidence](../evidence/).
Kiểm thử tự động chỉ được chạy khi `TEST_DATABASE_URL` trỏ vào database test riêng; fixture có thao tác xóa dữ liệu test.

## Ghi nhận kết quả

Với mỗi mục, ghi `đạt`, `chưa đạt` hoặc `chưa thử`, kèm bước tái hiện và bằng chứng.
Ghi riêng kết quả giao diện, kết quả API, hiệu năng và đánh giá nội dung.
Không thay số đo cũ bằng một lần chạy nhanh hơn; lưu riêng theo ngày và cấu hình.
Không tuyên bố đạt benchmark hoặc nghiệm thu toàn bộ chỉ từ checklist test tay.
