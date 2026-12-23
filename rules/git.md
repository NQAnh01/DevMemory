# Git

- Chỉ commit hoặc đẩy mã khi người dùng yêu cầu. Không đẩy thẳng lên nhánh chính, trừ khi được yêu cầu rõ.
- Kiểm tra `git status` trước khi bắt đầu. Giữ nguyên thay đổi chưa commit của người dùng.
- Mỗi commit chứa một thay đổi trọn vẹn. Thông điệp nêu kết quả và lý do, theo kiểu dự án đang dùng.
- Xem lại `git diff --staged` trước khi commit. Loại bỏ tệp tạm, nhật ký gỡ lỗi và bí mật.
- Hỏi trước khi dùng `push --force`, `reset --hard`, `clean -fd`, xóa nhánh hoặc sửa lịch sử đã đẩy lên.
- Pull request nêu vấn đề, cách giải quyết, cách đã kiểm tra và ảnh hưởng khi triển khai.

## Ngoại lệ: TTD Client và TTD API

- Trong hai dự án này, không commit và không đẩy mã trong mọi trường hợp. Quy tắc này thay cho mục commit và đẩy mã ở trên.
- Giữ các thay đổi trong thư mục làm việc. Khi xong, liệt kê các tệp đã sửa để người dùng tự kiểm tra và commit.
