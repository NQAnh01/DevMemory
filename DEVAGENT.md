# DevAgent

Chọn Standalone để điều phối trên máy cá nhân hoặc MCP để dùng bộ nhớ và quyền truy cập của nhóm.

## Antigravity Standalone

Cần Git, Bash, Python 3.11+ và venv hoặc uv trên Linux/macOS. Dừng các worker đang chạy rồi cài một lần từ repo DevMemory trên branch `feature/agents`.

```bash
./devagent.sh install
```

Script sao lưu và dọn các bản AI Hub global cũ được nhận diện ở đường dẫn mặc định (kể cả Codex và Claude), tạo lại môi trường riêng, cài 5 workflow và thêm PATH cho Bash/Zsh. Dùng `./devagent.sh install --dry-run` để xem trước. Giữ bản sao trong `~/.config/ai-hub/backups/`. Nếu muốn giữ cả các tích hợp AI Hub cũ, dùng `python3.12 scripts/ai_hub.py install --agent standalone` và tự cấu hình PATH.

Mở lại terminal và IDE. Gõ `/dev` để xem menu, hoặc nói yêu cầu trực tiếp. Không cần mở trình duyệt, chạy DevMemory Server hay kích hoạt venv.

| Lệnh IDE | Cách dùng |
|---|---|
| `/dev` | Ví dụ `/dev Sửa lỗi đăng nhập khi hết hạn phiên` |
| `/dev-plan` | Phân tích, hỏi thêm, lập kế hoạch |
| `/dev-review` | Review thay đổi và đề xuất kiểm thử |
| `/dev-status` | Tiến độ, lịch sử, usage hoặc tiếp tục phiên |
| `/dev-settings` | Xem cấu hình và hướng dẫn mở cài đặt terminal |

Tất cả mode cũ còn dùng được dưới dạng `/dev fix`, `/dev sandbox`, `/dev resume ID`, v.v. Những alias như `/dev-fix` đã được thu gọn. Workflow riêng đã sửa được giữ nguyên nên danh sách thực tế có thể dài hơn.

### Terminal và chạy nền

- `devagent` mở dashboard tự cập nhật. Ctrl+C chỉ đóng màn hình theo dõi.
- `devagent settings` mở cài đặt dạng chữ trong dự án hiện tại. Native dùng AI trong IDE. Thêm model qua mục 4 trước khi bật Hybrid miễn phí hoặc cấu hình riêng từng vai trò. Mục 5 gán nhanh một model API cho bốn vai trò cần cho lệnh run. Không nhập khóa trong chat. Dùng keyring hoặc biến môi trường.
- `devagent update` cập nhật từ bản clone đã cài, cần giữ nguyên vị trí clone và branch feature/agents sạch. Nếu di chuyển repo, chạy lại lệnh cài. Luôn đợi các job kết thúc trước khi cập nhật.
- `devagent run "Sửa phép cộng" --background --file calc.py --test python -m unittest discover -s tests` chạy một task nền, cần Git sạch, Docker, image và các model API đã cấu hình như phần dưới. `devagent jobs` xem kết quả và đường dẫn log. Mỗi task có tiến trình riêng tự thoát. Nếu cần hỏi thêm, chế độ nền không có stdin và sẽ dừng, xem log để tiếp tục trong IDE. Không tự khởi động lại sau reboot. Giữ log riêng vì có thể chứa thông tin dự án.

