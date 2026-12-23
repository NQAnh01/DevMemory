---
name: save-flow
description: Đọc một luồng nghiệp vụ trong mã nguồn từ giao diện đến cơ sở dữ liệu, đối chiếu bằng chứng rồi lưu bản nháp vào DevMemory. Dùng khi người dùng muốn tìm hiểu, ghi lại hoặc cập nhật một luồng, ví dụ "đọc luồng đăng nhập", "lưu flow nhập hàng".
---

# Lưu luồng nghiệp vụ

Skill này chỉ đọc mã và lưu ghi chú. Không sửa mã nguồn.

## Các bước

1. **Xác định phạm vi.** Nêu luồng bắt đầu và kết thúc ở đâu. Chỉ hỏi khi có nhiều luồng cùng tên.
2. **Tra ghi chú cũ.** Gọi `memory_get_project`, rồi `memory_get_context` với từ khóa ngắn. Nếu chưa thấy, gọi `memory_search` với `kind="flow"`. Có ghi chú cũ thì đọc bằng `memory_get` và giữ lại `hash`.
3. **Lần theo mã.** Đi từ màn hình, lời gọi API, đường dẫn máy chủ, lớp xử lý, đến bảng dữ liệu. Mở từng tệp để kiểm tra. Ghi lại điều kiện rẽ nhánh, quyền truy cập và trường hợp lỗi.
4. **Tách điều chắc chắn và chưa chắc chắn.** Bước nào chưa thấy trong mã thì ghi vào mục "Chưa xác minh".
5. **Lưu.** Gọi `memory_save` theo mẫu dưới đây. Khi cập nhật, truyền `hash` vào `expected_hash`, giữ nguyên `key` và phần chỉnh tay. Nếu báo xung đột, đọc lại rồi đối chiếu.
6. **Báo lại.** Tóm tắt luồng, `key` đã lưu và các điểm chưa xác minh.

## Trường của ghi chú

| Trường | Giá trị |
|---|---|
| `kind` | `flow` |
| `status` | `draft`. Nếu ghi chú cũ là `verified`, không tự sửa. Báo phần khác biệt để quản trị viên quyết định |
| `module` | Mã module từ `memory_get_project`, hoặc `shared` |
| `key` | Chữ thường không dấu, có tiền tố module, ví dụ `api-login` |
| `files` | Tối đa 48 đường dẫn tương đối đã mở, có tiền tố module |
| `revision` | Mã commit đã đọc. Nếu luồng nằm trong nhiều repo, ghi từng mã trong `evidence` |
| `evidence` | Tên hàm, đường dẫn API và tệp đã đối chiếu |
| `feature_codes` | Chỉ dùng mã đã có trong `shared-feature-taxonomy`. Không chắc thì bỏ trống |

## Mẫu nội dung

```markdown
## Mục đích
## Các bước
## API và bảng dữ liệu
## Điều kiện và quyền
## Trường hợp lỗi
## Chưa xác minh
```

Không chép nguyên văn mã nguồn, bí mật hoặc dữ liệu khách hàng vào ghi chú.

## Khi không có DevMemory

Nếu công cụ không kết nối được hoặc không có quyền ghi, trình bày luồng theo mẫu trên trong câu trả lời và nói rõ là chưa lưu.
