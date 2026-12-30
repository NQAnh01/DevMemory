"""Read-only skill inventory and policy binding for the terminal."""
import hashlib
import json
import os
from pathlib import Path

from . import brief, factory, maintenance
from .navigation import ACTIONS


def status(path, files, manifest):
    home = Path.home()
    try:
        if not path.is_relative_to(home) or ".." in path.parts:
            return "ngoài HOME"
        digest = hashlib.sha256()
        for item in files:
            if any(p.is_symlink() for p in (item, *item.parents) if p.is_relative_to(home)):
                return "liên kết chưa xác minh"
            if not item.exists():
                return "thiếu" if item == files[0] else "thiếu thành phần"
            if not item.is_file() or not 0 < item.stat().st_size <= 1048576:
                return "tệp không hợp lệ"
            if str(path) not in manifest:
                return "có tệp, chưa xác minh"
            digest.update(item.relative_to(path.parent).as_posix().encode())
            digest.update(item.read_bytes())
        return "đã cài" if digest.hexdigest() == manifest[str(path)] else "khác bản cài"
    except OSError:
        return "không đọc được"


def skills():
    home = Path.home()
    record = home / ".config/ai-hub/manifest.json"
    try:
        manifest = json.loads(record.read_text()) if not record.is_symlink() else {}
    except (OSError, ValueError):
        manifest = {}
    if not isinstance(manifest, dict):
        manifest = {}
    claude = Path(os.getenv("CLAUDE_CONFIG_DIR") or home / ".claude")
    rows = ["Skill · đối chiếu tệp chính với bản cài, chưa kiểm tra IDE đã nạp"]
    for label, folder in (("Codex", home / ".agents/skills"), ("Claude Code", claude / "skills"),
                          ("Antigravity global", home / ".gemini/antigravity/global_workflows"),
                          ("Antigravity config", home / ".gemini/config/workflows")):
        rows.append(label)
        for name, _ in ACTIONS:
            path = folder / name
            files = [path / "SKILL.md"]
            if label == "Codex":
                files.append(path / "agents/openai.yaml")
            elif label.startswith("Antigravity"):
                path = path.with_suffix(".md")
                files = [path]
            rows.append(f"  {name:<14} {status(path, files, manifest)}")
    return "\n".join(rows)


def binding(run):
    if run.get("execution") == "native":
        return "Native · chỉ quan sát, AI và người dùng kiểm tra"
    plan = run.get("plan") or {}
    if not plan:
        return "Chưa có plan khóa bộ rule"
    if not factory.current_rules(plan):
        return "Bộ rule cũ hoặc thiếu dấu xác nhận phiên bản"
    if run.get("state") == "cancelled":
        return "Đã hủy"
    if not run.get("approval"):
        return "Plan dùng bộ rule hiện tại, chưa duyệt"
    try:
        if run["approval"] == factory.package(run) and run.get("protocol") == 6:
            return "Managed · plan đã duyệt gắn R01–R36"
    except (ValueError, KeyError, TypeError):
        pass
    return "Chưa xác minh được phê duyệt"


def panel(engine, project, rid=None):
    rows = [skills(), "", "Bộ rule " + maintenance.VERSION]
    ids = [rid] if rid else [r["id"] for r in brief.active(engine, project)]
    if not ids:
        rows.append("Không có phiên mở · chỉ xem danh mục")
    for key in ids:
        run = engine.read(project, key)
        rows.append(f"{run['id']} · {run['state']} · {binding(run)}")
        details = run.get("native_report", {}).get("impact", run.get("legacy_impact", {}))
        hits = {rule for info in details.values() for signal in info.get("signals", [])
                for rule in maintenance.GUARDS.get(signal, [])}
        rows.append("  Tín hiệu đã ghi nhận: " + (", ".join(sorted(hits)) or "chưa có"))
    rows.append("Cơ chế Managed theo thao tác · tín hiệu không xác nhận đạt hay vi phạm")
    rules = maintenance.registry()
    for kind, label in (("gate", "Runtime kiểm tra tự động trong luồng được hỗ trợ"),
                        ("approval", "Cần phê duyệt khi có thay đổi liên quan"),
                        ("review", "AI và người review đối chiếu, có thể có hỗ trợ tĩnh")):
        rows.append(label)
        for key, item in rules.items():
            if item["control"] == kind:
                rows.append(f"  {key} {item['priority']} · {item['rule']}")
    return "\n".join(rows)
