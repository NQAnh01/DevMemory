---
name: analyze-task
description: Phân tích một task hoặc yêu cầu trước khi làm. Đọc mã liên quan, tách điều đã rõ và chưa rõ, đánh giá mức độ và chọn quy trình phù hợp. Dùng khi người dùng đưa yêu cầu mới, mô tả chức năng, dán nội dung ticket hoặc nói "phân tích task này".
---

# Phân tích task

Bước 1 của quy trình. Chỉ đọc và phân tích, không sửa mã.

## Các bước

1. **Đọc yêu cầu.** Đọc hết nội dung, ảnh và tài liệu được đưa. Viết lại mục tiêu trong một hoặc hai câu: ai cần gì, để làm gì.
2. **Đọc mã liên quan.** Tìm màn hình, API, lớp xử lý và bảng dữ liệu bị ảnh hưởng. Tìm chức năng tương tự đã có để theo cùng cách làm. Với dự án Laravel, dùng `api-standard` để tìm nơi gọi và danh sách tệp cần sửa.
3. **Tách rõ và chưa rõ.** Điều tìm được trong mã thì tự tìm. Chỉ đưa vào "Chưa rõ" những quyết định thuộc về người dùng.
4. **Chọn mức** theo bảng dưới.
5. **Lưu** vào `.scratch/<tên-task>/analysis.md`. Mức nhỏ thì trình bày trong câu trả lời, không cần tạo tệp.
6. **Dừng lại**, trừ khi đang chạy quy trình `doing task`. Báo mục tiêu, mức đã chọn, điều chưa rõ và bước tiếp theo.

## Chọn mức

| Mức | Dấu hiệu | Các bước tiếp theo |
|---|---|---|
| Nhỏ | Một chỗ sửa, kết quả rõ ràng | `implement-task` → `test-task` → `review-changes` |
| Vừa | Vài tệp, cách làm đã có mẫu trong dự án | `make-plan` → `implement-task` → `test-task` → `review-changes` |
| Lớn | Nhiều quyết định mở, đổi dữ liệu hoặc API, hoặc trải nhiều dự án | `grill-me` (hoặc `grilling`) → `make-plan` → `split-tasks` → từng task: `implement-task` → `test-task` → `review-changes` |

Phân vân giữa hai mức thì chọn mức cao hơn. Người dùng có thể đổi mức.

## Thư mục `.scratch`

- Đặt `<tên-task>` bằng chữ thường không dấu, nối bằng gạch ngang, ví dụ `nhap-hang-qr`.
- Thư mục này chứa ghi chép tạm, không commit. Nếu `git status` hiện `.scratch/`, nhắc người dùng thêm vào `.git/info/exclude`.
- Khi task trải trên nhiều repo, lưu ở repo đang mở phiên và ghi rõ từng phần thuộc repo nào.

## Mẫu `analysis.md`

```markdown
# <Tên task>
**Mức:** Nhỏ / Vừa / Lớn, vì ...

## Mục tiêu
## Hiện trạng
Các phần liên quan trong mã, kèm đường dẫn tệp
## Phạm vi ảnh hưởng
## Đã rõ
## Chưa rõ
## Rủi ro
```
