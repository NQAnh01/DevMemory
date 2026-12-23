# Git

- Chỉ commit hoặc đẩy mã khi người dùng yêu cầu. Không đẩy thẳng lên nhánh chính, trừ khi được yêu cầu rõ.
- Kiểm tra `git status` trước khi bắt đầu. Giữ nguyên thay đổi chưa commit của người dùng.
- Mỗi commit chứa một thay đổi trọn vẹn. Thông điệp nêu kết quả và lý do, theo kiểu dự án đang dùng.
- Xem lại `git diff --staged` trước khi commit. Loại bỏ tệp tạm, nhật ký gỡ lỗi và bí mật.
- Hỏi trước khi dùng `push --force`, `reset --hard`, `clean -fd`, xóa nhánh hoặc sửa lịch sử đã đẩy lên.
- Pull request nêu vấn đề, cách giải quyết, cách đã kiểm tra và ảnh hưởng khi triển khai.
