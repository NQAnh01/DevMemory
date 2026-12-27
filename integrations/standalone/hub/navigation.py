"""Local menu and bounded static dependency analysis."""

import ast
import posixpath
import re
from .snapshot import snapshot

from app.workflow.engine import require, safe_path

ACTIONS = [
    ("dev", "Phát triển tính năng hoặc sửa lỗi"),
    ("dev-plan", "Phân tích và lập kế hoạch"),
    ("dev-review", "Review và kiểm thử"),
    ("dev-status", "Tiến độ và tiếp tục công việc"),
    ("dev-settings", "Cài đặt"),
]


def menu(engine, project, folder, branch):
    runs = engine.read(project)["runs"]
    pending = [r for r in runs if r["state"] not in ("completed", "cancelled", "native_closed")]
    name = "".join(c if c.isprintable() else "?" for c in folder.name)
    lines = [
        "🚀 DevAgent  /  Standalone",
        f"{name} · {len(pending)} phiên mở",
        "━" * 42,
    ]
    for i, (key, label) in enumerate(ACTIONS, 1):
        lines.append(f"{i:02}  /{key:<15} {label}")
    lines.append("\nGợi ý")
    for r in pending[:3]:
        action = "dev resume" if r["state"] in ("paused", "active") else "dev-status"
        lines.append(f"→ /{action} {r['id']}  ({r['state']})")
    if pending:
        lines.append("→ /dev-review  · Kiểm tra đề xuất")
    if not pending:
        lines.append("→ /dev analyze  · Khảo sát dự án")
    lines.append("Chọn số hoặc nhập lệnh kèm yêu cầu.")
    return "\n".join(lines)


EXT = (".py", ".js", ".jsx", ".mjs", ".ts", ".tsx", ".vue", ".php")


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
    elif path.endswith(".php"):
        for use in re.findall(r"(?m)^\s*use\s+App\\([\w\\]+)", source):
            yield "app/" + use.replace("\\", "/")
    else:
        for module in re.findall(
            r"""(?:from\s*|import\s*(?:\(\s*)?|require\s*\(\s*)['"]((?:\.|@/)[^'"]+)['"]""",
            source,
        ):
            if module.startswith("@/"):
                for base in ("src", "resources/js"):
                    yield posixpath.normpath(posixpath.join(base, module[2:]))
            else:
                yield posixpath.normpath(posixpath.join(parent, module))


def graph(root):
    return related(snapshot(root)[1])


def graph_files(names):
    files = {n for n in names if n.endswith(EXT)}
    edges = {}
    skipped = []
    for name in sorted(files):
        if getattr(names, "sizes", {}).get(name, 0) > 512000:
            skipped.append(name)
            continue
        data = names[name][0]
        try:
            if len(data) > 512000:
                skipped.append(name)
                continue
            targets = set()
            for stem in imports(name, data.decode()):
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
    require(path in edges, "Expected a visible Python/JS/TS/Vue/PHP source file")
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


def related(files):
    """Conservative literal links. Dynamic edges require explicit resolution."""
    edges, skipped = graph_files(files)
    routes, calls, unresolved = {}, [], set(skipped)
    for name in sorted(edges):
        src = files[name][0].decode()
        if name.endswith(".php"):
            for dep in re.findall(r"\b(?:use\s+|\\)App\\([\w\\]+)", src):
                target = "app/" + dep.replace("\\", "/") + ".php"
                if target in files and target not in edges[name]:
                    edges[name].append(target)
            if re.search(r"Route::(?:group|prefix|resource|apiResource)|->(?:observe|dispatch)\(", src):
                unresolved.add(name)
            for verb, uri in re.findall(r"""Route::(get|put|post|patch|delete)\(\s*['"]([^'"]+)""", src, re.I):
                uri = uri.strip("/")
                if "{" in uri:
                    unresolved.add(name)
                routes.setdefault((verb.lower(), uri), set()).add(name)
                if name.endswith("routes/api.php"):
                    routes.setdefault((verb.lower(), "api/" + uri), set()).add(name)
        elif name.endswith((".vue", ".js", ".ts", ".tsx", ".jsx")):
            for verb, uri in re.findall(r"""\b(?:axios|api|http|client)\.(get|put|post|patch|delete)\(\s*['"]([^'"]+)""", src):
                calls.append((name, verb, uri.split("?")[0].strip("/")))
            if re.search(r"""\b(?:axios|api|http|client)\.\w+\(\s*[^'"\s]|\bfetch\(""", src):
                unresolved.add(name)
    for name, verb, uri in calls:
        matches = routes.get((verb, uri), set())
        if len(matches) != 1:
            unresolved.add(name)
        edges[name] = sorted(set(edges[name]) | matches)
    return edges, sorted(unresolved)


def affected(files, roots, classify=False):
    edges, unresolved = related(files)
    neighbors = {}
    for src, targets in edges.items():
        for dst in targets:
            neighbors.setdefault(dst, set()).add(src)
            neighbors.setdefault(src, set()).add(dst)
    seen, todo = set(roots), list(roots)
    while todo:
        for other in neighbors.get(todo.pop(), ()):
            if other not in seen:
                todo.append(other)
                seen.add(other)
    if classify:
        direct = set(roots).union(*(neighbors.get(p, set()) for p in roots))
        return direct, seen - direct, set(unresolved) & seen
    return seen, set(unresolved) & seen
