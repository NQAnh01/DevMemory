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
    lines.append("06  devagent doctor  · Chẩn đoán")
    lines.append("07  devagent inspect · Kiểm tra skill và rule")
    lines.append("08  devagent ui      · Hướng dẫn, provider và token")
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
    entries = ["Tạo task", "Phân tích", "Review", "Xem phiên", "Cài đặt", "Chẩn đoán", "Kiểm tra skill và rule",
               "Hướng dẫn, provider và token trên web"]
    index = 0
    while True:
        print("DevAgent Standalone ·", "".join(c if c.isprintable() else "?" for c in folder.name))
        for i,label in enumerate(entries):
            print(">" if i==index else " ", i+1,label)
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd,termios.TCSANOW)
            print("↑ ↓ Enter · 1-8 · Esc/q thoát",flush=True)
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
        if key in (b"1",b"2",b"3",b"4",b"5",b"6",b"7",b"8"):
            index = int(key)-1
        elif key not in (b"\n",b"\r"):
            continue
        if index==6:
            from .inspection import panel
            print(panel(engine, project))
            continue
        if index==4:
            return terminal.settings(root,project,folder)
        if index==7:
            from .core import Hub
            from .web import serve
            return serve(Hub(root,project),folder,0,engine)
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
            r"""(?:<script\b[^>]*?\bsrc\s*=\s*|from\s*|import\s*(?:\(\s*)?|require\s*\(\s*)['"]((?:\.|[@~]/)[^'"]+)['"]""",
            source,
        ):
            if module.startswith(("@/","~/")):
                for base in ("src", "resources/js"):
                    yield posixpath.normpath(posixpath.join(base, module[2:]))
            else:
                yield posixpath.normpath(posixpath.join(parent, module))


def graph(root):
    return related(snapshot(root)[1])


def endpoint(uri):
    return re.sub(r"(?:^|(?<=/))(?:\$\{[^/{}]+\}|\{[\w]+\})(?=/|$)", "{}",uri.split("?")[0].strip("/"))


def route_tree(source):
    tokens=re.finditer(r"""//[^\n]*|/\*[\s\S]*?\*/|Route::prefix\(\s*['"]([\w/-]+)['"]\s*\)\s*->group\(\s*(?:static\s+)?function\s*\([^)]*\)\s*\{|Route::(get|post|put|patch|delete)\(\s*['"]([^'"]+)['"]|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[{}]""",source,re.I)
    stack=[]
    for token in tokens:
        prefix,verb,uri=token.groups()
        if prefix or token[0]=="{":
            stack.append(prefix.strip("/") if prefix else "")
        elif token[0]=="}" and stack:
            stack.pop()
        elif verb and any(stack):
            yield verb.lower(),"/".join([p for p in stack if p]+[endpoint(uri)])


