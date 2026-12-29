"""Local menu and bounded static dependency analysis."""

import os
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
        action = "dev resume" if r["state"]=="paused" else "dev-status"
        lines.append(f"→ /{action} {r['id']}  ({r['state']})")
    if pending:
        lines.append("→ /dev-review  · Kiểm tra đề xuất")
    if not pending:
        lines.append("→ /dev analyze  · Khảo sát dự án")
    lines.append("IDE: /dev hoặc $dev · Terminal: devagent tasks / continue / check")
    return "\n".join(lines)


def interactive(engine,project,folder,root):
    import sys
    import select
    import termios
    import tty
    from . import brief, terminal
    entries = ["Tạo task", "Phân tích", "Review", "Xem phiên", "Cài đặt", "Chẩn đoán"]
    index = 0
    while True:
        print("DevAgent Standalone ·", "".join(c if c.isprintable() else "?" for c in folder.name))
        for i,label in enumerate(entries):
            print(">" if i==index else " ", i+1,label)
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd,termios.TCSANOW)
            print("↑ ↓ Enter · 1-6 · Esc/q thoát",flush=True)
            key = os.read(fd,1)
            while key in (b"\x1b",b"\x1b[") and select.select([fd],[],[],0.15)[0]:
                key += os.read(fd,1)
        finally:
            termios.tcsetattr(fd,termios.TCSANOW,old)
        if key in (b"", b"q", b"0", b"\x1b"):
            return
        if key in (b"\x1b[A", b"\x1b[B"):
            index = (index+(1 if key.endswith(b"B") else -1))%len(entries)
            continue
        if key in (b"1",b"2",b"3",b"4",b"5",b"6"):
            index = int(key)-1
        elif key not in (b"\n",b"\r"):
            continue
        if index==4:
            return terminal.settings(root,project,folder)
        rows = brief.active(engine,project)
        for row in rows:
            print(row["id"], "".join(c if c.isprintable() else "?" for c in row["title"]),row["state"],"v",row["version"])
        if index<3:
            title = input("Tên task mới (Enter để quay lại): ").strip()
            if not title:
                continue
            if any(r["title"]==title for r in rows):
                print("Task đã mở. Dùng devagent continue ID")
                continue
            result = engine.apply(project,"local-agent","start",summary=title,
                                  data={"mode":("guided","plan","review")[index]})
            print("Tiếp tục trong IDE với ID", result["id"])
            return
        if index==5:
            from . import lifecycle, recovery
            if not rows:
                print(recovery.doctor(folder))
            else:
                rid = rows[0]["id"] if len(rows)==1 else input("ID: ").strip()
                if rid:
                    print(lifecycle.diagnose(engine,project,rid,qa=True))
        elif not rows:
            print("Chưa có phiên mở")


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


def describe(name, files):
    if getattr(files,"sizes",{}).get(name,0)>512000:
        return None
    try:
        data=files[name][0]
        if len(data)>512000:
            return None
        src=data.decode()
        stems=set(imports(name,src))
    except (SyntaxError, ValueError, OSError, RecursionError):
        return None
    symbols=re.findall(r"\b(?:class|interface|trait|function|def|const)\s+(\w+)",src)
    routes,calls=[],[]
    dynamic=False
    if name.endswith(".php"):
        for dep in re.findall(r"\b(?:use\s+|\\)App\\([\w\\]+)",src):
            stems.add("app/"+dep.replace("\\","/"))
        if name.startswith("app/"):
            for cls in re.findall(r"\b(?:new\s+)?([A-Z]\w*)\s*(?:::|\$\w+)",src):
                stems.add(posixpath.join(posixpath.dirname(name),cls))
        dynamic=bool(re.search(r"Route::(?:group|prefix|resource|apiResource)|->(?:observe|dispatch|bind|singleton|listen)\(|\b(?:Event::listen|call_user_func|app|resolve)\s*\(|->\$\w+",src))
        for verb,uri in re.findall(r"""Route::(get|put|post|patch|delete)\(\s*['"]([^'"]+)""",src,re.I):
            uri=uri.strip("/")
            dynamic |= "{" in uri
            routes.append([verb.lower(),uri])
            if name.endswith("routes/api.php"):
                routes.append([verb.lower(),"api/"+uri])
        symbols.extend(re.findall(r"""(?:Schema::(?:table|create)|DB::table)\(\s*['"](\w+)""",src))
    elif name.endswith((".vue",".js",".ts",".tsx",".jsx",".mjs")):
        for verb,uri in re.findall(r"""\b(?:axios|api|http|client)\.(get|put|post|patch|delete)\(\s*['"]([^'"]+)""",src,re.I):
            calls.append([verb.lower(),uri.split("?")[0].strip("/")])
        dynamic=bool(re.search(r"""\b(?:axios|api|http|client)\.\w+\(\s*[^'"\s]|\bfetch\(""",src))
    return dict(stems=sorted(stems),routes=routes,calls=calls,dynamic=dynamic,
                symbols=sorted(set(symbols))[:128])


def resolve(records, links=True):
    files=set(records)
    edges,routes,unresolved={},{},set()
    for name,item in records.items():
        if item is None:
            unresolved.add(name)
            continue
        targets=set()
        for stem in item["stems"]:
            for s in ([stem,"src/"+stem] if name.endswith(".py") else [stem]):
                targets.update(files.intersection([s,s+"/__init__.py",*(s+ext for ext in EXT),
                                                    *(s+"/index"+ext for ext in EXT)]))
        edges[name]=sorted(targets-{name})
        if links:
            if item["dynamic"]:
                unresolved.add(name)
            for route in item["routes"]:
                routes.setdefault(tuple(route),set()).add(name)
    if links:
        for name in edges:
            for call in records[name]["calls"]:
                matches=routes.get(tuple(call),set())
                if len(matches)!=1:
                    unresolved.add(name)
                edges[name]=sorted(set(edges[name])|matches)
    return edges,sorted(unresolved)


def graph_files(names):
    return resolve({n:describe(n,names) for n in sorted(names) if n.endswith(EXT)},False)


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
    return resolve({n:describe(n,files) for n in sorted(files) if n.endswith(EXT)})


def affected(files, roots, classify=False, graph=None):
    edges, unresolved = graph if graph is not None else related(files)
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
