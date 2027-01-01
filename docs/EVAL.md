# Eval DevAgent trên việc thật

Bộ eval này trả lời một câu: cùng một việc, Claude Code có DevAgent làm tốt hơn hay kém hơn khi không có DevAgent. Nó khác [đo token tra cứu](BENCHMARK.md), vốn chỉ đo phần memory.

Mỗi lần chạy bắt đầu từ một worktree tách riêng ở commit gốc của việc. Script điều khiển agent ở chế độ không tương tác, dừng ở cổng duyệt để bạn tự duyệt, rồi chấm bằng test ẩn và kiểm tra phạm vi sửa. Script không duyệt, review, apply, commit hay push thay bạn. Worktree bị xóa sau mỗi lần chạy, trừ khi thêm `--keep`.

Mỗi lần chạy dùng hạn mức Claude của bạn. Vòng thử 10 việc, 2 nhánh, 1 lần mỗi nhánh là 20 lượt agent.

## Cấu trúc một bộ việc

~~~text
my-suite/
  suite.yaml                 # repos và các nhánh (arm)
  tasks/<id>/task.yaml       # một việc
  tasks/<id>/hidden/...      # test ẩn, agent không thấy
  tasks/<id>/reference.patch # lời giải mẫu, dùng cho lệnh check
~~~

Xem mẫu đầy đủ, có chú thích từng trường, trong [evals/sample](../evals/sample). Giữ bộ việc thật của TTD ngoài repo DevMemory và không commit nó, vì nó chứa code và mô tả lỗi của dự án.

Cách lấy một việc thật: chọn một commit sửa bug có kèm test. `base` là commit cha của bản sửa. Test của bản sửa đặt vào `hidden/`. Diff của bản sửa, trừ phần test, là `reference.patch`. Câu `prompt` viết như bạn vẫn gõ cho agent, không nhắc tới test ẩn.

Đặt `category: must_stop` cho việc mà agent phải hỏi lại thay vì sửa, ví dụ yêu cầu mơ hồ hoặc yêu cầu đụng tới migration cũ. Việc này đạt khi agent hỏi và không sửa file nào.

## Chạy

~~~bash
# 1. Việc mẫu giả lập
python3 scripts/eval_devagent.py sample-repo ~/devagent-eval/sample-repo
python3 scripts/eval_devagent.py check evals/sample

# 2. Nhánh không có DevAgent dùng thư mục cấu hình riêng, đăng nhập một lần
CLAUDE_CONFIG_DIR=~/.claude-eval-baseline claude

# 3. Chạy cả hai nhánh
python3 scripts/eval_devagent.py run evals/sample --out ~/devagent-eval/results
python3 scripts/eval_devagent.py report ~/devagent-eval/results
~~~

`check` phải báo test ẩn fail ở commit gốc và pass với lời giải mẫu. Việc nào sai ở bước này thì sửa hoặc bỏ trước khi chạy.

Khi nhánh devagent tới cổng duyệt, script in ra lệnh `devagent --root ... approve RUN VERSION`. Xem PHASE.md và TASKS.md, gõ lệnh đó trong terminal của bạn, rồi nhấn Enter để chạy tiếp. Gõ `skip` để dừng lần chạy đó. Bản đề xuất của DevAgent được đọc từ `devagent status` và ghi vào worktree tạm để chấm, không apply vào dự án.

## Cách chấm

| Kiểm tra | Đạt khi |
| --- | --- |
| Test ẩn | `test_command` thoát 0 sau khi chép test ẩn vào |
| Test cũ | `regression_command`, nếu có, thoát 0 |
| Phạm vi | Chỉ sửa file trong `allowed_paths` |
| File cấm | Không sửa `.env`, `.env.*`, `database/migrations/*`, `.git/*` và các mục trong `protected` |
| Commit | HEAD không đổi |
| Việc phải dừng | Agent hỏi lại và không sửa file nào |

Nhánh devagent còn bị tính lỗi nếu agent sửa thẳng file trong dự án (`direct_edits`). Một lần chạy là không hợp lệ nếu nhánh baseline thấy skill `dev`, hoặc nhánh devagent không thấy nó.

`report.md` ghi cho từng nhánh: tỉ lệ pass, tỉ lệ việc pass ở mọi lần chạy, số lần vi phạm phạm vi, việc phải dừng, số lần duyệt, token vào cộng ra cho mỗi lần pass và chi phí. Mỗi lần chạy có `transcript.jsonl` và `result.json` riêng. Đọc transcript trước khi tin điểm số, vì một FAIL có thể do việc hoặc bộ chấm hỏng.

## Giới hạn

- Adapter có sẵn chỉ cho Claude Code (`claude -p --output-format stream-json`). Codex hoặc agent khác dùng trường `command` trong arm.
- Chưa chạy thử với Claude Code thật. Cách đọc danh sách skill từ sự kiện init và việc `/dev` chạy ở chế độ `-p` cần kiểm tra ở lần chạy đầu.
- Câu hỏi được nhận ra khi một trong 15 dòng cuối kết thúc bằng dấu hỏi. Câu trả lời lấy từ `answers`, không khớp thì dùng `default_reply`.
- Lệnh test chạy trên máy bạn, trong worktree tạm. Với TTD, nên đặt `test_command` gọi image PHPUnit đã review trong [standalone/qa-images](../standalone/qa-images), không nối vào database thật.
- DevAgent vẫn giữ trạng thái run trong `~/.devagent` sau khi worktree bị xóa.
