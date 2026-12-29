# AI Hub

Rules và skills dùng chung cho Claude Code, Codex và Antigravity. Để dùng `/dev` không cần server, xem [Antigravity Standalone](../DEVAGENT.md#antigravity-standalone).

- **Rules** luôn được đọc trong mọi phiên. Rules riêng đặt trong `AGENTS.md` hoặc `CLAUDE.md` của từng dự án.
- **Skills** chỉ được đọc khi cần tới.

## Cấu trúc

```text
docs/AI-HUB.md       Hướng dẫn này
rules/               Rules chung, áp dụng cho mọi dự án
rules/optional/      Rules chỉ dùng khi cần, không tự cài
skills/<tên>/        Mỗi skill một thư mục, có SKILL.md
templates/           Mẫu rules riêng cho dự án mới
scripts/ai_hub.py    Cài, cập nhật, kiểm tra và gỡ
```

## Từ khóa

Gõ ở đầu tin nhắn.

| Từ khóa | Việc làm |
|---|---|
| `dev <yêu cầu>` | [DevAgent](../DEVAGENT.md) tự chọn workflow, lưu quyết định và tiến độ qua MCP |
| `doing task <yêu cầu>` | Phân tích → hỏi → kế hoạch → chia task → viết mã → kiểm thử → review |
| `quick task <yêu cầu>` | Viết mã → kiểm thử → review |
| `fix bug <mô tả>` | Tìm nguyên nhân → sửa → kiểm thử → review |
| `impact <thay đổi hoặc tên hàm>` | Phân tích ảnh hưởng và đề xuất kiểm thử, chỉ đọc |
| `test web <URL hoặc luồng>` | Dùng `test-task` và `playwright-skill` để kiểm tra trình duyệt, chỉ báo cáo |
| `trace <hàm, API, bảng>` | Tìm nơi gọi và tệp cần sửa |
| `review code` | Soát thay đổi chưa commit |
| `save flow <tên luồng>` | Đọc và ghi lại luồng nghiệp vụ |
| `next task` | Làm task kế tiếp |
| `resume task <tên>` | Làm tiếp việc còn dở |
| `stop task` | Dừng quy trình |

Ví dụ: `doing task Thêm quét mã QR khi nhập hàng, dùng ở màn hình Nhập kho`

## Rules

| Tệp | Nội dung |
|---|---|
| [workflow.md](../rules/workflow.md) | Từ khóa và quy trình |
| [core.md](../rules/core.md) | Cách làm việc chung |
| [security.md](../rules/security.md) | Bảo mật |
| [git.md](../rules/git.md) | Git, và ngoại lệ cho TTD Client, TTD API |
| [optional/devmemory.md](../rules/optional/devmemory.md) | Chỉ dùng cho dự án có kết nối DevMemory |

## Skills

| Nhóm | Skill | Công dụng |
|---|---|---|
| Quy trình | [analyze-task](../skills/analyze-task/SKILL.md) | 1. Phân tích yêu cầu |
| | [grill-me](../skills/grill-me/SKILL.md), [grilling](../skills/grilling/SKILL.md) | 2. Hỏi để chốt quyết định |
| | [make-plan](../skills/make-plan/SKILL.md) | 3. Lập kế hoạch |
| | [split-tasks](../skills/split-tasks/SKILL.md) | 4. Chia task |
| | [implement-task](../skills/implement-task/SKILL.md) | 5. Viết mã |
| | [test-task](../skills/test-task/SKILL.md) | 6. Kiểm thử |
| | [review-changes](../skills/review-changes/SKILL.md) | 7. Review |
| Phụ | [impact-analysis](../skills/impact-analysis/SKILL.md) | Lần theo nơi sử dụng, đánh giá rủi ro và chọn bài kiểm thử |
| | [playwright-skill](../skills/playwright-skill/SKILL.md) | Kiểm thử giao diện và luồng web bằng trình duyệt |
| | [fix-bug](../skills/fix-bug/SKILL.md) | Sửa lỗi |
| | [save-flow](../skills/save-flow/SKILL.md) | Ghi lại luồng nghiệp vụ |
| Công nghệ | [api-standard](../skills/api-standard/SKILL.md) | Tra nơi gọi trong Laravel và Vue |
| | [mysql](../skills/mysql/SKILL.md) | MySQL với Laravel |
| | [postgres](../skills/postgres/SKILL.md) | PostgreSQL |

## Khi nào agent dùng hai skill này

Rule chung yêu cầu agent đọc `impact-analysis` trước khi đổi logic dùng chung, hợp đồng API, cấu trúc dữ liệu, phân quyền, job hoặc hành vi liên repo. Agent dùng lại kết quả khi lập kế hoạch, test và review. Khi chỉ cần xem ảnh hưởng, dùng ví dụ `impact StockService::addStock`. Báo cáo gồm bằng chứng, rủi ro, phần chưa xác minh và cách kiểm tra.

`test-task` vẫn điều phối kiểm thử. Với tiêu chí cần trình duyệt, agent dùng thêm `playwright-skill`. Ví dụ `test web http://127.0.0.1:8765/login kiểm tra form đăng nhập trên desktop và mobile`. Agent cần URL được phép và dữ liệu thử nghiệm. Đây là chỉ dẫn cho agent. Hook DevMemory không tự khởi động trình duyệt khi bạn lưu file.

## Cài đặt

Cần Git và Python từ 3.8. Trên Windows, thay `python3` bằng `py`.

```bash
git clone https://github.com/NQAnh01/DevMemory.git
cd DevMemory
python3 scripts/ai_hub.py install
```

Lệnh này cài cho cả ba công cụ, dùng được ở mọi dự án trên máy:

| Công cụ | Rules | Skills |
|---|---|---|
| Claude Code | `~/.claude/rules/ai-hub/` | `~/.claude/skills/` |
| Codex | `~/.codex/AGENTS.md` | `~/.agents/skills/` |
| Antigravity | `~/.gemini/GEMINI.md` | `~/.agents/skills/` và `~/.gemini/config/skills/` |

Trong `AGENTS.md` và `GEMINI.md`, script chỉ quản lý phần nằm giữa hai dấu `AI-HUB`, và sao lưu tệp trước khi sửa vào `~/.config/ai-hub/backup/`. Skill trùng tên mà bạn đã có sẵn được giữ nguyên. Gemini CLI cũng đọc `~/.gemini/GEMINI.md`.

| Việc | Lệnh |
|---|---|
| Cập nhật | `git pull` rồi `python3 scripts/ai_hub.py install` |
| Kiểm tra | `python3 scripts/ai_hub.py status` |
| Chỉ cài một công cụ | `python3 scripts/ai_hub.py install --agent codex` |
| Gỡ | `python3 scripts/ai_hub.py uninstall` |

Mở phiên mới sau khi cài. Để thử, gõ `trace <tên một hàm trong dự án>`.

**Rules riêng của dự án.** Chép [templates/AGENTS.md](../templates/AGENTS.md) và [templates/CLAUDE.md](../templates/CLAUDE.md) vào thư mục gốc dự án rồi điền thông tin. Nếu đã có hai tệp này, gộp nội dung thay vì ghi đè. `CLAUDE.md` trỏ tới `AGENTS.md`, để các công cụ đọc cùng một nguồn.

## Cài và kiểm tra Playwright

Lệnh `install` thông thường cài cả hai skill ở cấp User. Để chạy trình duyệt, cần Node.js 20 trở lên, npm và mạng khi cài lần đầu. Từ thư mục DevMemory cá nhân, dùng các lệnh sau để cài hoặc cập nhật cả AI Hub và Playwright.

```bash
python3 scripts/ai_hub.py install --with-playwright
python3 scripts/ai_hub.py status --with-playwright
```

Cờ này dùng một bản Playwright theo `package-lock.json` trong `~/.cache/ai-hub/playwright/` cho cả ba agent. Chromium dùng bộ nhớ đệm mặc định của Playwright. Không có dịch vụ nền. Lệnh `status --with-playwright` mở Chromium không giao diện để thử nhập liệu và bấm nút tại hai kích thước màn hình trên trang giả lập, rồi đóng trình duyệt. Bỏ cờ để chỉ kiểm tra rules và skills. Gỡ AI Hub sẽ giữ các bộ nhớ đệm này.

- Nếu máy có sẵn Chromium, có thể đặt `PW_EXECUTABLE_PATH` thành đường dẫn tuyệt đối của Chromium khi cài, kiểm tra và chạy. VS Code cần nhận cùng biến môi trường. Cách này bỏ qua bước tải trình duyệt.
- Nếu Chromium thiếu thư viện hệ thống trên Linux, kiểm tra thông báo lỗi và cài các gói còn thiếu theo [hướng dẫn Playwright](https://playwright.dev/docs/browsers#install-system-dependencies).
- Mở phiên mới sau khi cài. Chạy script thử nghiệm trong thư mục tạm riêng, giữ ảnh và báo cáo ngoài repo ứng dụng. Tránh lưu thông tin thật của khách hàng và thông tin đăng nhập. Không tự chạy trên production.

## Dự án không cho AI commit

Với TTD Client và TTD API, thêm các dòng sau vào `.git/info/exclude` để ghi chép của quy trình không lẫn vào commit. Thêm cả `AGENTS.md` và `CLAUDE.md` nếu bạn tự tạo chúng và không muốn commit.

```text
.scratch/
```

## Nguồn

[playwright-skill của lackeyjb](https://github.com/lackeyjb/playwright-skill/tree/dd47a6a023e249eb1b36e9e943eab89d0900865d/skills/playwright-skill) phiên bản 5.0.0, [MIT](../skills/playwright-skill/LICENSE). AI Hub điều chỉnh hướng dẫn, trình chạy, cấu hình gói và bổ sung kiểm tra Chromium để dùng chung ở cấp User.

`grill-me` và `grilling` của [Matt Pocock](https://github.com/mattpocock/skills). Tài liệu MySQL của [PlanetScale](https://github.com/planetscale/database-skills), tài liệu PostgreSQL của [Supabase](https://github.com/supabase/agent-skills). Đều dùng giấy phép MIT.