- Workflow toàn cục ở `~/.gemini/antigravity/global_workflows/dev.md` và `~/.gemini/config/workflows/dev.md` để hỗ trợ các bố cục cấu hình khác nhau. Nếu thiếu lệnh, kiểm tra mục Workflows → Global trong IDE và xung đột với workflow cùng tên của project. Có thể yêu cầu IDE đọc trực tiếp `~/.devagent/skills/dev/SKILL.md` với chế độ Standalone.
- Runtime và skills được sao chép vào `~/.devagent`. Không cần kích hoạt venv trong từng project. Kiểm tra từ terminal bằng `~/.devagent/bin/devagent status`. IDE vẫn cần quyền đọc thư mục này và chạy lệnh. Việc phân công subagent phụ thuộc khả năng và quyền của IDE.
- SQLite lưu phiên ở `~/.devagent/data/workflow.db`, phân biệt theo đường dẫn gốc Git đã chuẩn hóa hoặc thư mục hiện tại nếu không dùng Git. Đổi đường dẫn hay worktree sẽ tạo phạm vi khác. Không đồng bộ lịch sử với server. Chỉ lưu tóm tắt kỹ thuật không chứa bí mật. Mục usage đo JSON theo cl100k_base, không thể hiện số token Gemini tính vào gói Pro.
- Khi cần duyệt, đọc kỹ kế hoạch và chạy `~/.devagent/bin/devagent approve ID VERSION` trong terminal tại dự án. Nếu cần review thủ công, kiểm tra diff và test rồi chạy `~/.devagent/bin/devagent review ID VERSION TASK accept` hoặc thay `accept` bằng `reject`. Quay lại chat với `/dev resume ID`. Đây là xác nhận trên cùng tài khoản máy. Dùng MCP nếu cần xác thực người duyệt độc lập.
- Chạy lại lệnh install để cập nhật. Nếu gặp file tự sửa, trình cài giữ nguyên và báo đường dẫn để bạn đối chiếu. Gỡ riêng bằng `python3.12 scripts/ai_hub.py uninstall --agent standalone`. Dữ liệu, venv và file tự sửa được giữ lại.

### Dọn AI Hub cũ và cài lại Standalone

Dùng khi muốn bỏ các tích hợp AI Hub global cũ cho Claude Code, Codex và Antigravity. Nếu chỉ cần cập nhật Standalone, dùng lệnh install ở trên. Đóng các phiên DevAgent, dashboard và Model Hub trước khi cài lại. Chạy bằng tài khoản thường trong Bash tại repo DevMemory.

```bash
source ./start.sh
python scripts/reinstall_standalone.py --dry-run
python scripts/reinstall_standalone.py
source ./stop.sh
~/.devagent/bin/devagent menu
```

Bước xem trước không thay đổi cấu hình. Lệnh cài sao lưu các mục sẽ thay đổi, manifest và venv Standalone vào thư mục riêng trong `~/.config/ai-hub/backups/`. Mỗi bản có `paths.json` và cây `home/` tương ứng với thư mục người dùng. Cần đủ chỗ cho bản sao và môi trường mới. Khi cài hoặc kiểm tra lỗi, script thử khôi phục các mục đã thay đổi từ bản sao. Nếu máy mất điện, dùng cây backup để phục hồi thủ công.

Script nhận diện skill và rule bằng manifest hoặc nội dung khớp bản phân phối. Giữ các skill cũ đã tự sửa. Trong `GEMINI.md` và `AGENTS.md` global, chỉ xóa khối có dấu AI Hub. Nếu gặp file riêng trùng đích Standalone, script dừng để bạn kiểm tra. Không dọn cấu hình trong repo, dữ liệu `~/.devagent/data/` hay khóa API. Khởi động lại Antigravity sau khi cài.

### Theo dõi tiến độ

Gõ `/dev status` hoặc `/dev dashboard` để xem bảng của phiên có sự kiện mới nhất trong project. Thêm ID đầy đủ để chọn một phiên cụ thể. Workflow yêu cầu IDE gửi ảnh chụp trạng thái dạng văn bản khi chuyển bước. Khả năng hiển thị giữa lượt phụ thuộc IDE.

Để theo dõi liên tục, mở terminal tại project và chạy trước khi gửi yêu cầu.

```sh
~/.devagent/bin/devagent dashboard --watch
```

Dùng `dashboard ID --watch` để cố định phiên. Nhấn Ctrl+C chỉ dừng theo dõi. Bảng kiểm tra mỗi giây, không ghi thêm sự kiện hoặc token usage. Branch là nhánh hiện tại. Mode là luồng thực tế sau khi tự chọn. Progress tính theo số bước đã hoàn tất. Workers đếm task có lease còn hạn, không xác nhận số tiến trình AI. Running là trạng thái đã lưu, không phải tín hiệu IDE còn kết nối.

### Menu và lệnh gợi ý

Các ví dụ viết tắt `devagent` tương ứng với `~/.devagent/bin/devagent`.

Gõ `/dev` hoặc `/dev help` để IDE hiển thị 5 lựa chọn từ `devagent menu` kèm gợi ý theo Git và phiên đang mở. Trả lời bằng số trong cùng chat. Dropdown phụ thuộc IDE.

