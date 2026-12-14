# DevMemory

Bộ nhớ dự án trên máy cá nhân cho Codex, VS Code và Obsidian. Ghi lại **bug, luồng nghiệp vụ, kiến trúc và quy tắc** dưới dạng Markdown. Tìm theo ký hiệu trong code hoặc ý nghĩa tiếng Việt bằng SQLite FTS5, sqlite-vec và multilingual E5 Small INT8. Một container phục vụ nhiều cửa sổ, không cần Ollama, GPU hay API embedding.

## Cài trên Ubuntu x86-64

Cần Git, Python 3.10 trở lên, Docker Engine và Docker Compose v2 hỗ trợ `--wait`. Chạy với tài khoản thường đã có quyền dùng Docker. Thay các đường dẫn bên dưới bằng thư mục dự án có thật, có thể chỉ truyền một thư mục.

```bash
git clone https://github.com/NQAnh01/DevMemory.git
cd DevMemory
bash setup.sh erp "$HOME/Projects/ERP/api" "$HOME/Projects/ERP/client"
curl -fsS http://127.0.0.1:8765/health
```

Nếu chưa chọn dự án, chạy `bash setup.sh` rồi sửa `config/projects.yaml`. Script chỉ khởi tạo cấu hình lần đầu. Mỗi lần chạy sẽ kiểm tra model, build image và chờ dịch vụ sẵn sàng. Có thể dùng `SKIP_MODEL=1 bash setup.sh` để bỏ qua bước tải E5. Khi chưa có model, tìm kiếm từ khóa vẫn hoạt động. Để bổ sung E5, chạy `python3 app/download.py`.

