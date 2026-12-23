---
name: api-standard
description: Tra cứu API Laravel và giao diện Vue để biết một hàm, đường dẫn API hoặc bảng dữ liệu được gọi ở đâu, từ đó lập danh sách tệp cần sửa. Dùng khi người dùng hỏi "hàm này gọi ở đâu", "sửa chỗ này ảnh hưởng gì", "cần sửa những file nào", hoặc trước khi đổi route, controller, service, model hay dữ liệu trả về.
---

# Tra cứu API và phạm vi ảnh hưởng

Chỉ đọc mã và báo cáo. Kết quả dùng làm đầu vào cho `analyze-task`, `make-plan` hoặc `implement-task`.

## 1. Tìm điểm bắt đầu

Chạy `scripts/trace.py` trong thư mục của skill này. Thêm `--root` cho từng repo, vì API và giao diện có thể nằm riêng.

```bash
python3 <thư-mục-skill>/scripts/trace.py 'StockService::addStock' --root ../api --root ../client
```

| Cần tìm | Từ khóa |
|---|---|
| Nơi gọi một hàm PHP | `StockService::addStock` |
| Màn hình nào gọi một API | `/api/stock/{id}/cancel` |
| Nơi dùng một bảng hoặc cột | `stock_items`, `expired_at` |
| Hàm Vue, tên route, sự kiện, khóa cấu hình | Tên cần tìm |

Tên quá phổ biến như `store` hoặc `index` thì luôn kèm tên lớp. Nếu máy không có Python, dùng `rg` với cùng từ khóa.

## 2. Lần theo chuỗi gọi

Mỗi kết quả cho biết nó nằm trong hàm nào. Dùng hàm đó làm từ khóa mới, lặp lại đến khi gặp điểm vào:

```text
bảng → Model → Service → Controller → Route → lời gọi trong Vue → màn hình
```

Điểm vào có thể là màn hình, lệnh chạy định kỳ, job, webhook hoặc hệ thống bên ngoài.

## 3. Kiểm tra kết quả

- `định nghĩa`, `chắc chắn`: vẫn mở tệp để hiểu cách dùng.
- `khả năng cao`, `cần kiểm tra`: phải mở tệp để xác nhận. Loại nếu không đúng lớp.
- Đường dẫn trong `routes/` thường bị tách bởi `prefix`, `group` hoặc `resource`. Dùng `php artisan route:list` để lấy đường dẫn đầy đủ nếu môi trường chạy được.

Tìm thêm bằng tay các chỗ Laravel gọi gián tiếp, vì tìm theo tên sẽ bỏ sót:

| Cơ chế | Nơi cần xem |
|---|---|
| Interface gắn với lớp thật | `app/Providers`, tìm `bind(` và `singleton(` |
| Event, Listener, Observer | `EventServiceProvider`, `::observe(`, `$dispatchesEvents` |
| Job và lệnh định kỳ | `dispatch(`, `app/Console/Kernel.php`, `routes/console.php` |
| Route theo tên | `route('...')` |
| Quan hệ và cột ảo của Model | `with('...')`, `load('...')`, `$appends`, `$casts` |
| Quyền | `middleware(`, `authorize(`, `can(`, `Policy` |
| Truy vấn viết tay | `DB::table`, `DB::raw`, `DB::select`, thủ tục và trigger trong cơ sở dữ liệu |
| Lời gọi API phía Vue | Tệp bọc `axios`, Vuex store, mixin, hằng số chứa đường dẫn |

## 4. Xác định tệp cần sửa

| Loại thay đổi | Cần xem |
|---|---|
| Đổi tham số hoặc kiểu trả về của hàm | Mọi nơi gọi, lớp con, interface |
| Đổi dữ liệu gửi lên | Request kiểm tra dữ liệu, form Vue, kiểm thử |
| Đổi dữ liệu trả về | Resource, mọi màn hình dùng trường đó, xuất Excel hoặc PDF, hệ thống bên ngoài |
| Đổi đường dẫn API | Route, lời gọi trong Vue, kiểm thử, webhook |
| Đổi cột hoặc bảng | Migration, `$fillable`, `$casts`, truy vấn viết tay, báo cáo, seed |

Với Laravel Mix, sửa mã nguồn trong `resources/`. Không sửa tệp đã biên dịch trong `public/js`, `public/css` hoặc `mix-manifest.json`.

## 5. Giữ đúng chuẩn API của dự án

Mở hai hoặc ba API tương tự trong cùng module và theo đúng cách đặt tên, kiểm tra dữ liệu, kiểm tra quyền, cấu trúc trả về, mã lỗi và phân trang. Dự án làm khác thói quen chung của Laravel thì vẫn theo dự án.

Ưu tiên thêm trường mới thay vì đổi hoặc xóa trường cũ. Nếu buộc phải đổi, nêu rõ mọi nơi bị ảnh hưởng và thứ tự triển khai API với giao diện.

## Mẫu báo cáo

```markdown
**Đối tượng:** ...
**Chuỗi gọi:** màn hình → API → controller → service → bảng

### Phải sửa
| Repo | Tệp:dòng | Lý do |

### Cần kiểm tra
| Repo | Tệp:dòng | Điều cần xác nhận |

### Không cần sửa
Nơi có gọi nhưng không bị ảnh hưởng, kèm lý do ngắn

### Chưa tra được
Lời gọi động, hệ thống bên ngoài hoặc repo chưa có
```

Không nói "chỉ có bấy nhiêu nơi gọi" khi chưa xem các cơ chế gọi gián tiếp và đủ các repo liên quan.