### Code và chạy test cách ly

Cần Git sạch có commit, Docker daemon khả dụng và image Linux đáng tin cậy có /bin/sh, tar và sẵn dependencies của project. Cài image một lần trước khi dùng. Ví dụ Python chỉ dùng thư viện chuẩn:

```sh
docker pull python:3.12-slim
~/.devagent/bin/devagent menu
```

Trong chat thử `/dev sandbox Sửa hàm cộng trong calc.py. Chạy python -m unittest discover -s tests bằng python:3.12-slim. Dùng Native IDE.` Thay tên file và lệnh test cho đúng dự án. Không gửi lệnh test do model tự nghĩ ra nếu chưa kiểm tra. Chọn một bộ test đáng tin cậy ngoài phạm vi chỉnh sửa.

Trong bước execute, IDE dùng CLI sau khi claim. Ví dụ giao một task cho coding worker đã cấu hình trong Model Hub:

```sh
~/.devagent/bin/devagent sandbox RUN_ID --task T1 --file calc.py \\
  --image python:3.12-slim --test python -m unittest discover -s tests <<'JSON'
{"lease":"LEASE_FROM_CLAIM"}
JSON
```

Thêm `--native` trước `--test` để IDE tự viết nội dung, gửi qua stdin dạng `{"lease":"…","files":{"calc.py":"def add(x,y): return x+y\\n"}}`. Cách này không gọi API ngoài. Worker remote nhận toàn bộ nội dung file được chỉ định, kế hoạch, mục tiêu và tiêu chí. Chỉ dùng khi được phép gửi các dữ liệu này. Mỗi `--file` là một file văn bản kết thúc bằng xuống dòng, có thể thêm mới, không xóa hoặc đổi tên. Tổng context của các file dưới 40.000 ký tự. Không truyền key qua tham số, lệnh hoặc brief.

Worker tạo bản sửa trong bộ nhớ và chép bản Git đã sửa vào tmpfs của container mới. Không gắn thư mục host, không cấp quyền root, không có mạng, tối đa 1 CPU, 512 MiB RAM và 128 tiến trình. Giới hạn snapshot Git 128 MiB, log 2 MB/lượt và thời gian mặc định 120 giây/lượt. Bỏ qua symlink, submodule, file bị loại khỏi git archive và một số tên file nhạy cảm. Không có cơ chế quét bí mật nào bảo đảm tuyệt đối. Docker dùng chung kernel với host. Chỉ dùng image đáng tin cậy. Không tự chạy test trên host nếu thiếu Docker.

Khi test lỗi, coding worker có thể thử lại tối đa 2 lần với model khó đã gán nếu dùng auto. Không gửi log test tự động cho API. Native chỉ chạy một lần cho mỗi đề xuất. `sandbox` kiểm tra lease và trả về patch riêng, không đóng task, không thay đổi checkout. IDE cần review, áp dụng đúng scope nếu được phép và hoàn thành các bước evidence như bình thường. Chi tiết trong [hướng dẫn worker](skills/dev/references/isolation.md).

### Chạy không cần IDE

Cấu hình Hybrid trong dự án, gán model API cho Analyst, Planner, Reviewer và Developer. Không cần mở UI liên tục. Ví dụ với một task rủi ro thấp:

```sh
~/.devagent/bin/devagent run "Sửa phép cộng" --mode dev \\
  --file calc.py --image python:3.12-slim \\
  --test python -m unittest discover -s tests
```

`--mode quick` là mặc định. `--mode dev` đi qua 9 bước, dùng đồ thị import và hỏi tại terminal nếu cần. Mỗi lượt giải quyết một task đã xác định phạm vi. Task rủi ro hoặc không rõ cần chuyển sang guided. Đặt mọi tùy chọn trước `--test`, lặp `--file` để thêm file. Dùng `--free-only` để tránh model được khai trả phí. Cần kiểm tra giá với nhà cung cấp. Xem trạng thái bằng `dashboard --watch` trong terminal khác.

Sau khi review API chấp nhận và container mới kiểm tra lại, completed xác nhận patch đã qua lệnh kiểm tra trong sandbox. Không đồng nghĩa với đã merge, đã deploy hay người khác đã duyệt. Kiểm tra nội dung và log tại `~/.devagent/job-*/`, đối chiếu base với HEAD. Chỉ áp dụng patch đã review bằng `git apply --check /path/to/changes.patch` rồi `git apply /path/to/changes.patch`.

