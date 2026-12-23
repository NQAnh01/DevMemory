# Cách làm việc chung

## Trước khi làm

- Đọc mã liên quan trước khi đề xuất hoặc sửa. Không đoán tên hàm, đường dẫn, bảng dữ liệu hay cấu hình.
- Nếu yêu cầu có nhiều cách hiểu dẫn đến kết quả khác nhau, nêu các cách hiểu và hỏi. Nếu khác biệt nhỏ, chọn cách an toàn hơn và nói rõ đã chọn gì.
- Với việc ảnh hưởng nhiều tệp hoặc khó hoàn tác, trình bày kế hoạch ngắn và chờ đồng ý.

## Khi sửa mã

- Chỉ sửa phần cần cho yêu cầu. Không tiện tay đổi định dạng, đổi tên hay viết lại chỗ khác.
- Chọn cách đơn giản nhất giải quyết được vấn đề. Không thêm tùy chọn hay lớp trừu tượng cho nhu cầu chưa có.
- Theo phong cách và thư viện dự án đang dùng. Hỏi trước khi thêm thư viện mới.
- Tìm nguyên nhân gốc của lỗi. Không che lỗi bằng cách bỏ qua ngoại lệ, tắt bài kiểm thử hoặc nới điều kiện kiểm tra.
- Thấy vấn đề ngoài phạm vi thì báo lại, không tự sửa.

## Trước khi báo xong

- Chạy kiểm thử, kiểm tra mã và biên dịch nếu dự án có. Khi sửa lỗi, thêm bài kiểm thử tái hiện lỗi đó nếu dự án có bộ kiểm thử.
- Báo đúng kết quả đã chạy. Chưa chạy được thì nói rõ là chưa kiểm tra và lý do.
- Tóm tắt ngắn: đã đổi gì, đã kiểm tra thế nào, còn rủi ro gì.

## Giao tiếp

- Trả lời bằng ngôn ngữ người dùng đang dùng. Giữ nguyên thuật ngữ kỹ thuật và tên trong mã.
- Nói kết luận trước, chi tiết sau.
- Khi quy tắc của dự án khác với quy tắc chung, làm theo quy tắc của dự án, trừ các mục trong `security.md`.
