---
name: fix-bug
description: Sửa lỗi theo quy trình tra lỗi cũ, tái hiện, tìm nguyên nhân gốc, sửa tối thiểu, kiểm thử rồi ghi lại vào DevMemory. Dùng khi người dùng báo lỗi, gửi thông báo lỗi hoặc yêu cầu sửa một chức năng chạy sai.
---

# Sửa lỗi

## Các bước

1. **Làm rõ triệu chứng.** Xác định kết quả đang có, kết quả mong muốn và cách gây ra lỗi. Tự tìm trong mã trước, chỉ hỏi điều không tìm được.
2. **Tra lỗi cũ.** Gọi `memory_get_project`, rồi `memory_check_regression` với `files` hoặc từ khóa ngắn. Bỏ qua nếu hook đã cung cấp đủ. Đối chiếu ghi chú với mã hiện tại.
3. **Tái hiện.** Viết bài kiểm thử thất bại vì đúng lỗi này. Nếu không viết được, ghi lại các bước tái hiện thủ công.
4. **Tìm nguyên nhân gốc.** Nêu nguyên nhân kèm tệp và dòng mã làm bằng chứng. Chưa có bằng chứng thì tiếp tục tìm, chưa sửa.
5. **Sửa tối thiểu.** Sửa tại nguyên nhân. Tìm nơi khác dùng cùng cách viết sai và báo lại.
6. **Kiểm thử.** Chạy bài kiểm thử vừa viết, rồi các bài liên quan. Nếu đã thử hai cách mà vẫn lỗi, dừng lại, báo những gì đã biết và hỏi hướng đi.
7. **Ghi vào DevMemory.** Theo mục dưới đây.
8. **Báo lại.** Nguyên nhân, tệp đã sửa, lệnh kiểm thử kèm kết quả và rủi ro còn lại.

Không commit hoặc đẩy mã trong skill này. Theo quy tắc Git của dự án.

## Ghi vào DevMemory

- **Đã có ghi chú lỗi đang mở:** đọc `hash` bằng `memory_get`.
- **Chưa có:** dùng `memory_save` với `kind="bug"`, `status="open"`. Mô tả triệu chứng, cách tái hiện và các tệp liên quan.
- **Kiểm thử đã thành công:** gọi `memory_resolve_bug` với `hash` hiện tại, `cause`, `fix` và `tests`. Trong `tests`, ghi lệnh đã chạy và kết quả thật.
- **Chưa chạy được kiểm thử:** giữ trạng thái `open` và nói rõ lý do.
- **Lỗi cũ tái phát:** tạo ghi chú mới có dẫn `key` cũ. Không sửa ghi chú đã `fixed`.

Lỗi đơn giản như sai chính tả hoặc sai định dạng thì không cần ghi. Nếu DevMemory không kết nối được, vẫn sửa lỗi bình thường và nói rõ là chưa ghi.