### Phụ thuộc, quota, usage và đồng bộ

- `devagent impact` xuất đồ thị tĩnh từ các file Git quản lý. `devagent impact app/workflow/engine.py` liệt kê import trực tiếp và file phụ thuộc bắc cầu. Hỗ trợ AST Python và import tương đối phổ biến JS/TS/JSX/TSX/Vue. Có thể bỏ sót alias, import động hoặc file lớn. Xem trường skipped. Không kết luận không có ảnh hưởng chỉ vì đồ thị trống.
- Tab Provider hiển thị snapshot quota gần nhất nếu API trả header X-RateLimit-Remaining-Requests hoặc X-RateLimit-Remaining-Tokens. Đây là hạn mức theo cửa sổ của provider, không phải số dư thanh toán.
- `devagent import-usage ID usage.json` nhập số liệu có sẵn từ IDE đã quy đổi sang mảng JSON, ví dụ `[{"run":"ID","event":"unique-1","phase":"analyze","input_tokens":100,"output_tokens":20}]`. Dùng số thực từ báo cáo gốc, mỗi sự kiện một lần, ID sự kiện duy nhất trong dự án. `devagent usage ID` tách host_imported, model_api và token JSON. Không thể tự xác định mức dùng Gemini Pro nếu IDE không cung cấp.
- Để chia sẻ ghi chú giữa hai máy, chạy `devagent notes add "Quy ước đã kiểm tra"` rồi `devagent notes sync ~/Shared/DevAgent/project-A`. Trên máy kia vào đúng project và chạy sync với thư mục tương ứng do bạn đồng bộ qua ổ chia sẻ. `devagent notes list` đọc ghi chú. Chọn thư mục riêng cho từng project, chỉ dùng vị trí tin cậy. Đồng bộ hai chiều dạng thêm mới, ghi chú dạng văn bản rõ, không chia sẻ khóa, SQLite, lịch sử, lease hay tự động thực thi nội dung. Không đồng bộ xóa.

## Model Hub và Jev

Ưu tiên `devagent settings` trong dự án đích. Nếu muốn dùng lại giao diện web cũ, chỉ khi đó mới chạy lệnh sau.

```sh
~/.devagent/bin/devagent hub ui
```

Mở URL riêng được in trong terminal. UI chỉ lắng nghe trên 127.0.0.1 với cổng ngẫu nhiên. Không gửi URL chứa token cho người khác. Dùng Ctrl+C sau khi cấu hình xong. Các worker không cần UI hoặc DevMemory Server chạy nền. Nếu IDE và terminal ở hai máy hoặc container khác nhau, chúng phải dùng cùng HOME và đường dẫn project để thấy cùng cấu hình.

### Thiết lập

