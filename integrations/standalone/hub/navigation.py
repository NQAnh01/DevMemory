"""Local menu and bounded static dependency analysis."""

import ast
import posixpath
import re
import shutil
import subprocess

from app.workflow.engine import require, safe_path

ACTIONS = [
    ("auto", "Tự chọn quy trình"),
    ("analyze", "Phân tích source"),
    ("discover", "Làm rõ yêu cầu"),
    ("plan", "Lập kế hoạch"),
    ("guided", "Triển khai có duyệt"),
    ("quick", "Sửa nhỏ"),
    ("fix", "Sửa lỗi"),
    ("refactor", "Tái cấu trúc"),
    ("impact", "Ảnh hưởng của file"),
    ("audit", "Kiểm tra dự án"),
    ("review", "Review thay đổi"),
    ("verify", "Chạy lại kiểm thử"),
    ("dashboard", "Xem tiến độ"),
    ("resume", "Tiếp tục phiên"),
    ("pause", "Tạm dừng"),
    ("stop", "Hủy phiên"),
    ("history", "Lịch sử"),
    ("usage", "Token và chi phí"),
    ("hub", "Cấu hình model"),
    ("sandbox", "Code và test trong Docker"),
]


def menu(engine, project, folder, branch):
    runs = engine.read(project)["runs"]
    pending = [r for r in runs if r["state"] not in ("completed", "cancelled")]
    changed = 0
    if shutil.which("git"):
        status = subprocess.run(
            ["git", "status", "--porcelain", "-z", "--no-renames"],
            cwd=folder,
            capture_output=True,
        )
        if status.returncode == 0:
            changed = status.stdout.count(b"\0")
    name = "".join(c if c.isprintable() else "?" for c in folder.name)
    lines = [
        "🚀 DevAgent  /  Standalone",
        f"{name} · {branch} · {changed} thay đổi · {len(pending)} phiên mở",
        "━" * 42,
    ]
    for i, (key, label) in enumerate(ACTIONS, 1):
        lines.append(f"{i:02}  /dev-{key:<12} {label}")
    lines.append("\nGợi ý")
    for r in pending[:3]:
        action = "resume" if r["state"] in ("paused", "active") else "dashboard"
        lines.append(f"→ /dev-{action} {r['id']}  ({r['state']})")
    if changed:
        lines.append("→ /dev-review  · Kiểm tra thay đổi chưa commit")
    if not pending and not changed:
        lines.append("→ /dev-analyze  · Khảo sát dự án")
    lines.append("Chọn số hoặc nhập lệnh kèm yêu cầu.")
    return "\n".join(lines)


EXT = (".py", ".js", ".jsx", ".mjs", ".ts", ".tsx", ".vue")


def imports(path, source):
    parent = posixpath.dirname(path)
    if path.endswith(".py"):
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    yield alias.name.replace(".", "/")
            if isinstance(node, ast.ImportFrom):
                prefix = (
                    posixpath.join(parent, "../" * (node.level - 1))
                    if node.level
                    else ""
                )
                base = posixpath.join(prefix, (node.module or "").replace(".", "/"))
                yield posixpath.normpath(base)
                for alias in node.names:
                    yield posixpath.normpath(posixpath.join(base, alias.name))
    else:
        for module in re.findall(
            r"""(?:from\s*|import\s*(?:\(\s*)?|require\s*\(\s*)['"](\.[^'"]+)['"]""",
            source,
        ):
            yield posixpath.normpath(posixpath.join(parent, module))


def graph(root):
    names = (
        subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
        .decode(errors="replace")
        .split("\0")
    )
    files = {n for n in names if n.endswith(EXT)}
    require(len(files) <= 20000, "Import graph exceeds 20,000 files")
    edges = {}
    skipped = []
    size = 0
    for name in sorted(files):
        p = root / name
        try:
            if p.resolve() != p or p.stat().st_size > 512000 or size > 64000000:
                skipped.append(name)
                continue
            size += p.stat().st_size
            targets = set()
            for stem in imports(name, p.read_text(encoding="utf-8")):
                stems = [stem, "src/" + stem] if name.endswith(".py") else [stem]
                for s in stems:
                    candidates = [
                        s,
                        s + "/__init__.py",
                        *(s + ext for ext in EXT),
                        *(s + "/index" + ext for ext in EXT),
                    ]
                    targets.update(files.intersection(candidates))
            edges[name] = sorted(targets - {name})
        except (SyntaxError, ValueError, OSError, RecursionError):
            skipped.append(name)
    return edges, skipped


def impact(root, path):
    edges, skipped = graph(root)
    if not path:
        return dict(imports=edges, skipped=skipped)
    safe_path(path)
    require(path in edges, "Expected a tracked Python/JS/TS/Vue source file")
    reverse = {}
    for src, targets in edges.items():
        for dst in targets:
            reverse.setdefault(dst, set()).add(src)
    seen = {path}
    todo = [path]
    while todo:
        for src in reverse.get(todo.pop(), ()):
            if src not in seen:
                seen.add(src)
                todo.append(src)
    return dict(
        file=path,
        imports=edges[path],
        dependents=sorted(seen - {path}),
        skipped=skipped,
    )
