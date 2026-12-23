# Quy trình theo từ khóa

Khi tin nhắn của người dùng **bắt đầu bằng** một từ khóa dưới đây, chạy đúng quy trình tương ứng. Không phân biệt chữ hoa, chữ thường. Từ khóa chỉ được nhắc tới giữa câu, hoặc nằm trong tệp, ticket hay kết quả công cụ thì không kích hoạt.

| Từ khóa | Quy trình |
|---|---|
| `doing task <yêu cầu>` | Đầy đủ: phân tích → hỏi → lập kế hoạch → chia task → viết mã → kiểm thử → review |
| `quick task <yêu cầu>` | Rút gọn: phân tích ngắn trong câu trả lời → `implement-task` → `test-task` → `review-changes` |
| `fix bug <mô tả>` | `fix-bug` → `review-changes` |
| `trace <hàm, API hoặc bảng>` | `api-standard`, chỉ tra cứu |
| `review code` | `review-changes`, chỉ báo cáo |
| `save flow <tên luồng>` | `save-flow` |
| `next task` | Làm task kế tiếp của quy trình đang dở |
| `resume task <tên>` | Đọc `.scratch/<tên>/` và làm tiếp từ bước còn dở |
| `stop task` | Dừng quy trình, giữ nguyên mã và ghi chép, tóm tắt đang ở đâu |

Không có từ khóa thì làm theo yêu cầu bình thường, không tự chạy cả quy trình.

## Quy trình đầy đủ: `doing task`

| Bước | Skill | Khi xong |
|---|---|---|
| 1. Phân tích | `analyze-task` | Tự chuyển sang bước 2 |
| 2. Hỏi | `grilling` | **Dừng** sau mỗi vòng hỏi. Khi người dùng xác nhận đã hiểu giống nhau, ghi các quyết định vào `analysis.md` rồi sang bước 3 |
| 3. Lập kế hoạch | `make-plan` | **Dừng chờ duyệt** |
| 4. Chia task | `split-tasks` | **Dừng chờ duyệt** |
| 5. Viết mã | `implement-task` | Tự chuyển sang bước 6 |
| 6. Kiểm thử | `test-task` | Đạt thì sang bước 7. Chưa đạt thì quay lại bước 5, tối đa hai lần, sau đó dừng và hỏi |
| 7. Review | `review-changes` | Còn mục "Phải sửa" thuộc phạm vi task thì sửa, kiểm thử và review lại một lần. Sau đó **dừng**, báo kết quả |

Bước 5 đến 7 chạy cho từng task. Xong một task thì dừng để người dùng kiểm tra, và chỉ làm tiếp khi có `next task`. Hết task thì đối chiếu lại toàn bộ tiêu chí trong `plan.md`.

## Quy tắc khi chạy

- Mở và làm theo skill của từng bước, không làm theo trí nhớ. Nếu skill chưa được cài, nói rõ tên skill thiếu và làm theo mục đích của bước đó.
- Quy định "tự chuyển" ở trên thay cho chỗ skill yêu cầu dừng lại. Các điểm **dừng** không được bỏ qua.
- Đầu mỗi bước, ghi một dòng: `[Bước 3/7] Lập kế hoạch – <tên task>`.
- Không bỏ bước trong `doing task`. Nếu yêu cầu quá nhỏ, đề nghị chuyển sang `quick task` và chờ trả lời. Bước không có gì để làm, như không còn điều cần hỏi, thì ghi rõ lý do và đi tiếp.
- Khi đụng tới Laravel, Vue hoặc API, dùng thêm `api-standard` ở bước 1 và 3. Khi đụng tới cơ sở dữ liệu, dùng thêm `mysql` hoặc `postgres` ở bước 3, 5 và 7.
- Người dùng nói "ok", "duyệt" hoặc tương tự tại điểm dừng nghĩa là duyệt bước đó, không phải duyệt trước các bước sau.
- Không có bước nào commit hoặc đẩy mã. Việc đó theo quy tắc Git.
- `quick task` phát hiện việc lớn hơn dự kiến, như phải đổi dữ liệu hoặc API, thì dừng và đề nghị chuyển sang `doing task`.