def resources(name,source):
    if not name.endswith(".php"):
        return {}
    tables=re.findall(r"""(?:Schema::(?:table|create|dropIfExists)\s*\(|DB::table\s*\(|\$table\s*=)\s*['"]([a-z_]\w*)['"]""",source,re.I)
    tables+=re.findall(r"""(?:\bfrom|\bjoin|\bupdate|\binsert\s+into)\s+`?([a-z_]\w*)`?\b""",source,re.I) if re.search(r"DB::(?:select|statement|insert|update|delete|raw)\(",source) else []
    queues=re.findall(r"""->onQueue\(\s*['"]([\w.-]+)['"]""",source)
    return {key.lower():"write" for key in ["db:"+t for t in tables]+["queue:"+q for q in queues]}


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
    components=[]
    signals=[]
    if name.endswith(".php"):
        for signal,pattern in (("transaction",r"DB::(?:transaction|beginTransaction)|lockForUpdate"),
                               ("event",r"Event::|\bevent\(|->notify\(|Mail::"),
                               ("queue",r"::dispatch\(|ShouldQueue|->onQueue\("),
                               ("relation",r"->(?:belongsTo|hasOne|hasMany|morphTo)"),
                               ("binding",r"->(?:bind|singleton|observe|listen)\("),
                               ("middleware",r"->middleware\(")):
            if re.search(pattern,src):
                signals.append(signal)
        for verb,uri in route_tree(src):
            routes.append([verb,uri])
            if name.endswith("routes/api.php"):
                routes.append([verb,"api/"+uri])
        for dep in re.findall(r"\b(?:use\s+|\\)App\\([\w\\]+)",src):
            stems.add("app/"+dep.replace("\\","/"))
        for prefix,group in re.findall(r"\buse\s+App\\([\w\\]+)\\\{([^}]+)\}",src):
            for member in re.findall(r"(?:^|,)\s*([\w\\]+)",group):
                stems.add("app/"+(prefix+"\\"+member).replace("\\","/"))
        for controller in re.findall(r"""['"]([\w\\]+Controller)@\w+""",src):
            stems.add("app/Http/Controllers/"+controller.replace("\\","/"))
        if name.startswith("app/"):
            for cls in re.findall(r"\b(?:new\s+)?([A-Z]\w*)\s*(?:::|\$\w+|\()",src):
                stems.add(posixpath.join(posixpath.dirname(name),cls))
        dynamic=bool(re.search(r"Route::(?:group|prefix|resource|apiResource)|->(?:observe|dispatch|bind|singleton|listen)\(|\b(?:Event::listen|call_user_func|app|resolve)\s*\(|->\$\w+",src))
        for verb,uri in re.findall(r"""Route::(get|put|post|patch|delete)\(\s*['"]([^'"]+)""",src,re.I):
            uri=endpoint(uri)
            dynamic |= "{" in uri
            routes.append([verb.lower(),uri])
            if name.endswith("routes/api.php"):
                routes.append([verb.lower(),"api/"+uri])
        for uri in re.findall(r"""Route::(?:apiResource|resource)\(\s*['"]([\w/-]+)['"]""",src):
            for prefix in (["","api/"] if name.endswith("routes/api.php") else [""]):
                base=prefix+uri.strip("/")
                routes.extend([[v,base] for v in ("get","post")])
                routes.extend([[v,base+"/{}"] for v in ("get","put","patch","delete")])
        symbols.extend(re.findall(r"""(?:Schema::(?:table|create)|DB::table)\(\s*['"](\w+)""",src))
    elif name.endswith((".vue",".js",".ts",".tsx",".jsx",".mjs")):
        if name.endswith(".vue"):
            components=sorted(set(re.findall(r"<([A-Z]\w*|[a-z]\w*(?:-[\w]+)+)(?=[\s/>])",src)))[:128]
        for signal,pattern in (("store",r"defineStore\(|use\w+Store\(|mapState\("),
                               ("reactivity",r"\b(?:watch|computed|watchEffect)\("),
                               ("component",r"defineProps\(|defineEmits\(|\$emit\("),
                               ("router",r"\b(?:router\.|useRoute\()")):
            if re.search(pattern,src):
                signals.append(signal)
        for obj in re.findall(r"""\b(?:axios|api|http|client)(?:\.request)?\(\s*\{((?:[^{}$]|\$\{[^{}]*\}){1,2048})\}""",src):
            uri=re.search(r"""\burl\s*:\s*['"`]([^'"`]+)['"`]""",obj)
            method=re.search(r"""\bmethod\s*:\s*['"](\w+)""",obj)
            if uri and (method or not re.search(r"\bmethod\b",obj)):
                calls.append([method[1].lower() if method else "get",endpoint(uri[1])])
        for verb,uri in re.findall(r"""\b(?:axios|api|http|client)\.(get|put|post|patch|delete)\(\s*['"]([^'"]+)""",src,re.I):
            calls.append([verb.lower(),uri.split("?")[0].strip("/")])
        for verb,uri in re.findall(r"""\b(?:axios|api|http|client)\.(get|put|post|patch|delete)\(\s*`([^`]+)`""",src,re.I):
            calls.append([verb.lower(),endpoint(uri)])
        for uri,options in re.findall(r"""\bfetch\(\s*['"`]([^'"`]+)['"`]\s*(,\s*\{[^}]*\})?\s*\)""",src):
            method=re.search(r"""method\s*:\s*['"](\w+)""",options,re.I)
            if method or not options:
                calls.append([method[1].lower() if method else "get",endpoint(uri)])
        dynamic=bool(re.search(r"""\baxios\(\s*\{|\b(?:axios|api|http|client)\.\w+\(\s*[^'"\s]|\bfetch\(""",src))
    return dict(components=components,signals=signals,resources=resources(name,src),stems=sorted(stems),routes=routes,calls=calls,dynamic=dynamic,
                symbols=sorted(set(symbols))[:128])


def resolve(records, links=True):
    files=set(records)
    edges,routes,unresolved={},{},set()
    components={}
    for path in files:
        if path.endswith(".vue"):
            key=posixpath.basename(path)[:-4].replace("-","").lower()
            components.setdefault(key,set()).add(path)
    for name,item in records.items():
        if item is None:
            unresolved.add(name)
            continue
        targets=set()
        for stem in item["stems"]:
            for s in ([stem,"src/"+stem] if name.endswith(".py") else [stem]):
                targets.update(files.intersection([s,s+"/__init__.py",*(s+ext for ext in EXT),
                                                    *(s+"/index"+ext for ext in EXT)]))
        if links:
            for component in item.get("components",[]):
                matches=components.get(component.replace("-","").lower(),set())-{name}
                if len(matches)!=1:
                    unresolved.add(name)
                targets.update(matches)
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


def impact(root, path):
    files=snapshot(root)[1]
    records={p:describe(p,files) for p in sorted(files) if p.endswith(EXT)}
    edges, skipped = resolve(records)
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
        direct_callers=sorted(reverse.get(path,())),
        signals={p:records[p]["signals"] for p in sorted(seen) if records.get(p) and records[p]["signals"]},
        resources=sorted((records.get(path) or {}).get("resources",{})),
        skipped=skipped,
    )


def related(files):
    return resolve({n:describe(n,files) for n in sorted(files) if n.endswith(EXT)})


def dependents(roots, graph):
    """Files that statically reach a root. Dynamic and HTTP-only links are reported as unresolved, not here."""
    reverse = {}
    for src, targets in graph[0].items():
        for dst in targets:
            reverse.setdefault(dst, set()).add(src)
    seen, todo = set(), list(roots)
    while todo:
        for src in reverse.get(todo.pop(), ()):
            if src not in seen:
                seen.add(src)
                todo.append(src)
    return seen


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
