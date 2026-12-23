---
name: make-plan
description: Lập kế hoạch thực hiện từ phần phân tích và các quyết định đã chốt, gồm phạm vi, giải pháp, tiêu chí hoàn thành và cách kiểm thử. Dùng sau analyze-task hoặc grill-me, hoặc khi người dùng nói "lập plan", "lên kế hoạch".
---

# Lập kế hoạch

Bước 3 của quy trình. Không sửa mã.

## Các bước

1. **Lấy đầu vào.** Đọc `.scratch/<tên-task>/analysis.md` nếu có, cùng các quyết định đã chốt trong cuộc trò chuyện. Không hỏi lại điều đã chốt.
2. **Kiểm tra mã.** Xác nhận giải pháp khớp với mã hiện tại và theo mẫu dự án đang dùng.
3. **Chọn giải pháp.** Chọn cách đơn giản nhất đạt mục tiêu. Nếu có cách khác đáng cân nhắc, nêu trong một dòng kèm lý do không chọn.
4. **Viết tiêu chí hoàn thành.** Mỗi tiêu chí phải kiểm tra được bằng cách chạy thử hoặc quan sát.
5. **Lưu** vào `.scratch/<tên-task>/plan.md`. Nếu đã có kế hoạch cũ, đọc và cập nhật, không ghi đè mất phần đang dùng.
6. **Dừng lại chờ duyệt.** Tóm tắt giải pháp, các quyết định quan trọng và rủi ro. Chưa được duyệt thì chưa viết mã.

Nếu còn quyết định lớn chưa chốt, dừng lại và đề nghị chạy `grill-me`. Không tự giả định.

## Mẫu `plan.md`

```markdown
# Kế hoạch: <Tên task>
**Trạng thái:** Chờ duyệt / Đã duyệt

## Mục tiêu
## Quyết định đã chốt
| Vấn đề | Quyết định | Lý do |

## Giải pháp
Thay đổi theo từng phần: giao diện, API, xử lý, dữ liệu

## Tiêu chí hoàn thành
- [ ] TC1: ...

## Cách kiểm thử
Phần nào kiểm thử tự động, phần nào kiểm tra bằng tay

## Không làm
## Rủi ro và cách quay lại
```

Dựa trên `to-spec` của Matt Pocock (MIT).
