---
name: save-flow
description: Đọc một luồng nghiệp vụ trong mã từ giao diện đến cơ sở dữ liệu, đối chiếu bằng chứng rồi viết thành tài liệu Markdown. Dùng khi người dùng muốn tìm hiểu, ghi lại hoặc cập nhật một luồng, ví dụ "đọc luồng đăng nhập", "ghi lại flow nhập hàng".
---

# Ghi lại luồng nghiệp vụ

Skill phụ, dùng riêng khi cần hiểu hoặc ghi lại một luồng. Không sửa mã nguồn.

## Các bước

1. **Xác định phạm vi.** Nêu luồng bắt đầu và kết thúc ở đâu. Chỉ hỏi khi có nhiều luồng cùng tên.
2. **Tìm tài liệu cũ** trong thư mục tài liệu của dự án. Nếu đã có, cập nhật tệp đó và giữ phần người dùng tự viết.
3. **Lần theo mã.** Đi từ màn hình, lời gọi API, đường dẫn máy chủ, lớp xử lý, đến bảng dữ liệu. Mở từng tệp để kiểm tra. Ghi lại điều kiện rẽ nhánh, quyền truy cập và trường hợp lỗi.
4. **Tách điều chắc chắn và chưa chắc chắn.** Bước nào chưa thấy trong mã thì ghi vào mục "Chưa xác minh".
5. **Lưu** vào nơi người dùng chỉ định. Nếu không có, dùng `.scratch/flows/<tên-luồng>.md`.
6. **Báo lại** tóm tắt luồng, đường dẫn tệp và các điểm chưa xác minh.

## Mẫu nội dung

```markdown
# Luồng: <tên>
**Đối chiếu tại commit:** <mã commit của từng repo>

## Mục đích
## Các bước
Mỗi bước kèm `tệp:dòng`
## API và bảng dữ liệu
## Điều kiện và quyền
## Trường hợp lỗi
## Chưa xác minh
```

Không chép nguyên văn đoạn mã dài, bí mật hoặc dữ liệu khách hàng vào tài liệu.
