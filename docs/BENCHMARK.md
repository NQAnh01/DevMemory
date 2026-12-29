# Đo token tra cứu DevMemory

Đo bằng lời gọi JSON-RPC thật qua `/mcp` trong FastAPI TestClient. Mỗi lần chạy dùng một dự án tạm, khóa truy cập ngẫu nhiên và một chỉ mục SQLite mới. Không dùng tài khoản AI hay Vault công ty. Các số liệu là token văn bản công cụ trả về cho client theo `cl100k_base`. Chúng chưa bao gồm toàn bộ phiên làm việc của model.

## Kết quả

Mỗi chế độ chạy cùng 24 tác vụ. Ngân sách mỗi lần gọi `memory_get_context` là 1.200 token. Tỷ lệ giảm tính bằng một trừ tổng token của công cụ mới chia cho tổng token cách cũ trong cùng chế độ.

| Chiến lược | Lượt gọi | Token từ khóa | Mức giảm khi dùng context | Chi tiết tìm thấy |
|---|---:|---:|---:|---:|
| Chỉ tìm | 24 | 20.443 | 66,3% | 13/33 |
| Tìm + mở tối đa 1 ghi chú | 47 | 34.455 | 80,0% | 24/33 |
| Tìm + mở tối đa 3 ghi chú | 85 | 56.248 | 87,7% | 26/33 |
| Context | 24 | 6.898 | — | 33/33 |

| Chiến lược | Lượt gọi | Token khi bật E5 | Mức giảm khi dùng context | Chi tiết tìm thấy |
|---|---:|---:|---:|---:|
| Chỉ tìm | 24 | 34.911 | 68,5% | 13/33 |
| Tìm + mở tối đa 1 ghi chú | 47 | 48.940 | 77,5% | 24/33 |
| Tìm + mở tối đa 3 ghi chú | 91 | 77.484 | 85,8% | 27/33 |
| Context | 24 | 10.995 | — | 33/33 |

- 10 tác vụ trên 17 ghi chú ERP giả lập bằng tiếng Việt, gồm một truy vấn không có kết quả, một ghi chú ngắn và các ca tìm quy tắc, bản sửa theo tác vụ hoặc symbol. Riêng nhóm này, tìm rồi mở một ghi chú dùng 8.308 token và context dùng 3.311 token, giảm 60,1%. Giới hạn 320 token đưa tổng xuống 2.486 và vẫn giữ 17/17 chuỗi kiểm tra trong nhóm.
- 14 tác vụ trên các mục README thật tại [cc3dfe8](https://github.com/NQAnh01/DevMemory/blob/cc3dfe8aff7384960bfe42e3602af3d16666c03c/README.md). Tài liệu dài nên phần tiết kiệm cao hơn nhóm ERP. Sáu câu bổ sung ban đầu giữ 6/7 chi tiết. Sau khi ưu tiên các đoạn bổ sung từ khóa chưa được đề cập, chạy lại đạt 7/7. Kết quả cuối có sử dụng phản hồi từ bộ thử, chưa kiểm định độc lập trên dự án khác.
- Điểm số là số chuỗi đáp án xuất hiện nguyên văn trong kết quả. Một câu có thể có nhiều đáp án. Không có LLM chấm điểm. Không suy ra rằng model hiểu đủ mọi điều kiện hay sửa hết bug.
- Với 2/24 câu tìm theo từ khóa, context dài hơn danh sách kết quả đơn thuần. Nếu đã biết chính xác key và cần đọc toàn văn, gọi trực tiếp `memory_get` thường hợp lý hơn.
- Các chiến lược lấy kết quả đầu theo thứ tự trả về, không giả lập khả năng chọn đúng ghi chú của từng agent. Cùng bộ lọc, dữ liệu, từ khóa và chế độ E5. Công cụ mới thay đổi cả xếp hạng và trích đoạn. Kết quả không chỉ phản ánh nén văn bản. E5 sử dụng model multilingual-e5-small ONNX INT8 đã lập chỉ mục, có ngưỡng chọn ứng viên trong context. Không cộng hai lần số tác vụ khi báo cáo.

## Chi phí ngoài nội dung

Đếm trường `content[].text` đúng một lần cho từng phản hồi thành công, bỏ qua bản sao `structuredContent` và vỏ JSON-RPC. Với client chỉ chuyển JSON rút gọn, mốc tìm + mở một ghi chú còn 30.002 token ở chế độ từ khóa. Mức giảm tương ứng là 77,0%.

Nếu cộng tên tool cùng JSON tham số rút gọn, mốc tìm + mở một ghi chú là 35.326 token và context là 7.542 token. Ba định nghĩa tool mới khi tuần tự hóa JSON gọn từ `tools/list` tốn thêm khoảng 569 token (277 + 175 + 117). Nếu nạp cả ba đúng một lần cho 24 tác vụ thì mức giảm ước tính là 77,0%. Nếu nạp lại cả ba cho từng tác vụ thì mức giảm khoảng 40,0%. Client có thể dùng cache hoặc nạp tool theo nhu cầu. Những phép tính này bỏ qua chỉ dẫn chung, định dạng riêng của nhà cung cấp, token đọc source, reasoning và câu trả lời. Không dùng chúng làm tỷ lệ giảm phí API hoặc hạn mức Claude/Codex.

## Chạy lại

Trong thư mục DevMemory sau khi build, dùng các lệnh sau. Thêm `--semantic` vào từng lần chạy để đo E5 khi có đủ model, hoặc `--max-tokens 320` để thử ngân sách hẹp. Lệnh Git chỉ đọc README của DevMemory.

```bash
docker compose exec -T devmemory python -m app.benchmark
git show cc3dfe8:README.md | docker compose exec -T devmemory python -m app.benchmark --docs
git show cc3dfe8:README.md | docker compose exec -T devmemory python -m app.benchmark --holdout
```

Mỗi lệnh xuất thống kê tổng và token từng tác vụ, không xuất nội dung ghi chú. Tổng có thể dao động nhẹ do thời gian cập nhật, hash và thứ tự các kết quả đồng điểm. Không cộng lại chi phí schema cho mỗi bộ thử nếu mô phỏng một phiên duy nhất.

## Đo riêng trên Vault local

Dùng tên thư mục thật trong `vault/Projects` sau `--vault-project`. Nếu dự án đã đổi ID hiển thị thành `ttd` nhưng thư mục vẫn là `erp`, dùng `erp`. Tác vụ là từ khóa ngắn. Có thể thêm `feature` dạng mã, `module` và mảng chuỗi `expected` để kiểm tra độ bao phủ. Giữ dữ liệu riêng tư trên máy, không commit tệp tác vụ.

```bash
docker compose exec -T devmemory python -m app.benchmark --vault-project erp <<'JSON'
[
  {"task":"nhập kho QR"},
  {"task":"đổi giá", "module":"api"},
  {"task":"duyệt mua", "feature":"PURCHASING"}
]
JSON
```

Lệnh sao chép Markdown vào thư mục tạm, tạo chỉ mục độc lập rồi dọn bản sao khi kết thúc. Không mở cơ sở dữ liệu đang chạy, không ghi Vault gốc và không gửi nội dung tới API. Lệnh dành cho người có quyền đọc Vault trên máy chủ. Nếu kho lớn vượt dung lượng `/tmp` của container, chạy bằng môi trường Python cài từ `requirements.txt` trên máy có đủ chỗ trống.