1. Trong **Thêm provider**, tạo từng model. Chọn mẫu FPT AI Factory, OpenCode Zen, OpenRouter, Ollama, OpenAI hoặc nhập Base URL hỗ trợ OpenAI Chat Completions. Ví dụ FPT dùng `https://token-api.fpt.ai/v1` và ID `Qwen4-35B-A3B`. Xác minh lại ID, quyền gọi API từ bên ngoài, đơn giá và quota trên tài khoản của bạn. Dùng **Tìm model** sau khi lưu nếu provider hỗ trợ GET /models. **Test** gọi API thật với dữ liệu mẫu và kiểm tra kết quả chat/JSON.
2. Dùng khóa trong kho khóa hệ điều hành hoặc nhập tên biến môi trường như `DEVAGENT_FPT_KEY`. Nếu không có keyring được hỗ trợ, dùng biến môi trường được cấp cho cả IDE và terminal. Không dán khóa vào chat. Dữ liệu SQLite ở `~/.devagent/data/hub.db` chỉ giữ tham chiếu khóa, cấu hình và thống kê. Xóa model trong UI để xóa khóa khỏi kho. Gỡ Standalone giữ nguyên dữ liệu.
3. Nếu muốn AI chọn model code, thêm mẫu **TypeSafe Jev** với `jev-latest` và khóa TypeSafe. Mẫu mặc định đọc `TYPESAFE_API_KEY`. Jev sử dụng [API System One Choice](https://docs.typesafe.ai/introduction/quickstart) riêng. Chỉ khai miễn phí khi đã xác minh cả giới hạn và việc tự chuyển sang tính phí.
4. Mở **Phân công agent**. Bật Hybrid, chọn Jev nếu cần và gán model theo bảng dưới. Đặt ngân sách dự án theo USD/ngày UTC. Mức 0 chặn cả Test và worker trả phí, bao gồm Jev nếu có phí. Lưu phân công. Model dùng chung trên máy, quyền gửi dữ liệu chỉ áp dụng cho dự án đang mở. Sửa thông số model sẽ bỏ gán model ở các dự án liên quan.
5. Kiểm tra `~/.devagent/bin/devagent hub config`. Mở chat mới và thử `/dev guided Thêm kiểm tra trường email và test hồi quy`. Theo dõi bằng `~/.devagent/bin/devagent dashboard --watch`. Mục **Lịch sử API** có 100 lần gọi gần nhất của dự án, gồm quyết định và độ tin cậy của Jev. Lệnh `usage ID` tách riêng `model_api` và token JSON của workflow.

| Vai trò | Cách gán |
|---|---|
| Developer, Backend, Frontend | Chọn model miễn phí cho code dễ và model mạnh cho code khó. Gán cùng model cho cả hai cột nếu muốn cố định |
| Explorer, Analyst, Architect, Planner, Splitter | Mỗi vai trò chỉ dùng một model. Jev không tham gia |
| Test_writer, Tester, Reviewer, Verifier, Documentation | Mỗi vai trò chỉ dùng một model. IDE thực thi lệnh test thật và kiểm tra bằng chứng |
| Điều phối và các ô Native IDE | IDE xử lý trực tiếp |

### Cách chọn model code

- CLI chỉ gọi Jev khi Hybrid được bật, có hai model code khác nhau, đã nhận task với lease hợp lệ và không chỉ định thủ công. Jev nhận mục tiêu, tiêu chí, số đường dẫn, rủi ro và dấu hiệu phụ thuộc. Jev không nhận brief chứa code hay danh sách tên file. Giữ mục tiêu và tiêu chí không chứa bí mật.
- Jev trả về easy hoặc hard. Khi độ tin cậy dưới 70%, không có Jev hoặc API quyết định lỗi, CLI dùng quy tắc cục bộ. Nhiều đường dẫn, quan hệ phụ thuộc hai chiều trong kế hoạch, hơn ba tiêu chí, yêu cầu review độc lập, rủi ro cao hoặc sửa lại được coi là khó. Jev không hạ mức với task rủi ro hoặc sửa lại. Đây là ước lượng từ kế hoạch và thông tin đầu vào, worker sandbox bổ sung tín hiệu liên kết import trực tiếp giữa các file được chọn.
- Khi code dễ, ưu tiên model đã đánh dấu miễn phí. Chỉ chuyển sang lựa chọn dự phòng khi chạm giới hạn RPM, HTTP 429 hoặc đang chờ quota. Vai trò cố định dừng nếu lỗi. Nếu không muốn dùng model trả phí, để ngân sách bằng 0 hoặc yêu cầu `/dev --free-only`. Tùy chọn này bỏ qua Jev. Tiền dự phòng tính từ độ dài yêu cầu, giới hạn đầu ra và đơn giá nhập tay, sau đó đối soát theo usage nếu có. Hạn mức cục bộ không bảo đảm trần hóa đơn của nhà cung cấp.
- `hub route developer --run ID --task T1` xem trước mà không gọi mạng. Nếu có `jev_pending`, quyết định thực hiện khi chạy `hub work`. Với code có thể chỉ định `--difficulty easy`, `--difficulty hard` hoặc `--model REGISTRY_ID` lấy từ `hub status`. CLI chỉ chấp nhận model đã gán cho vai trò. Xem [giao thức cho IDE](skills/dev/references/model-hub.md).
- Lệnh hub work chỉ gửi brief được cung cấp và thông tin task cần thiết. Kết quả là đề xuất, không tự chạy lệnh hoặc ghi file. IDE chịu trách nhiệm kiểm tra, áp dụng thay đổi, chạy test và báo cáo. Bộ lọc bí mật không nhận diện mọi loại dữ liệu. Chỉ bật Hybrid khi chính sách dự án cho phép chia sẻ với các provider đã chọn. Native là mặc định.

## Cài đặt qua DevMemory Server và MCP

1. Chạy DevMemory từ cùng phiên bản mã. Nếu dùng Docker Compose, xây lại image bằng `docker compose up -d --build`. Giữ volume dữ liệu hiện có. Sao lưu trước khi nâng cấp.
2. Kết nối MCP theo [README](README.md). Cấp quyền ghi trên dự án cho tài khoản tạo phiên, kể cả khi chỉ khảo sát vì hệ thống vẫn lưu tiến độ. Không cần API key model riêng cho server.
3. Từ thư mục DevMemory, chạy các lệnh bên dưới. Bỏ `--agent codex` để cài cả Claude Code và Antigravity. Trình cài giữ nguyên các file người dùng đã sửa và báo xung đột. Khởi động lại IDE sau khi cài.

```sh
python scripts/ai_hub.py install --agent codex
python scripts/ai_hub.py status --agent codex
```

4. Mở repo nghiệp vụ đã đăng ký. Kiểm tra MCP có workflow_start, workflow_status, workflow_submit. Dùng trigger văn bản `dev` ở đầu tin nhắn, hoặc chọn skill dev của IDE (ví dụ `$dev` trên Codex). Chỉ dùng `/dev` nếu host có hiển thị slash command. Không cần sửa repo nghiệp vụ để đăng ký skill.
5. Trong **Kho kiến thức**, chọn dự án rồi nhấn **DevAgent**. Chọn phiên để xem quyết định, nhiệm vụ, người thực hiện, bằng chứng, thời gian và số lần sửa. Chủ phiên dùng cùng tài khoản web để duyệt đúng phiên bản. Sau khi duyệt, quay lại IDE và gõ `dev resume <id>`. Làm mới trang để xem tiến độ mới.

## Ví dụ

```text
dev discover Tôi muốn bổ sung nghiệp vụ hoàn tiền
dev plan Xuất kết quả tìm kiếm ra CSV
dev --guided Thêm bộ lọc trạng thái
dev fix Lỗi mất bộ lọc khi chuyển trang
dev review
dev status
dev history <id>
dev pause <id>
dev resume <id>
dev stop <id>
```

| Lệnh sau dev | Hành vi |
|---|---|
| Không chỉ định hoặc --auto | IDE phân loại yêu cầu, chọn luồng thích hợp |
| analyze, discover, plan | Dừng ở phân tích, đặc tả hoặc kế hoạch. Muốn triển khai kế hoạch đã đóng dùng dev implement kèm ID để xác nhận lại trong phiên mới |
| audit, review, verify | Chỉ kiểm tra. Verify cần kết quả chạy kiểm thử |
| quick | Một thay đổi nhỏ, bỏ vòng hỏi khi đã rõ. Chuyển sang luồng đầy đủ nếu phát hiện rủi ro |
| guided | Duyệt kế hoạch và duyệt chuyển nhiệm vụ trên web |
| fix, refactor | Tái hiện lỗi hoặc lập mốc hành vi trước khi thay đổi |
| status, history | Xem phiên hoặc 100 sự kiện gần nhất |
| pause, resume, stop | Tạm dừng, tiếp tục sau khi kiểm tra workspace, hoặc hủy vĩnh viễn phiên. Các lệnh này không tự hủy tiến trình hệ điều hành |

## Cơ chế kiểm soát

- [Cấu hình YAML](app/workflow/flows.yaml) nằm trong image. Đổi cấu hình cần khởi động lại server. Thứ tự bước được chụp khi tạo phiên. Giới hạn mặc định là hai Worker mỗi phiên, quyền nhận việc 30 phút, tối đa hai vòng sửa mỗi task.
- Mỗi lần ghi phải gửi đúng version. Trùng phiên bản thì đọc lại trạng thái trước khi thử tiếp. SQLite lưu trong data/workflow.db riêng với chỉ mục và checkpoint cá nhân cũ. Lưu cả file này khi sao lưu. Dữ liệu phiên là thông tin chia sẻ với người đọc dự án, không tự hết hạn. Không gửi prompt, mã nguồn, bí mật, log hay URL có thông tin đăng nhập.
- Kế hoạch rủi ro cao cần chủ phiên duyệt qua web và tài khoản có quyền ghi khác review. Khi làm một mình, phiên này sẽ chờ người duyệt độc lập. Phiên rủi ro thấp có thể dùng cùng tài khoản, cần nói rõ mức kiểm chứng thực tế. Thay đổi phạm vi dùng revise và chốt lại trước khi tiếp tục. Phiên bị blocked không tự thử lại. Điều tra nguyên nhân rồi lập lại kế hoạch hoặc tạo phiên kế tiếp.
- IDE đánh giá nghiệp vụ và mức rủi ro, thực thi lệnh, mở Subagent khi được phép, dừng Worker, ghép thay đổi và kiểm thử. Server kiểm tra dữ liệu khai báo, không truy cập máy lập trình viên, không tự chạy LLM và không chứng thực việc thực thi từ xa. Không mở rộng quyền của runtime. Không cấp quyền tự commit, push hoặc triển khai.
- File claim là kiểm tra logic theo đường dẫn cùng dự án. Dùng đường dẫn tương đối từ repo gốc, không glob. Nên tách Worktree sạch cho từng Worker. Nếu không thể tách hoặc runtime không hỗ trợ, chạy tuần tự. Không tiếp tục sửa sau khi lease hết hạn. Dùng sandbox nếu cần giới hạn ghi ở mức hệ điều hành.
- So khớp bằng chứng với phiên bản được review. Nhiều task cần dấu vân tay từng file và chạy kiểm tra tích hợp trên cùng base. Các file bị Git bỏ qua, submodule và symlink cần đánh giá riêng. Không coi test bị skip là đạt. Số token và chi phí phụ thuộc runtime, chưa được thu cho từng workflow.

## CLI tùy chọn

Helper yêu cầu Python 3.11+ và Git. Chạy từ repo đang làm việc. Dùng đường dẫn tới bản cài skill tương ứng.

```sh
D="$HOME/.agents/skills/dev"
python "$D/devagent.py" doctor
python "$D/devagent.py" snapshot --base HEAD
python "$D/devagent.py" check --scope app --scope tests -- python -m pytest -q
```

`worktree` tạo checkout detached từ HEAD sạch ở thư mục tạm và trả đường dẫn. Kiểm tra thay đổi và tích hợp thủ công trước khi dọn. `check` chạy lệnh do bạn lựa chọn, trả JSON và exit code, phát hiện thay đổi ngoài phạm vi trước và sau khi chạy. Không dùng lệnh từ dữ liệu chưa tin cậy.

Client workflow.py đọc DEVMEMORY_MCP_TOKEN từ môi trường và DEVMEMORY_MCP_URL (mặc định http://127.0.0.1:8765/mcp, ngoài loopback cần HTTPS). Chỉ cấu hình trong phiên terminal tin cậy. Không đưa token vào câu lệnh hay môi trường chạy test của repo khác.

```sh
echo '{"title":"Review export","mode":"audit"}' | python "$D/workflow.py" start demo
python "$D/workflow.py" status demo
python "$D/workflow.py" history demo RUN_ID
echo '{"version":1,"action":"pause","summary":"Pause for handoff"}' | python "$D/workflow.py" submit demo RUN_ID
```

[Chi tiết giao thức](skills/dev/references/protocol.md) · [Quyền và vai trò](skills/dev/references/roles.md) · [Kiểm thử](tests/test_workflow.py)

## Theo dõi token từng bước

Gõ `dev usage <id>`, mở phiên trên trang DevAgent hoặc chạy `python "$D/workflow.py" usage demo RUN_ID`. MCP cung cấp `workflow_usage(project,run)`. Dữ liệu mới được ghi vào bảng workflow_usage trong workflow.db hiện có, không cần xóa DB. Phiên cũ không có số liệu hồi tố.

Bảng cộng token của đối số chuẩn hóa (gồm giá trị mặc định) và kết quả JSON gọn cho từng bước và loại thao tác thành công của workflow_start, workflow_submit và workflow_status có ID. Dùng bộ mã hóa cl100k_base ngoại tuyến. Không lưu bản sao nội dung trao đổi cho việc đo. Không tính JSON-RPC, lượt lỗi, tra cứu chi phí, web, công cụ memory, suy luận model, lịch sử chat, token cache hay lượt của Subagent ngoài MCP. Đây là ước lượng dung lượng trao đổi, không thể dùng để suy ra hóa đơn.

Dùng `--compact` với CLI hoặc `compact=true` với MCP để chỉ nhận bước kế, phiên bản và task đủ điều kiện. Mã lease chỉ xuất hiện lúc claim. Giữ trong phiên của Worker, không ghi vào log chung. Gọi release kèm lease và nội dung bàn giao trước khi đổi Worker. Khi mất mã, chờ hết hạn hoặc nhờ chủ phiên tạm dừng rồi mở lại sau khi kiểm tra workspace.

Khi gọi trực tiếp pytest hoặc python -m pytest qua helper check, công cụ kiểm báo cáo JUnit XML tạm. Nếu có ca bị bỏ qua, helper trả skipped và mã thoát khác 0 dù pytest trả 0. Với runner khác cần đọc kết quả trực tiếp. Bằng chứng được nộp qua MCP vẫn do client cung cấp.

## Kiểm thử Codex CLI thật trên DevMemory

Dùng Python 3.11+, Git, Codex CLI đã xác thực và môi trường Python có requirements cùng pytest. Để trống cổng loopback 8765. Lệnh dưới dùng quota model, tạo worktree detached từ HEAD và giữ lại worktree để xem diff. Chỉ chạy trên máy tin cậy. CLI cần hỗ trợ multi_agent_v2, xuất JSON và ghi rollout cục bộ.

```sh
python scripts/live_devagent.py --live
```

Kịch bản khởi động server thử với DB riêng, yêu cầu Codex dùng skill dev để thêm một regression test, gọi Explorer và Reviewer riêng, chạy test và nộp kết quả. Chỉ chấp nhận phiên completed với ít nhất hai ID con có sự kiện hoàn tất, usage khả dụng và đúng phạm vi Git. Hai thread khác nhau dùng chung tài khoản không thay thế phê duyệt của hai người. Phiên bản CLI khác cấu trúc log có thể chưa được nhận diện. Không chạy lệnh này trong bộ pytest mặc định.

Có thể đọc riêng các tệp rollout JSONL **của chính phiên vừa chạy**, chỉ định phiên gốc trước, sau đó các phiên con. Không chia sẻ tệp log thô vì có thể chứa dữ liệu nhạy cảm.

```sh
python skills/dev/codex_usage.py RUN_ID ROOT.jsonl EXPLORER.jsonl REVIEWER.jsonl
```

Bộ đọc lấy chênh lệch total_token_usage tích lũy. Cột total là toàn thread, gồm cả khởi động và trao đổi sau cùng. Dùng thread mới dành riêng cho mỗi lần kiểm thử. Không cộng thêm cached_input_tokens vào input_tokens hoặc reasoning_output_tokens vào output_tokens. Không cộng mặc định tổng của các thread vì phạm vi tổng hợp phụ thuộc CLI. by_observed_phase gán chênh lệch cho bước quan sát qua phản hồi MCP, không phải hóa đơn từng bước. Nhiều mốc chuyển bước trong cùng khoảng được ghi ambiguous. Thread con thiếu mốc riêng được ghi unattributed. Khi không có dữ liệu usage, công cụ báo lỗi thay vì lấy số token JSON thay thế.

### Chẩn đoán phiên kết thúc sớm

Chạy trên máy đã thực hiện bài thử, dùng đúng hai ID trong kết quả trước. Lệnh chỉ đọc rollout cục bộ trong CODEX_HOME/sessions, không khởi động server, không dùng quota và không xuất nội dung hội thoại.

```sh
python scripts/live_devagent.py --diagnose THREAD_ID RUN_ID
```

last_observed_step là mốc cuối đọc được từ phản hồi MCP, không chứng minh bước ấy đã hoàn thành. last_message_topic_hint chỉ là gợi ý chủ đề theo từ khóa. Khi thiếu mốc, số liệu ở unattributed thuộc cả thread và không thể tách theo bước. Nếu đã xóa rollout, không thể khôi phục từ worktree. Lần chạy live mới sẽ in thêm bước, phiên bản, số task và thứ tự thao tác từ DB trước khi dọn dữ liệu tạm.
