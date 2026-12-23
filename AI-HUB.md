# AI Hub

Rules và skills dùng chung cho Claude Code và Codex.

- **Rules** luôn được đọc trong mọi phiên. Rules riêng đặt trong `AGENTS.md` hoặc `CLAUDE.md` của từng dự án.
- **Skills** chỉ được đọc khi cần tới.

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

Chạy tại thư mục gốc của repo này.

**1. Rules cho Claude Code.** Chạy lại sau mỗi lần cập nhật.

```bash
mkdir -p ~/.claude/rules/ai-hub
cp rules/*.md ~/.claude/rules/ai-hub/
```

**2. Rules cho Codex.** Chép nội dung các tệp `rules/*.md` vào `~/.codex/AGENTS.md`. Giữ quy tắc sẵn có và thay phần cũ khi cập nhật.

**3. Skill quy trình.** Cài cho mọi dự án trên máy, vì từ khóa dùng ở mọi nơi. Cách này không tạo tệp trong dự án.

```bash
npx skills add NQAnh01/DevMemory -g -a claude-code -a codex \
  --skill analyze-task grill-me grilling make-plan split-tasks \
  implement-task test-task review-changes fix-bug save-flow
```

**4. Skill công nghệ.** Chạy trong từng dự án và chỉ chọn skill cần dùng.

```bash
npx skills add NQAnh01/DevMemory -a claude-code -a codex --skill api-standard mysql
```

Mở phiên mới sau khi cài. Trong Claude Code, dùng `/context all` để kiểm tra rules đã được nạp.

## Dự án không cho AI commit

Với TTD Client và TTD API, thêm các dòng sau vào `.git/info/exclude` để ghi chép và skill không lẫn vào commit:

```text
.scratch/
.agents/
.claude/skills/
skills-lock.json
```

## Nguồn

`grill-me` và `grilling` của [Matt Pocock](https://github.com/mattpocock/skills). Tài liệu MySQL của [PlanetScale](https://github.com/planetscale/database-skills), tài liệu PostgreSQL của [Supabase](https://github.com/supabase/agent-skills). Đều dùng giấy phép MIT.
