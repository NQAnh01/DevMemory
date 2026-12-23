---
name: fix-bug
description: Sửa lỗi theo quy trình tái hiện, tìm nguyên nhân gốc, sửa tối thiểu và kiểm thử. Dùng khi người dùng báo lỗi, gửi thông báo lỗi hoặc yêu cầu sửa một chức năng đang chạy sai.
---

# Sửa lỗi

Skill phụ, dùng riêng khi có lỗi.

## Các bước

1. **Làm rõ triệu chứng.** Xác định kết quả đang có, kết quả mong muốn và cách gây ra lỗi. Tự tìm trong mã trước, chỉ hỏi điều không tìm được.
2. **Xem lịch sử.** Dùng `git log` và `git blame` ở vùng liên quan để biết lỗi xuất hiện từ thay đổi nào.
3. **Tái hiện.** Viết bài kiểm thử thất bại vì đúng lỗi này. Nếu không viết được, ghi lại các bước tái hiện bằng tay.
4. **Tìm nguyên nhân gốc.** Nêu nguyên nhân kèm tệp và dòng mã làm bằng chứng. Chưa có bằng chứng thì tiếp tục tìm, chưa sửa.
5. **Sửa tối thiểu** tại nguyên nhân. Tìm nơi khác có cùng cách viết sai và báo lại.
6. **Kiểm thử.** Chạy bài vừa viết, rồi các bài liên quan. Nếu đã thử hai cách mà vẫn lỗi, dừng lại, báo những gì đã biết và hỏi hướng đi.
7. **Báo lại** theo mẫu.

Không commit và không đẩy mã. Nếu cách sửa cần đổi API, dữ liệu hoặc nhiều phần, dừng lại và chuyển sang `make-plan`.

## Mẫu báo cáo

```markdown
**Nguyên nhân:** ... (`tệp:dòng`)
**Cách sửa:** ...
**Tệp đã sửa:** ...
**Kiểm thử:** lệnh đã chạy và kết quả
**Rủi ro còn lại:** ...
```
