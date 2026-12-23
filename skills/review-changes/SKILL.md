---
name: review-changes
description: Soát thay đổi mã so với kế hoạch và quy tắc của dự án trước khi commit, rồi báo cáo phần phải sửa. Dùng sau test-task, hoặc khi người dùng nói "review giúp tôi", "kiểm tra lại trước khi commit".
---

# Soát thay đổi mã

Bước 7 của quy trình. Chỉ đọc và báo cáo. Chỉ sửa khi người dùng yêu cầu sau đó.

## Các bước

1. **Lấy thay đổi.** Mặc định dùng `git status` và `git diff HEAD`, đọc cả tệp mới chưa theo dõi. Nếu người dùng nêu nhánh, dùng `git diff <nhánh chính>...HEAD`. Không mở `.env` hoặc tệp khóa.
2. **Lấy chuẩn đối chiếu.** Đọc tệp task, `plan.md` và quy tắc trong `AGENTS.md` hoặc `CLAUDE.md`. Không có kế hoạch thì đối chiếu với yêu cầu trong cuộc trò chuyện.
3. **Hiểu thay đổi.** Đọc thêm nơi gọi và nơi được gọi, không chỉ các dòng đã đổi.
4. **Soát** theo thứ tự dưới đây.
5. **Tự kiểm chứng.** Với mỗi vấn đề, tìm tình huống cụ thể gây sai. Không chỉ ra được thì bỏ, hoặc ghi là câu hỏi.
6. **Báo cáo** theo mẫu. Nếu không còn mục "Phải sửa", đổi trạng thái task thành "Xong".

## Thứ tự soát

1. **Đúng kế hoạch:** thiếu tiêu chí nào, làm thừa phần nào.
2. **Đúng nghiệp vụ:** điều kiện sai, thiếu trường hợp, giá trị rỗng, thao tác lặp, xử lý đồng thời.
3. **Bảo mật:** kiểm tra quyền ở máy chủ, dữ liệu đầu vào, SQL, bí mật trong mã.
4. **Ảnh hưởng nơi khác:** đổi API, cấu trúc dữ liệu hoặc hàm dùng chung mà chưa sửa nơi gọi, kể cả ở repo khác.
5. **Kiểm thử:** phần thay đổi quan trọng đã có bài kiểm thử chưa.
6. **Gọn gàng:** mã trùng, mã thừa, tên khó hiểu, nhật ký gỡ lỗi còn sót.

Không nhận xét về định dạng mà công cụ của dự án đã tự xử lý.

## Mẫu báo cáo

```markdown
**Kết luận:** Có thể commit / Cần sửa trước khi commit

### Phải sửa
- `tệp:dòng`: vấn đề → tình huống gây sai → cách sửa

### Nên sửa
### Câu hỏi
### Đã kiểm tra: lệnh đã chạy và kết quả
```

Bỏ các mục không có nội dung. Không tìm thấy vấn đề thì nói thẳng, không cố thêm nhận xét. Không commit thay người dùng.
