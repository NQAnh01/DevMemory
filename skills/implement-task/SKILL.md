---
name: implement-task
description: Viết mã cho đúng một task theo kế hoạch đã duyệt, giữ thay đổi trong phạm vi và không commit. Dùng khi người dùng nói "làm task 01", "code đi", "làm task tiếp theo".
---

# Viết mã cho một task

Bước 5 của quy trình.

## Các bước

1. **Chọn task.** Dùng task người dùng nêu. Nếu nói "tiếp theo", chọn task có số nhỏ nhất chưa làm và các task phụ thuộc đã xong. Nói tên task trước khi bắt đầu.
2. **Đọc** tệp task, `plan.md` và mã liên quan. Task nhỏ không có tệp thì dùng yêu cầu trong cuộc trò chuyện.
3. **Kiểm tra trạng thái ban đầu.** Chạy `git status` và ghi nhận thay đổi có sẵn của người dùng để không đụng vào.
4. **Viết mã** theo từng phần nhỏ, theo mẫu của dự án. Sau mỗi phần, chạy kiểm tra nhanh nhất hiện có như kiểm tra kiểu, lint hoặc biên dịch.
5. **Tự đọc lại** `git diff`. Bỏ mã thừa, nhật ký gỡ lỗi và thay đổi ngoài phạm vi.
6. **Cập nhật** trạng thái task thành "Chờ kiểm thử".
7. **Báo lại** các tệp đã sửa, rồi chuyển sang `test-task`. Không báo hoàn thành ở bước này.

## Giới hạn

- Mỗi lần chỉ làm một task. Không làm lấn sang task sau.
- Không commit và không đẩy mã.
- Khi thực tế khác kế hoạch: khác biệt nhỏ thì chọn cách an toàn và ghi vào mục "Ghi chú". Nếu phải đổi giải pháp, API, dữ liệu hoặc phạm vi, dừng lại và hỏi.
- Không tự chạy thay đổi cấu trúc dữ liệu trên cơ sở dữ liệu dùng chung. Tạo tệp và để người dùng quyết định.

Dựa trên `implement` của Matt Pocock (MIT).
