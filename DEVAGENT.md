# DevAgent

Chọn Standalone để điều phối trên máy cá nhân hoặc MCP để dùng bộ nhớ và quyền truy cập của nhóm.

## Antigravity Standalone

Cài một lần từ repo DevMemory trên Linux/macOS với Python 3.11 trở lên. Cần mạng để tải thư viện lần đầu. Trình cài dùng uv nếu có, nếu không dùng venv và pip. Không cần chạy DevMemory Server, cài Codex CLI hay cấu hình MCP.

```sh
python3.12 scripts/ai_hub.py install --agent standalone
python3.12 scripts/ai_hub.py status --agent standalone
```

Nếu đã có môi trường Python 3.12, dùng trực tiếp `.venv312/bin/python` thay cho `python3.12`. Sau khi cài, mở lại Antigravity, chọn thư mục dự án và thử từng yêu cầu trong chat.

```text
/dev analyze Giải thích luồng đăng nhập, chỉ đọc code
/dev guided Thêm kiểm tra email và test hồi quy
/dev status
/dev resume <ID>
/dev usage <ID>
```

- Workflow toàn cục ở `~/.gemini/antigravity/global_workflows/dev.md` và `~/.gemini/config/workflows/dev.md` để hỗ trợ các bố cục cấu hình khác nhau. Nếu thiếu lệnh, kiểm tra mục Workflows → Global trong IDE và xung đột với workflow cùng tên của project. Có thể yêu cầu IDE đọc trực tiếp `~/.devagent/skills/dev/SKILL.md` với chế độ Standalone.
- Runtime và skills được sao chép vào `~/.devagent`. Không cần kích hoạt venv trong từng project. Kiểm tra từ terminal bằng `~/.devagent/bin/devagent status`. IDE vẫn cần quyền đọc thư mục này và chạy lệnh. Việc phân công subagent phụ thuộc khả năng và quyền của IDE.
- SQLite lưu phiên ở `~/.devagent/data/workflow.db`, phân biệt theo đường dẫn gốc Git đã chuẩn hóa hoặc thư mục hiện tại nếu không dùng Git. Đổi đường dẫn hay worktree sẽ tạo phạm vi khác. Không đồng bộ lịch sử với server. Chỉ lưu tóm tắt kỹ thuật không chứa bí mật. Mục usage đo JSON theo cl100k_base, không thể hiện số token Gemini tính vào gói Pro.
- Khi cần duyệt, đọc kỹ kế hoạch và chạy `~/.devagent/bin/devagent approve ID VERSION` trong terminal tại dự án. Nếu cần review thủ công, kiểm tra diff và test rồi chạy `~/.devagent/bin/devagent review ID VERSION TASK accept` hoặc thay `accept` bằng `reject`. Quay lại chat với `/dev resume ID`. Đây là xác nhận trên cùng tài khoản máy. Dùng MCP nếu cần xác thực người duyệt độc lập.
- Chạy lại lệnh install để cập nhật. Nếu gặp file tự sửa, trình cài giữ nguyên và báo đường dẫn để bạn đối chiếu. Gỡ riêng bằng `python3.12 scripts/ai_hub.py uninstall --agent standalone`. Dữ liệu, venv và file tự sửa được giữ lại.

### Theo dõi tiến độ

Gõ `/dev status` hoặc `/dev dashboard` để xem bảng của phiên có sự kiện mới nhất trong project. Thêm ID đầy đủ để chọn một phiên cụ thể. Workflow yêu cầu IDE gửi ảnh chụp trạng thái dạng văn bản khi chuyển bước. Khả năng hiển thị giữa lượt phụ thuộc IDE.

Để theo dõi liên tục, mở terminal tại project và chạy trước khi gửi yêu cầu.

```sh
~/.devagent/bin/devagent dashboard --watch
```

Dùng `dashboard ID --watch` để cố định phiên. Nhấn Ctrl+C chỉ dừng theo dõi. Bảng kiểm tra mỗi giây, không ghi thêm sự kiện hoặc token usage. Branch là nhánh hiện tại. Mode là luồng thực tế sau khi tự chọn. Progress tính theo số bước đã hoàn tất. Workers đếm task có lease còn hạn, không xác nhận số tiến trình AI. Running là trạng thái đã lưu, không phải tín hiệu IDE còn kết nối.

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
