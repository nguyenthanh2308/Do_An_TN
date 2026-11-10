# Vì sao truy xuất rộng từ đầu nhưng vẫn chọn context theo token

Trang này giải thích quan hệ giữa chunking, truy xuất, Bloom và kiểm tra của giảng viên theo phương án đã được chốt triển khai; quy tắc cụ thể nằm ở [kiến trúc mục 4](../specifications/SYSTEM_ARCHITECTURE.md), [SRS mục 9](../specifications/SRS.md) và [bổ sung nhiều học liệu](../specifications/changes/MULTI_DOCUMENT_EXAMS_20261105.md).

## Truy xuất rộng giải quyết vấn đề gì?

Một đề thi thường trải trên nhiều chương hoặc nhiều file học liệu. Nếu chỉ lấy vài chunks gần một query duy nhất, mô hình có thể tạo nhiều câu quanh một đoạn và bỏ qua phần còn lại. Hệ thống lập chủ đề từ tên, chương/mục và đoạn đại diện của từng tài liệu đã chọn. Mỗi query chỉ tìm trong đúng owner/tài liệu đó trước khi hợp nhất. Mặc định thử nghiệm là tối đa 20 ứng viên mỗi query/tài liệu; tổng tập nhiều tài liệu có thể lớn hơn.

Các tập kết quả được hợp nhất theo `chunk_id`, giảm lặp do overlap, rồi xếp hạng theo cosine similarity cùng phân bổ chủ đề. Nếu Chroma trả distance `d`, similarity tương ứng là `1-d`. Điểm thấp là tín hiệu cần xem xét, không phải bằng chứng tài liệu không có kiến thức. Truy xuất rộng tăng cơ hội tìm căn cứ nhưng không bảo đảm bao phủ mọi khái niệm.

## Tại sao không gửi mọi ứng viên vào LLM?

Context window là hữu hạn. Prompt hệ thống, hướng dẫn loại câu, schema đầu ra, phần trả lời dự trữ và headroom đều dùng token. Gửi quá nhiều chunk có thể vượt giới hạn hoặc làm mờ căn cứ cho từng câu. Vì vậy truy xuất rộng ở **tầng ứng viên**, còn context cho mỗi nhóm câu được chọn theo ngân sách token và chủ đề. Không cố định sáu chunks, cũng không cắt lặng lẽ đoạn nguồn đã dùng làm bằng chứng.

Với nhiều tài liệu, một file dài không nên chiếm hết context chỉ vì có nhiều chunk. Bộ chọn giữ một chunk nguyên vẹn của mỗi nguồn rồi phân bổ lượt giữa tài liệu và chương. Nếu ngân sách không giữ được phần tối thiểu ấy, `MULTI_DOCUMENT_BUDGET_TOO_SMALL` làm rõ giới hạn thay vì bỏ một file âm thầm. Đây là cân bằng đầu vào; nó không bảo đảm mọi tài liệu đều xuất hiện trong câu hỏi cuối.

Mỗi file có chính sách vùng nguồn riêng. Phần ôn tập ở cuối một file không được che bài giảng của file khác có cùng offset hoặc số chương. Người dùng cho phép rõ ràng ngày 05/11/2026 việc xét đoạn kiến thức trần thuật trong “Gợi ý nghiên cứu”. Câu hỏi, phương án, khóa đáp án và câu trả lời/bài giải mẫu trong đó vẫn bị loại. Cho phép dùng đoạn kiến thức không xác nhận nó đã được giảng viên duyệt.

Planner dựa vào nội dung có thể làm căn cứ, không dùng số chunk như số lượng kiến thức hay trần câu hỏi. Mỗi citation hiển thị tên file từ dữ liệu nguồn để giảng viên biết câu đang dựa vào đâu. Phiên bản chính sách và vùng được phép giúp phân biệt lượt cũ loại toàn bộ phần ôn tập với lượt dùng ngoại lệ hẹp.

Mốc chunk khoảng 800 token và overlap khoảng 150 giúp giữ ý qua ranh giới đoạn. Tỷ lệ 3,5 ký tự/token chỉ là ước lượng chia sơ bộ. Trước request cần phép đếm tương thích model; nếu vượt giới hạn thì chia nhỏ hoặc tách lượt sinh. Không xác minh được giới hạn thì dừng với `TOKEN_BUDGET_UNVERIFIED`.

## Bloom dùng ở đâu?

Giảng viên chọn tỷ lệ ba mức `trung_binh`, `kha`, `gioi`. Hệ thống chia số câu theo phần dư lớn nhất, rồi đặt mục tiêu Bloom cho từng slot:

| Mức | Bloom được yêu cầu |
| --- | --- |
| `trung_binh` | Remember, Understand |
| `kha` | Apply, Analyze |
| `gioi` | Evaluate, Create |

Ví dụ 7 câu với tỷ lệ 40/40/20 thành 3/3/1. Đây là phân loại **câu hỏi dự kiến**, không phải đánh giá năng lực của từng sinh viên. Giảng viên vẫn cần xem câu thực tế có đúng bậc nhận thức hay không.

## Các lớp kiểm tra chặn được điều gì?

JSON schema và Pydantic loại cấu trúc sai. Kiểm tra `chunk_id` cùng `evidence_quote`/offset xác nhận đoạn nguồn được gửi và trích dẫn nguyên văn. So trùng phát hiện câu quá giống nhau trong cùng đề. Các lớp này giúp giữ truy vết và loại lỗi kỹ thuật.

Review bằng model đọc MCQ/TRUE_FALSE trong hội thoại mới, ẩn đáp án đề xuất và nhãn Bloom, rồi đánh giá độc lập câu trả lời và thao tác tư duy. Cùng một provider vẫn có thể lặp lại thiên kiến hoặc lỗi của lượt sinh. Vì vậy thêm review có thể loại lỗi nhưng không tạo ra phép chứng minh học thuật.

Chúng không chứng minh câu hỏi có thể trả lời đúng từ đoạn nguồn, đáp án chính xác hoặc mức Bloom phù hợp. Một quote có thể đúng từng ký tự nhưng mô hình suy luận sai. Vì vậy đề bắt đầu ở `DRAFT`; giảng viên kiểm tra chuyên môn rồi mới đặt `REVIEWED`. Sửa nội dung hoặc đáp án khiến việc duyệt cũ hết hiệu lực.

## Kết quả khi không đủ câu hợp lệ

Nếu chưa tìm được căn cứ phù hợp, hệ thống báo `CONTEXT_NOT_FOUND` để giảng viên xem chủ đề hoặc thử lại. Không kết luận học liệu thiếu kiến thức từ một lần tìm. Nếu có một phần câu qua hậu kiểm, job là `PARTIAL_FAILED` và giữ phần đó. Không tự lấy câu từ đề cũ, ngân hàng câu hỏi hoặc kiến thức ngoài học liệu để lấp chỗ trống.

Danh sách học liệu đã chọn và danh sách học liệu thực sự được trích dẫn trả lời hai câu hỏi khác nhau. Danh sách đầu cho biết phạm vi yêu cầu; danh sách sau cho biết câu nào đã có căn cứ được lưu. Giảng viên cần xem cả số câu thiếu, bao phủ nguồn và chất lượng nội dung trước khi dùng đề.

Xem [hướng dẫn kiểm chứng câu hỏi](../how-to/validate-generated-questions.md) cho trình tự thao tác và [hợp đồng câu hỏi](../reference/question-contract.md) cho trường dữ liệu.
