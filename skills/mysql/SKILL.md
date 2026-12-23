---
name: mysql
description: Thiết kế, viết và tối ưu cơ sở dữ liệu MySQL trong dự án Laravel, gồm migration, index, truy vấn Eloquent, truy vấn chậm, transaction và khóa. Dùng khi tạo hoặc sửa bảng, viết truy vấn, hoặc điều tra truy vấn chậm, deadlock, dữ liệu sai trên MySQL.
---

# MySQL với Laravel

## An toàn trước tiên

- Xác định đang kết nối vào đâu trước khi chạy lệnh: máy cá nhân, thử nghiệm hay hệ thống thật. Không rõ thì hỏi.
- Mặc định chỉ chạy lệnh đọc: `SELECT`, `SHOW`, `EXPLAIN`. Thêm `LIMIT` khi xem dữ liệu.
- Hỏi trước khi chạy `INSERT`, `UPDATE`, `DELETE`, `ALTER`, `DROP`, `TRUNCATE` hoặc `php artisan migrate`. Không chạy `migrate:fresh`, `migrate:refresh` hay `db:wipe` khi chưa được yêu cầu rõ.
- `EXPLAIN ANALYZE` chạy thật câu truy vấn. Chỉ dùng với `SELECT`, và cẩn thận với câu nặng.
- Dùng kết nối có sẵn của dự án. Không in mật khẩu, không đặt mật khẩu trong dòng lệnh, không chép dữ liệu khách hàng vào báo cáo.

## Các bước

1. **Xem phiên bản:** `SELECT VERSION();` và phiên bản Laravel trong `composer.lock`. MySQL 5.7, MySQL 8 và MariaDB khác nhau nhiều.
2. **Xem cấu trúc thật** bằng `SHOW CREATE TABLE` và `SHOW INDEX`. Migration có thể khác cơ sở dữ liệu đang chạy.
3. **Đọc tài liệu liên quan** trong bảng cuối, chỉ mở phần cần.
4. **Đề xuất thay đổi nhỏ nhất** kèm bằng chứng và cách quay lại.
5. **So sánh trước và sau** bằng `EXPLAIN` với dữ liệu đủ lớn.

## Migration

- Tạo migration mới, không sửa migration đã chạy trên môi trường khác. Viết `down()` hoặc nói rõ vì sao không quay lại được.
- MySQL tự chốt sau mỗi lệnh đổi cấu trúc. Migration lỗi giữa chừng sẽ không tự hoàn tác, nên mỗi migration chỉ đổi một việc.
- Bảng lớn: kiểm tra thao tác có khóa bảng không trước khi chạy trên hệ thống thật.
- Đổi hoặc xóa cột đang dùng: thêm cột mới, chuyển dữ liệu và mã, rồi xóa cột cũ ở lần triển khai sau.
- Laravel cũ hơn 11 có thể cần `doctrine/dbal` khi đổi kiểu cột. Kiểm tra trước khi dùng `change()`, và ghi lại đủ thuộc tính như `nullable`, `default`.

## Truy vấn trong Laravel

- Dùng `with()` để tránh truy vấn lặp theo từng dòng. Chỉ lấy cột cần dùng.
- Không bọc hàm quanh cột có index. Thay `whereDate('created_at', $d)` bằng khoảng thời gian `>=` và `<` khi bảng lớn.
- Index nhiều cột: cột so sánh bằng đặt trước, cột khoảng hoặc sắp xếp đặt sau.
- Xử lý nhiều dòng bằng `chunkById()`. Không dùng `chunk()` khi đang sửa chính cột dùng để lọc.
- Truyền giá trị qua tham số. Không ghép biến vào `DB::raw`, `whereRaw` hay `orderByRaw`. Tên cột do người dùng chọn phải nằm trong danh sách cho phép.
- `update()` và `delete()` trên truy vấn không kích hoạt event của Model.

## Transaction và khóa

- Bọc các thay đổi phải đi cùng nhau trong `DB::transaction()`. Không gọi API ngoài hoặc gửi mail bên trong.
- Với tồn kho, số dư hoặc số thứ tự: dùng `lockForUpdate()` bên trong transaction, hoặc cập nhật có điều kiện như `where('qty', '>=', $n)->decrement('qty', $n)` rồi kiểm tra số dòng đã đổi.
- Khóa các dòng theo cùng một thứ tự để giảm deadlock. `DB::transaction($fn, 3)` thử lại khi gặp deadlock.
- Đẩy job sau khi transaction đã chốt. Dùng `afterCommit` nếu phiên bản Laravel hỗ trợ.

## Tiếng Việt

- Dùng `utf8mb4` cho cơ sở dữ liệu, bảng và kết nối.
- Kiểu so sánh có đuôi `_ai_ci` coi "ban" và "bàn" là giống nhau. Điều này tiện khi tìm kiếm, nhưng có thể làm index duy nhất báo trùng. Thử với dữ liệu thật trước khi chọn.
- `utf8mb4_0900_*` chỉ có từ MySQL 8. Giữ cùng kiểu so sánh giữa các cột dùng để nối bảng.

## Tài liệu chi tiết

| Chủ đề | Tệp trong `references/` |
|---|---|
| Khóa chính, kiểu dữ liệu, bộ ký tự, JSON | `primary-keys.md`, `data-types.md`, `character-sets.md`, `json-column-patterns.md` |
| Index | `composite-indexes.md`, `covering-indexes.md`, `fulltext-indexes.md`, `index-maintenance.md` |
| Truy vấn chậm | `explain-analysis.md`, `query-optimization-pitfalls.md`, `n-plus-one.md` |
| Transaction và khóa | `isolation-levels.md`, `deadlocks.md`, `row-locking-gotchas.md` |
| Vận hành | `online-ddl.md`, `connection-management.md`, `replication-lag.md`, `partitioning.md` |

Các tệp trong `references/` lấy từ [planetscale/database-skills](https://github.com/planetscale/database-skills) (MIT), đã bỏ phần riêng cho dịch vụ PlanetScale.