- Mở [Dashboard](http://127.0.0.1:8765/) để tìm và đọc ghi chú theo dự án. Trang web không ghi lịch sử tìm kiếm. Chọn một hàng để xem toàn văn.
- Trong Obsidian, dùng **Open folder as vault** và chọn thư mục `vault/` của bản clone. Có thể đóng Obsidian khi lập trình.
- Dữ liệu ban đầu trống. DevMemory chỉ nhận kiến thức từ công cụ MCP và các ghi chú đúng định dạng trong Vault. Không có tiến trình quét code hoặc thu thập cuộc hội thoại.

## Kết nối trình soạn thảo

Chọn cấu hình phù hợp với client bạn dùng. Cả hai cùng trỏ tới MCP Streamable HTTP tại `http://127.0.0.1:8765/mcp`.

**VS Code Chat** — Dùng lệnh `MCP: Open User Configuration` hoặc mở `.vscode/mcp.json`. Gộp mục `servers.devmemory` từ [mcp.json](integrations/mcp.json) vào cấu hình. Dùng `MCP: List Servers` để khởi động và kiểm tra trạng thái. Bật các công cụ DevMemory trong chế độ Agent.

**Codex CLI hoặc extension dùng cấu hình Codex** — Thêm [đoạn TOML](integrations/codex.toml) vào `~/.codex/config.toml` nếu chưa có mục này. Nếu đã cài Codex CLI, có thể đăng ký bằng lệnh sau thay cho chỉnh TOML.

```bash
codex mcp add devmemory --url http://127.0.0.1:8765/mcp
codex mcp list
```

Khởi động lại phiên agent. Gộp nội dung [AGENTS.md](integrations/AGENTS.md) vào hướng dẫn của từng repo đang làm. Giữ lại quy tắc sẵn có. Với client không đọc AGENTS.md, thêm các quy tắc đó vào mục chỉ dẫn của client. Agent quyết định gọi công cụ theo chỉ dẫn và quyền đã cấp. Hãy kiểm tra ghi chú đầu tiên trước khi dựa vào tính tự động.

Thử yêu cầu trong dự án đã đăng ký

> Dùng memory_get_project để xác định dự án hiện tại, đọc luồng đăng nhập từ giao diện đến backend. Tra cứu ghi chú cũ trước, sau đó dùng memory_save để cập nhật flow login với tên file và bằng chứng đã đối chiếu. Không lưu câu hỏi của tôi.

## Nhiều repo, một dự án

Mở `config/projects.yaml`, thêm dự án như trong [file mẫu](config/projects.example.yaml). Dùng ID chữ thường ASCII, số, gạch dưới hoặc gạch ngang, tối đa 64 ký tự. Đặt ID trong dấu nháy nếu trùng từ khóa YAML như `on`. Dùng đường dẫn tuyệt đối phía máy chạy client. Cấu hình được đọc lại theo yêu cầu. Khi hai thư mục lồng nhau, thư mục khớp sâu nhất được chọn. Hai repo của ERP có thể cùng ghi vào `vault/Projects/erp/`. Nếu muốn chia sẻ kiến thức, tạo thêm dự án `shared` và chỉ lưu bản đã loại bỏ thông tin riêng.

| Công cụ | Chức năng |
|---|---|
| memory_get_project | Khớp thư mục workspace với project ID |
| memory_search | Tìm kiếm kết hợp, hoặc dùng semantic=false để chỉ tra từ khóa |
| memory_get | Lấy toàn văn và hash hiện tại |
| memory_save | Tạo mới hoặc cập nhật một bug, flow, architecture, rule |
| memory_resolve_bug | Ghi nguyên nhân, bản sửa, kết quả kiểm thử và chuyển bug sang fixed |
| memory_check_stale | So sánh danh sách file do client cung cấp với các ghi chú liên quan |
| memory_reindex | Đồng bộ Markdown và tạo vector cho tối đa 16 đoạn mỗi lần |

Container không cần mount repo. Để rà soát kiến thức cũ, agent chạy `git diff --name-only <revision>` tại repo tương ứng và truyền danh sách vào `memory_check_stale`. Giữ cùng quy ước đường dẫn, ví dụ `api/app/Stock.php`. Kết quả là danh sách cần xem lại. Công cụ không tự phán đoán nghiệp vụ đã sai.

## Định dạng Obsidian

Ví dụ tệp `vault/Projects/erp/Bugs/stock-duplicate.md` có nội dung sau.

```markdown
---
kind: bug
key: stock-duplicate
title: Tồn kho bị trừ hai lần
status: open
files:
  - api/app/Stock.php
---
Hai worker có thể nhận cùng một phiếu. Cần tái hiện khi xử lý đồng thời.
```

| Thư mục | kind | status |
|---|---|---|
| Bugs | bug | open, fixed |
| Flows | flow | draft, verified |
| Rules | rule | draft, verified |
| Architecture | architecture | draft, verified |

Tên file trùng với key. Giữ các trường ở đầu tệp theo mẫu, có thể thêm `evidence`, `revision` (chuỗi hash Git) và `updated`. Dùng `evidence` cho trạng thái fixed hoặc verified. Trong nội dung có thể dùng liên kết Obsidian như `[[Projects/erp/Flows/stock-out]]`. Ghi chú không hợp lệ được báo trong Dashboard và bỏ qua khi tìm. Sửa thủ công thì giữ nguyên key và kind. Dùng key ổn định để tránh trùng. Cập nhật qua MCP cần `expected_hash` từ memory_get. Nếu hash đổi, đọc lại trước khi ghi.

## Dữ liệu và tài nguyên

- `vault/` là dữ liệu gốc. Sao lưu riêng Vault và `config/projects.yaml` ở nơi riêng tư. Các thư mục vault, models, data, cấu hình thật và .env bị loại khỏi Git. Không dùng git add -f với dữ liệu này. SQLite chứa bản sao nội dung và vector trên đĩa, không mã hóa.
- Không có bảng prompt hoặc nhật ký hội thoại. Ứng dụng lọc một số mẫu bí mật phổ biến nhưng không thể tự phát hiện hết dữ liệu nhạy cảm trong nội dung tự do. Ghi chú trả về cho agent có thể được gửi đến nhà cung cấp AI của bạn.
- Chỉ dùng trên máy cá nhân tin cậy. Cổng Docker bind vào 127.0.0.1, kiểm tra Host và Origin. Không có đăng nhập. Tiến trình local có thể gọi mọi dự án bằng ID. Không mở cổng ra mạng, không triển khai như dịch vụ dùng chung cho nhiều người.
- Docker Compose cấu hình 1 GiB và 2 CPU, mức thực tế phụ thuộc hỗ trợ cgroup của máy. Worker ONNX khởi động khi cần và thoát sau 120 giây nhàn rỗi. Đổi EMBEDDING_IDLE_TIMEOUT trong .env rồi chạy `docker compose up -d`. Một worker xử lý tuần tự, tìm kiếm đầu tiên có thể chậm.
- [Model ONNX](https://huggingface.co/Xenova/multilingual-e5-small) và tokenizer tải khoảng 130 MiB, xác minh SHA-256. E5 tạo vector 384 chiều. Tìm kiếm kết hợp thứ hạng BM25 và khoảng cách cosine trên từng dự án. Với kho lớn, kết quả ngữ nghĩa có thể chưa đầy đủ cho đến khi `pending` bằng 0. Các ghi chú được đồng bộ khi đọc hoặc tìm. Để dựng lại, gọi memory_reindex với rebuild=true **một lần**, sau đó lặp với rebuild=false khi còn pending và model sẵn sàng.
- Không chạy nhiều bản server cùng ghi vào một Vault. Sử dụng `docker compose stats --no-stream` hoặc `docker stats --no-stream` để xem tài nguyên. Dịch vụ tự khởi động lại theo `unless-stopped` khi Docker được bật.

## Vận hành và kiểm thử

```bash
docker compose ps
docker compose logs --tail 50
docker compose down
docker compose up -d --wait
```

Nếu báo lỗi quyền, kiểm tra DM_UID và DM_GID trong .env có khớp với chủ sở hữu thư mục data, vault, config và models hay không. Với Docker rootless có ánh xạ UID, sử dụng UID/GID bên trong container tương ứng với tài khoản sở hữu thư mục trên host.

Kiểm thử độc lập với dữ liệu cá nhân bằng Python 3.12

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt pytest
.venv/bin/python -m pytest -q
```

Bài kiểm thử ONNX dùng model thật khi đã tải đủ file. Các bài kiểm thử còn lại chạy được khi chưa tải model.
