# Kiểm thử tạo đủ đề 10, 15 và 20 câu — 19/11/2026

**Lưu ý bằng chứng:** Script QA và log trong `Document/evidence/e2e-web-20261119/` chỉ lưu trên máy kiểm thử; thư mục evidence hiện được loại khỏi Git.

## Phạm vi và kết luận

Đã sửa luồng tạo bù và cách kiểm chứng để giảm loại nhầm các câu có tình huống mới nhưng quy tắc được trích dẫn từ học liệu. Không bỏ kiểm tra đáp án, Bloom hay vị trí trích dẫn. Các phép thử dưới đây dùng APIVN `deepseek-v4.1-flash`, một tài khoản giảng viên hiện có và học liệu đã lập chỉ mục. Đề thử chỉ lưu ở trạng thái **DRAFT**.

Ba phép thử thực tế đã lưu đủ 10/10, 15/15 và 20/20 câu. Đây là bằng chứng về khả năng **hoàn thành số lượng trong các lượt đã đo**, không phải cam kết mọi job về sau sẽ luôn đủ câu hoặc mọi câu đều đúng về học thuật.

## Thay đổi đã kiểm thử

- Bước kiểm tra claim cho phép kết hợp dữ kiện tình huống được in trong câu hỏi với quy tắc có trích dẫn. Không yêu cầu đoạn nguồn phải lặp lại tên người, số liệu hay sự kiện giả định.
- Giữ chế độ từ chối nếu câu trả lời hoặc lời giải thiếu quy tắc quyết định, mâu thuẫn nguồn, sai Bloom hoặc thiếu bằng chứng. Đã bỏ phương án tự động nhận lời giải mà kiểm chứng đánh dấu `NOT_ENOUGH_INFO`.
- Với APIVN, tăng tối đa vòng tạo bù cho đề từ 10 câu lên 7 và chỉ dừng cứu các vị trí khó sau 3 vòng không có tiến triển.
- Chặn ứng viên mức Bloom cao mà phần dẫn đã nêu chính loại vi phạm trong đáp án.

## Kết quả thực đo

| Cỡ đề | Học liệu | Job | Kết quả | Thời gian | Lượt provider | Token ghi nhận | Chờ quota | Trích dẫn đúng ký tự |
|---:|---|---|---:|---:|---:|---:|---:|---:|
| 10 | Hai giáo án LS&ĐL Tuần 9–10 | `7a3afe71-2601-41bd-821d-bf7f959f7066` | 10/10 | 274,1 s | 20 | 56.561 | 154,5 s | 14/14 |
| 15 | Bài giảng Pháp Luật Đại Cương | `d34f096b-bce7-4342-afea-0f0bed2dbe12` | 15/15 | 850,3 s | 51 HTTP 200 | 170.382 | 543,6 s | 24/24 |
| 20 | Bài giảng Pháp Luật Đại Cương | `613d6383-aa66-4b1a-a3f8-c4708cf0e8a3` | 20/20 | 1.072,1 s | 54 HTTP 200 | 192.117 | 728,5 s | 34/34 |

Lượt 10 câu dùng cùng luồng kiểm chứng nghiêm ngặt và không sử dụng lối nhận lời giải thiếu căn cứ. Hai lượt 15 và 20 câu chạy sau khi bỏ hoàn toàn lối đó, với bộ lọc câu lộ đáp án đã bật. Cả hai đề có 0 trích dẫn sang tài liệu khác và 0 phần dẫn trùng hệt. Đề 15 câu loại 7 ứng viên lộ đáp án; đề 20 câu loại 5. Thời gian chờ quota chiếm khoảng 64% và 68% thời gian của hai job, là rủi ro tốc độ chính khi trình diễn.

## Kiểm tra chất lượng thủ công và giới hạn

Không thể coi `SUCCEEDED` là bằng chứng đề đã chính xác hoàn toàn. Đề 20 câu vẫn có ít nhất hai câu cần giảng viên sửa hoặc loại:

1. **Câu 13:** Tình huống nêu hành vi ngày 01/3/2023, nhắc văn bản cũ vào ngày 15/6/2023 và văn bản mới ban hành ngày 01/8/2023. Đáp án khẳng định văn bản cũ có hiệu lực khi hành vi xảy ra, nhưng ngày bắt đầu hiệu lực chưa được nêu đủ rõ. Đây là suy luận thiếu tiền đề về thời gian.
2. **Câu 14:** Phần dẫn đã nói cả ba hành vi bị xử phạt vi phạm hành chính, trong khi đáp án lại yêu cầu kết luận cả ba là vi phạm hành chính. Mức `Apply` vì thế không thuyết phục, dù câu vượt bộ lọc hiện tại.

Các quy tắc hiện tại vẫn cần cải thiện khả năng phát hiện tiền đề thời gian thiếu và câu hỏi tiết lộ kết luận bằng cách diễn đạt khác. Chưa có bằng chứng thống kê để khẳng định tỷ lệ hoàn thành hay độ đúng trên mọi môn, tài liệu và ma trận Bloom. Giảng viên phải xem đáp án, lời giải và chứng cứ trước khi chuyển đề sang `REVIEWED`.

## Bằng chứng và cách tái lập

- Bộ test backend sau thay đổi: **467 passed, 1 skipped, 13 subtests passed** (`Document/evidence/e2e-web-20261119/pytest_final.log`).
- Script chạy tuần tự các cỡ đề: `Document/evidence/e2e-web-20261119/run_generation_ladder.py`.
- Log QA chỉ ghi trạng thái, mã job và số đo: `Document/evidence/e2e-web-20261119/ladder_final.log`.
- Exam DRAFT của lượt 15: `ae7f045e-d50a-4b2f-ad5b-b842c8e9eddc`; lượt 20: `bb59645e-5a6b-4594-98d2-258d02c980ed`.

Khi thử bằng giao diện, cần khởi động lại backend để nạp mã mới. Không dùng đề DRAFT này như đề thi chính thức trước khi giảng viên sửa các câu nêu trên.
