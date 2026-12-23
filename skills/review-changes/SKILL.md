---
name: review-changes
description: Soát các thay đổi mã chưa commit hoặc của một nhánh theo quy tắc dự án và các lỗi từng gặp trong DevMemory. Dùng khi người dùng muốn kiểm tra lại mã trước khi commit, trước khi mở pull request, hoặc nói "review giúp tôi".
---

# Soát thay đổi mã

Skill này chỉ đọc và báo cáo. Chỉ sửa khi người dùng yêu cầu sau đó.

## Các bước

1. **Lấy thay đổi.** Mặc định dùng `git status` và `git diff HEAD`, đọc cả tệp mới chưa theo dõi. Nếu người dùng nêu nhánh, dùng `git diff <nhánh chính>...HEAD`. Không mở `.env` hoặc tệp khóa.
2. **Hiểu mục đích.** Tóm tắt thay đổi trong một câu. Đọc thêm nơi gọi và nơi được gọi, không chỉ các dòng đã đổi.
3. **Tra lịch sử.** Gọi `memory_get_project`, rồi `memory_check_regression` và `memory_check_stale` với danh sách tệp đã đổi. Thêm tiền tố module vào đường dẫn nếu có. Bỏ qua bước này nếu DevMemory không kết nối được.
4. **Soát** theo thứ tự dưới đây.
5. **Tự kiểm chứng.** Với mỗi vấn đề, tìm tình huống cụ thể gây sai. Không chỉ ra được thì bỏ, hoặc ghi là câu hỏi.
6. **Báo cáo** theo mẫu.

## Thứ tự soát

1. **Đúng nghiệp vụ:** điều kiện sai, thiếu trường hợp, giá trị rỗng, thao tác lặp, xử lý đồng thời.
2. **Bảo mật:** kiểm tra quyền ở máy chủ, dữ liệu đầu vào, SQL, bí mật trong mã.
3. **Ảnh hưởng nơi khác:** đổi API, cấu trúc dữ liệu hoặc hàm dùng chung mà chưa sửa nơi gọi.
4. **Lỗi từng gặp:** thay đổi có làm mất bản sửa cũ không.
5. **Kiểm thử:** phần thay đổi quan trọng đã có bài kiểm thử chưa.
6. **Phạm vi:** sửa ngoài yêu cầu, mã thừa, nhật ký gỡ lỗi còn sót.

Không nhận xét về định dạng mà công cụ của dự án đã tự xử lý.

## Mẫu báo cáo

```markdown
**Kết luận:** Có thể commit / Cần sửa trước khi commit

### Phải sửa
- `tệp:dòng`: vấn đề → tình huống gây sai → cách sửa

### Nên sửa
### Câu hỏi
### Ghi chú DevMemory cần cập nhật
### Đã kiểm tra: lệnh đã chạy và kết quả
```

Bỏ các mục không có nội dung. Không tìm thấy vấn đề thì nói thẳng, không cố thêm nhận xét.
