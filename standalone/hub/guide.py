"""Read-only next steps for the local UI. Shows commands for the human to run, never runs them."""
from contextlib import closing
import json
from pathlib import Path
import shlex

from .scope import pinned
from .snapshot import digest

PHASES = ["Phân tích", "Viết code", "Kiểm thử"]


def applied(root, changes):
    """True when every approved file already has the approved text."""
    for name, text in changes.items():
        path = root / name
        if path.is_symlink() or not path.is_file() or digest(path.read_bytes()) != digest(text.encode()):
            return False
    return True


def advise(r, cli, root):
    """Return what happens now, an optional terminal command, an optional IDE message and files to read."""
    rid, version, state = r["id"], r["version"], r["state"]
    first = next(iter(r["tasks"]), "")
    failed = next((k for k, t in r["tasks"].items() if t["state"] == "blocked"), first)
    qa = r.get("qa") or {}
    resume = "dev tiếp tục task " + rid
    if state == "completed":
        if not r["changes"] or r.get("review") != "APPROVED" or applied(root, r["changes"]):
            return None
        return dict(what="Đã duyệt xong nhưng code chưa được ghi vào dự án. Chạy lệnh này để ghi, rồi tự commit.",
                    run=f"{cli} local apply {rid} {version}")
    if state in ("native", "paused"):
        if state == "native":
            return dict(what="Đang ở chế độ Native, IDE sửa trực tiếp. Kiểm tra phạm vi trước khi đóng.",
                        run=f"{cli} native-check {rid}")
        return dict(what="Task đang tạm dừng.", say=resume)
    if state == "awaiting_approval":
        return dict(what="Kế hoạch đang chờ bạn duyệt. Nếu đúng ý thì chạy lệnh và gõ lại dòng xác nhận.",
                    read=["PHASE.md", "TASKS.md"], run=f"{cli} approve {rid} {version}", say=resume)
    if state == "blocked":
        why = {"FAIL": "Test không đạt.", "BLOCKED": "Test chưa chạy được đầy đủ."}.get(qa.get("verdict"), "Task bị chặn.")
        if r.get("review") == "CHANGES_REQUESTED":
            why = "Bạn đã từ chối bản sửa này."
        return dict(what=why + " Nếu muốn agent sửa lại trong phạm vi cũ thì chạy lệnh.",
                    read=["QA_REPORT.md"], run=f"{cli} repair {rid} {version} {failed}", say=resume)
    if r["index"] == 0:
        if r["frontier"]:
            return dict(what=f"Agent đang chờ bạn trả lời {len(r['frontier'])} câu hỏi trong khung chat.", say=resume)
        return dict(what="Agent đang phân tích, chưa có kế hoạch để duyệt.", say=resume)
    if r["index"] == 1:
        if pinned(r["tasks"]):
            return dict(what="Bạn đã duyệt đúng từng dòng code. Lệnh này nộp code và chạy test, không gọi model nào.",
                        run=f"{cli} build {rid}")
        return dict(what="Kế hoạch đã duyệt. Agent viết code và tự chạy test.", say=resume)
    if qa.get("verdict") == "PASS":
        command = f"{cli} review {rid} {version} {first} accept"
        if r["plan"].get("review_policy") == "session":
            command += " --assessment /duong/dan/assessment.json"
        return dict(what="Test đã đạt. Xem thay đổi rồi chấp nhận. Muốn từ chối thì đổi accept thành reject.",
                    read=["changes.txt", "LEGACY_IMPACT.md", "QA_REPORT.md"], run=command)
    return dict(what="Code đã nộp nhưng chưa chạy test.", run=f"{cli} qa {rid} {version}")


def tasks(engine, project):
    root = Path(engine.folder)
    cli = "~/.devagent/bin/devagent --root " + shlex.quote(str(root))
    with closing(engine.connect()) as db:
        rows = [json.loads(body) for body, in db.execute(
            """SELECT body FROM runs WHERE project=? AND
            json_extract(body,'$.state') NOT IN ('cancelled','native_closed')
            ORDER BY updated DESC,rowid DESC LIMIT 40""", (project,))]
    result = []
    for r in rows:
        if r.get("protocol") != 6:
            continue
        step = advise(r, cli, root)
        if step:
            peers = [Path(p).name for p in r.get("recovery", {}).get("members", {}) if p != str(root)]
            result.append(dict(step, id=r["id"], title=r["title"], version=r["version"], reports=r["reports"],
                               phase=min(r["index"], 3), peers=peers,
                               task=next(iter(r["tasks"]), "")))
    return dict(cli=cli, phases=PHASES, items=result[:12])
