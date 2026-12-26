# DevAgent

Một skill điều phối trong IDE và một engine theo dõi quy trình trên DevMemory. Chạy thử với một yêu cầu khảo sát trước khi cho phép chỉnh sửa.

## Cài đặt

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
