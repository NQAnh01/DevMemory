---
name: split-tasks
description: Chia kế hoạch đã duyệt thành các task nhỏ, mỗi task chạy và kiểm tra được độc lập, có tiêu chí hoàn thành và thứ tự phụ thuộc. Dùng sau make-plan, hoặc khi người dùng nói "chia task", "tách việc".
---

# Chia task

Bước 4 của quy trình. Không sửa mã.

## Các bước

1. **Đọc** `.scratch/<tên-task>/plan.md`. Nếu kế hoạch chưa được duyệt, hỏi trước khi chia.
2. **Chia theo lát dọc.** Mỗi task đi hết các lớp cần thiết để tạo ra một kết quả dùng được.
3. **Sắp thứ tự.** Ghi task nào phải xong trước. Đưa phần rủi ro cao lên sớm.
4. **Đối chiếu.** Mọi tiêu chí trong kế hoạch phải thuộc ít nhất một task.
5. **Trình bày danh sách và chờ duyệt.** Hỏi có cần gộp hoặc tách thêm không.
6. **Lưu** mỗi task thành một tệp `.scratch/<tên-task>/tasks/<số>-<tên>.md`, bắt đầu từ `01`.

## Cách chia

- **Đúng:** "Người dùng quét mã QR và thấy thông tin sản phẩm" gồm giao diện, API và truy vấn.
- **Sai:** "Làm toàn bộ API", rồi "Làm toàn bộ giao diện".
- Một task nên vừa một phiên làm việc và có không quá 5 tiêu chí. Tên task có chữ "và" thường là dấu hiệu cần tách.
- Nếu giao diện và API nằm ở hai repo, vẫn giữ chung một task và ghi rõ phần việc của từng repo. Thống nhất dữ liệu trao đổi trước khi viết mã.
- Đổi tên hoặc đổi cấu trúc dùng ở rất nhiều nơi: thêm cái mới, chuyển dần từng nhóm, rồi mới xóa cái cũ.

## Mẫu tệp task

```markdown
# 01: <Tên task>
**Trạng thái:** Chưa làm / Đang làm / Chờ kiểm thử / Chờ review / Xong
**Phụ thuộc:** Không / 02, 03
**Repo:** ...

## Kết quả cần có
Điều người dùng làm được sau task này

## Tiêu chí hoàn thành
- [ ] ...

## Ghi chú
```

Dựa trên `to-tickets` của Matt Pocock (MIT).
