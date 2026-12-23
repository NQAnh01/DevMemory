---
name: postgres
description: Thiết kế, viết và tối ưu cơ sở dữ liệu PostgreSQL, gồm migration, index, truy vấn, transaction, khóa và khác biệt so với MySQL khi dùng Laravel. Dùng khi tạo hoặc sửa bảng, viết truy vấn, điều tra truy vấn chậm hoặc chuyển mã từ MySQL sang PostgreSQL.
---

# PostgreSQL

## An toàn trước tiên

- Xác định đang kết nối vào đâu trước khi chạy lệnh: máy cá nhân, thử nghiệm hay hệ thống thật. Không rõ thì hỏi.
- Mặc định chỉ đọc. Khi tra cứu bằng `psql`, dùng `BEGIN READ ONLY;` rồi `ROLLBACK;`. Thêm `LIMIT` khi xem dữ liệu.
- Hỏi trước khi chạy lệnh ghi, đổi cấu trúc, `VACUUM FULL`, `REINDEX` hoặc migration.
- `EXPLAIN ANALYZE` chạy thật câu truy vấn. Chỉ dùng với `SELECT`, và cẩn thận với câu nặng.
- Dùng kết nối có sẵn của dự án. Không in mật khẩu, không đặt mật khẩu trong dòng lệnh, không chép dữ liệu khách hàng vào báo cáo.

## Các bước

1. **Xem phiên bản và schema:** `SELECT version();`, `SHOW search_path;`.
2. **Xem cấu trúc thật** bằng `\d+ ten_bang` trong `psql`, hoặc bảng `pg_indexes` và `information_schema.columns`.
3. **Đọc tài liệu liên quan** trong bảng cuối, chỉ mở phần cần.
4. **Đề xuất thay đổi nhỏ nhất** kèm bằng chứng và cách quay lại.
5. **So sánh trước và sau** bằng `EXPLAIN (ANALYZE, BUFFERS)` trên môi trường phù hợp.

## Migration

- Phần lớn lệnh đổi cấu trúc nằm được trong transaction và hoàn tác được khi lỗi.
- Tạo index trên bảng lớn bằng `CREATE INDEX CONCURRENTLY`. Lệnh này không chạy trong transaction, nên migration Laravel cần `public $withinTransaction = false;`. Nếu lệnh thất bại, xóa index không hợp lệ trước khi thử lại.
- Đặt `lock_timeout` ngắn trước khi đổi cấu trúc bảng đang dùng nhiều.
- Khóa ngoại không tự tạo index. Thêm index cho cột khóa ngoại khi cần nối bảng hoặc xóa dòng cha.
- Thêm ràng buộc cho bảng lớn bằng `NOT VALID`, rồi chạy `VALIDATE CONSTRAINT`.

## Khác biệt với MySQL

| Chủ đề | PostgreSQL |
|---|---|
| Tìm chữ | `LIKE` phân biệt hoa thường. Dùng `ILIKE` khi không cần phân biệt |
| Dấu tiếng Việt | Mặc định phân biệt dấu. Có thể dùng extension `unaccent` |
| Tên bảng, cột | Tên không có ngoặc kép bị đổi thành chữ thường. Nên đặt tên chữ thường |
| Ngoặc | Chuỗi dùng `'...'`, tên dùng `"..."`, không dùng dấu huyền |
| `GROUP BY` | Mọi cột không tính gộp phải nằm trong `GROUP BY`, hoặc phụ thuộc khóa chính đã có trong đó |
| Đúng, sai | Có kiểu `boolean` riêng, không so sánh với `1` và `0` |
| Thêm hoặc cập nhật | `INSERT ... ON CONFLICT`, cần ràng buộc duy nhất |
| Số tự tăng | Sau khi nhập dữ liệu kèm `id`, phải cập nhật lại sequence |
| Lỗi trong transaction | Một câu lỗi làm các câu sau đều lỗi cho đến khi hoàn tác. Dùng savepoint nếu cần tiếp tục |
| Thứ tự kết quả | Không có `ORDER BY` thì không bảo đảm thứ tự. `NULL` đứng cuối khi sắp tăng dần |

Mã Laravel dùng chung cho hai hệ quản trị: tránh `DB::raw` khi Eloquent làm được. Nếu bắt buộc, kiểm tra trên cả hai.

## Truy vấn và transaction

- Dùng `with()` để tránh truy vấn lặp. Truyền giá trị qua tham số, không ghép chuỗi.
- Giữ transaction ngắn, không gọi API ngoài bên trong. Transaction để treo sẽ cản việc dọn dữ liệu cũ.
- Dùng `lockForUpdate()` bên trong transaction cho tồn kho, số dư hoặc số thứ tự, và khóa theo cùng một thứ tự.

## Tài liệu chi tiết

| Chủ đề | Tệp trong `references/` |
|---|---|
| Index và truy vấn | `query-*.md`, `monitor-explain-analyze.md`, `monitor-pg-stat-statements.md` |
| Thiết kế bảng | `schema-*.md`, `advanced-jsonb-indexing.md` |
| Khóa và transaction | `lock-*.md` |
| Đọc, ghi dữ liệu | `data-*.md`, `advanced-full-text-search.md` |
| Kết nối | `conn-*.md` |
| Quyền | `security-*.md` |
| Dọn dẹp, thống kê | `monitor-vacuum-analyze.md` |

Các tệp trong `references/` lấy từ [supabase/agent-skills](https://github.com/supabase/agent-skills) (MIT). Ghi chú riêng cho Supabase chỉ áp dụng khi dự án dùng dịch vụ đó.
