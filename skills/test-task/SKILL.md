---
name: test-task
description: Kiểm thử một task vừa viết xong bằng cách đối chiếu từng tiêu chí hoàn thành, viết bài kiểm thử cần thiết, chạy và báo kết quả thật. Dùng sau implement-task, hoặc khi người dùng nói "test đi", "kiểm thử giúp tôi".
---

# Kiểm thử task

Bước 6 của quy trình.

## Các bước

1. **Lấy tiêu chí** từ tệp task hoặc `plan.md`. Không có thì rút ra từ yêu cầu và nêu lại cho người dùng thấy.
2. **Tìm cách kiểm thử của dự án.** Đọc cấu hình, bài kiểm thử có sẵn và lệnh chạy. Không tự thêm thư viện kiểm thử mới khi chưa hỏi.
3. **Lập bảng trường hợp:** luồng đúng, dữ liệu sai hoặc rỗng, giá trị ở biên, không có quyền, thao tác lặp. Bỏ trường hợp không liên quan.
4. **Viết bài kiểm thử** cho phần xử lý quan trọng. Kiểm tra kết quả nhìn từ bên ngoài, không kiểm tra chi tiết bên trong.
5. **Chạy** bài mới, rồi các bài liên quan, cuối cùng là toàn bộ nếu thời gian cho phép.
6. **Kiểm tra bằng tay** những phần không tự động được. Nếu không tự làm được, viết từng bước để người dùng làm.
7. **Cập nhật** ô đánh dấu của các tiêu chí đã đạt. Khi tất cả đạt, đổi trạng thái thành "Chờ review".

## Khi kiểm thử thất bại

- Mã sai thì quay lại `implement-task`. Bài kiểm thử sai thì sửa bài và nói rõ lý do.
- Không xóa, tắt hoặc nới lỏng bài kiểm thử chỉ để vượt qua.
- Lỗi đã có từ trước khi làm task thì báo riêng, không tự sửa.
- Thử hai cách mà vẫn lỗi thì dừng lại, báo những gì đã biết.

## Mẫu báo cáo

```markdown
**Kết luận:** Đạt / Chưa đạt / Đạt, còn phần cần kiểm tra bằng tay

| Tiêu chí | Cách kiểm tra | Kết quả |
|---|---|---|

**Lệnh đã chạy:** ...
**Chưa kiểm tra:** ... vì ...
```

Chỉ ghi "Đạt" khi đã thật sự chạy hoặc quan sát được.

Dựa trên `tdd` của Matt Pocock (MIT).
