# AI Hub

Rules và skills dùng chung cho Claude Code, Codex và Antigravity.

- **Rules** luôn được đọc trong mọi phiên. Rules riêng đặt trong `AGENTS.md` hoặc `CLAUDE.md` của từng dự án.
- **Skills** chỉ được đọc khi cần tới.

## Cấu trúc

```text
AI-HUB.md            Hướng dẫn này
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
| `doing task <yêu cầu>` | Phân tích → hỏi → kế hoạch → chia task → viết mã → kiểm thử → review |
| `quick task <yêu cầu>` | Viết mã → kiểm thử → review |
| `fix bug <mô tả>` | Tìm nguyên nhân → sửa → kiểm thử → review |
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
| [workflow.md](rules/workflow.md) | Từ khóa và quy trình |
| [core.md](rules/core.md) | Cách làm việc chung |
| [security.md](rules/security.md) | Bảo mật |
| [git.md](rules/git.md) | Git, và ngoại lệ cho TTD Client, TTD API |
| [optional/devmemory.md](rules/optional/devmemory.md) | Chỉ dùng cho dự án có kết nối DevMemory |

## Skills

| Nhóm | Skill | Công dụng |
|---|---|---|
| Quy trình | [analyze-task](skills/analyze-task/SKILL.md) | 1. Phân tích yêu cầu |
| | [grill-me](skills/grill-me/SKILL.md), [grilling](skills/grilling/SKILL.md) | 2. Hỏi để chốt quyết định |
| | [make-plan](skills/make-plan/SKILL.md) | 3. Lập kế hoạch |
| | [split-tasks](skills/split-tasks/SKILL.md) | 4. Chia task |
| | [implement-task](skills/implement-task/SKILL.md) | 5. Viết mã |
| | [test-task](skills/test-task/SKILL.md) | 6. Kiểm thử |
| | [review-changes](skills/review-changes/SKILL.md) | 7. Review |
| Phụ | [fix-bug](skills/fix-bug/SKILL.md) | Sửa lỗi |
| | [save-flow](skills/save-flow/SKILL.md) | Ghi lại luồng nghiệp vụ |
| Công nghệ | [api-standard](skills/api-standard/SKILL.md) | Tra nơi gọi trong Laravel và Vue |
| | [mysql](skills/mysql/SKILL.md) | MySQL với Laravel |
| | [postgres](skills/postgres/SKILL.md) | PostgreSQL |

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

**Rules riêng của dự án.** Chép [templates/AGENTS.md](templates/AGENTS.md) và [templates/CLAUDE.md](templates/CLAUDE.md) vào thư mục gốc dự án rồi điền thông tin. Nếu đã có hai tệp này, gộp nội dung thay vì ghi đè. `CLAUDE.md` trỏ tới `AGENTS.md`, để các công cụ đọc cùng một nguồn.

## Dự án không cho AI commit

Với TTD Client và TTD API, thêm các dòng sau vào `.git/info/exclude` để ghi chép của quy trình không lẫn vào commit. Thêm cả `AGENTS.md` và `CLAUDE.md` nếu bạn tự tạo chúng và không muốn commit.

```text
.scratch/
```

## Nguồn

`grill-me` và `grilling` của [Matt Pocock](https://github.com/mattpocock/skills). Tài liệu MySQL của [PlanetScale](https://github.com/planetscale/database-skills), tài liệu PostgreSQL của [Supabase](https://github.com/supabase/agent-skills). Đều dùng giấy phép MIT.
