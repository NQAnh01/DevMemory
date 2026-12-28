import ast
from collections import Counter
from difflib import SequenceMatcher
from io import StringIO
from pathlib import PurePosixPath
import re
import tokenize

from app.workflow.engine import require


BRIEF = ("Match local patterns. Reuse compatible helpers. Preserve callers, contracts, effects, "
         "nulls and UI. Only approved edits. No cleanup, formatting or unapproved comments.")
MANIFESTS = {"bun.lock", "bun.lockb", "gemfile", "gemfile.lock", "build.gradle", "pnpm-workspace.yaml", "composer.json", "composer.lock", "package.json", "package-lock.json",
             "yarn.lock", "pnpm-lock.yaml", "pyproject.toml", "poetry.lock", "uv.lock",
             "pipfile", "pipfile.lock", "go.mod", "go.sum", "cargo.toml", "cargo.lock"}
SIGNALS = {
    "contract": r"\b(?:Route::|response\s*\(|http_response_code|abort\s*\(|JsonResponse|status_code|defineProps|defineEmits)",
    "effects": r"\b(?:dispatch|dispatchSync|notify|event|broadcast|send|queue|publish|emit|Mail::|Log::|Notification::|Cache::|logger)\b",
    "database": r"\b(?:Schema::|DB::(?:transaction|beginTransaction|commit|rollBack)|lockForUpdate|sharedLock|ALTER TABLE|DROP TABLE|CREATE INDEX)",
    "fallback": r"\b(?:try|catch|except|rescue|optional|data_get)\b|\?\?|\?:",
    "values": r"\b(?:true|false|null|None|0)\b|\[\s*\]|''|\"\"",
    "architecture": r"\b(?:interface|trait)\s+\w+|\bclass\s+\w*(?:Service|Repository|Factory|Adapter)\b",
    "access": r"\b(?:DB::(?:raw|select|table)|whereRaw|selectRaw|Eloquent|PDO|SELECT\s+.+?\s+FROM)",
}
SIGNALS["effects"] += r"|\b(?:create|updateOrCreate|firstOrCreate|save(?:Quietly)?|update|delete|destroy|upsert|insert(?:GetId|OrIgnore)?|increment|decrement|attach|detach|sync|push|restore|forceDelete|truncate)\s*\("
SIGNALS["database"] += r"|\b(?:DROP INDEX|INSERT INTO|DELETE FROM|UPDATE\s+\w+\s+SET|FOR UPDATE|lock\s*\()"
SIGNALS["values"] += r"|(?<![=!<>])(?:===?|!==?)(?!=)|\b(?:empty|isset|array_filter|round|ceil|floor|setTimezone|Boolean|parseInt)\s*\(|\((?:int|float|bool|string)\)"
SIGNALS["fallback"] += r"|\|\||\?\."
SIGNALS["access"] += r"|\b[A-Z]\w*::(?:query|where|find|with)\s*\("
SIGNALS["architecture"] += r"|\b(?:abstract\s+class|class\s+\w*(?:Helper|Manager|Provider|Builder|Facade))\b"
KINDS = set(SIGNALS) | {"comments","dependencies","signature","ui","imports"}
DECL = re.compile(r"\b(?:function|def)\s+&?\s*(\w+)\s*\([^)]*\)(?:[ \t]*(?:->|:)[ \t]*[?\w|]+(?=\s*[:{;]))?")
TOKENS = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\x60(?:\\.|[^\x60\\])*\x60|(?P<comment>/\*[\s\S]*?\*/|<!--.*?-->|//[^\n]*|\#(?!\[)[^\n]*)""",re.S)


def migration(path):
    p=PurePosixPath(path.lower())
    return "migrations" in p.parts and p.suffix in (".php",".sql",".py")


def validate(files, paths, permissions):
    require(isinstance(permissions,dict) and permissions.keys() <= set(paths),"Permission outside scope")
    for path in paths:
        rules=permissions.get(path,{})
        require(isinstance(rules,dict) and rules.keys() <= KINDS and all(
            isinstance(v,str) and 12<=len(v.strip())<=500 for v in rules.values()),"Invalid maintenance permission")
        require(not (migration(path) and path in files),"Existing migrations are immutable")
        name=PurePosixPath(path.lower()).name
        if name in MANIFESTS or re.fullmatch(r"requirements.*\.(txt|in)",name):
            require("dependencies" in rules,"Dependency changes require approval")


def comments(path,source):
    ext=PurePosixPath(path.lower()).suffix
    if ext==".py":
        try:
            tokens=tokenize.generate_tokens(StringIO(source).readline)
            result=[t.string for t in tokens if t.type==tokenize.COMMENT]
            for node in ast.walk(ast.parse(source)):
                if isinstance(node,(ast.Module,ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)):
                    doc=ast.get_docstring(node,clean=False)
                    if doc is not None:
                        result.append(doc)
            return result
        except (SyntaxError,tokenize.TokenError) as error:
            raise ValueError("Cannot check Python comments") from error
    if ext in (".md",".txt",".json",".csv"):
        return []
    found=[m.group() for m in TOKENS.finditer(source) if m.lastgroup=="comment"
           and (not m.group().startswith("#") or ext in (".php",".sh",".yaml",".yml",".rb"))]
    if ext==".sql":
        found.extend(re.findall(r"--[^\n]*",source))
    return found


def migration_header(text,notes):
    require(len(notes)==1 and notes[0].startswith("/*"),"One migration class comment required")
    note=notes[0]
    body=note[2:-2]
    require(re.search(r"[a-zA-Z]{3}",body) and all(not ch.isalpha() or ch.isascii() for ch in body)
            and re.match(r"\s*(?:return\s+new\s+)?(?:final\s+)?class\b",text.partition(note)[2]),
            "Expected an English field block above migration class")
    require(not re.search(r"\$table\s*->\s*\w+\s*\(\s*\$",text),
            "Dynamic migration fields require explicit declarations")
    for field in re.findall(r"""\$table\s*->\s*(?!(?:index|unique|foreign|primary|drop\w*|rename\w*)\b)\w+\s*\(\s*['"]([\w]+)['"]""",text):
        require(len(re.findall(r"\b"+re.escape(field)+r"\b\s*[-:–]\s*[A-Za-z][^\n*]{4,}",body))==1,"Missing field in migration header: "+field)


def signals(path,before,after):
    old,new=before.splitlines(),after.splitlines()
    flags=set()
    hunks=[]
    for op,a,b,c,d in SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
        if op=="equal":
            continue
        left,right=old[a:b],new[c:d]
        hunks.append([a+1,b-a,c+1,d-c])
        if path.endswith((".php",".vue",".js",".ts",".jsx",".tsx")):
            keys=r"""['"]([\w.-]+)['"]\s*=>|(?:^|[,{])\s*['"]?([\w.-]+)['"]?\s*:(?!:)"""
            if re.findall(keys,"\n".join(left))!=re.findall(keys,"\n".join(right)):
                flags.add("contract")
            if any(re.search(r"\b(?:message|error_code|statusCode|toArray|JsonResource)\b",s) for s in left+right):
                flags.add("contract")
        if path.endswith((".vue",".jsx",".tsx")) and any(
                re.search(r"""['"\x60]|\b(?:computed|watch|visible|enabled|can\w+|show\w+|ref|reactive)\b""",s)
                for s in left+right):
            flags.add("ui")
        for key,pattern in SIGNALS.items():
            if [s.strip() for s in left if re.search(pattern,s,re.I)] != [
                    s.strip() for s in right if re.search(pattern,s,re.I)]:
                flags.add(key)
        if path.endswith((".vue",".html",".jsx",".tsx",".css")) and any(
                re.search(r"<[a-zA-Z]|\b(?:loading|pagination|disabled|permission|validate)\b",line)
                for line in left+right):
            flags.add("ui")
    if before and re.findall(r"(?m)^\s*(?:use|import|from)\s+[^\n]+",before) != re.findall(
            r"(?m)^\s*(?:use|import|from)\s+[^\n]+",after):
        flags.add("imports")
    if before and Counter(m.group() for m in DECL.finditer(before)) - Counter(m.group() for m in DECL.finditer(after)):
        flags.add("signature")
    if not before and path.endswith((".js",".jsx",".ts",".tsx",".vue")) and re.search(
            r"""(?m)^\s*import\s+(?:[^\n'"]*?from\s*)?['"](?![./])""",after):
        flags.add("imports")
    if path.endswith((".js",".jsx",".ts",".tsx",".vue")):
        modules=r"""(?:require|import)\s*\(\s*['"]([^'"]+)"""
        if set(re.findall(modules,after))-set(re.findall(modules,before)):
            flags.add("imports")
    notes=comments(path,after)
    if migration(path) and path.lower().endswith(".php"):
        migration_header(after,notes)
    elif Counter(notes)-Counter(comments(path,before)):
        flags.add("comments")
    return flags,hunks


def authorize(files,regions,replacements,permissions):
    from .scope import ranges
    validate(files,regions,permissions)
    for path, grants in permissions.items():
        if set(grants)-{"comments"}:
            require(all(str(a) in replacements.get(path,{}) for a,b in ranges(regions[path])),
                    "Bind behavioral permission to exact approved region replacements: "+path)


def conventions(files,paths):
    usage=Counter()
    helpers=set()
    for path in sorted(paths):
        if path not in files or not path.endswith((".php",".vue",".ts",".js")):
            continue
        text=files[path][0].decode()
        usage["sql"]+=len(re.findall(r"\b(?:DB::(?:raw|table|select)|whereRaw|selectRaw|PDO)\b",text))
        usage["eloquent"]+=len(re.findall(r"\b(?!DB::)[A-Z]\w*::(?:query|where|with|find)\b",text))
        helpers.update(DECL.findall(text))
    styles=[name for name,count in usage.items() if count]
    return dict(access=styles[0] if len(styles)==1 else "mixed" if styles else "unknown",
                helpers=sorted(helpers)[:20])


def inspect(files,changes,permissions,tests=(),profile=None):
    validate(files,changes,{p:v for p,v in permissions.items() if p in changes})
    results={}
    for path,text in changes.items():
        before=files[path][0].decode() if path in files else ""
        flags,hunks=signals(path,before,text)
        allowed=permissions.get(path,{})
        if "dependencies" in allowed:
            flags.add("dependencies")
        guarded=flags if path in files else flags & {"comments","architecture","dependencies","fallback"}
        guarded |= flags & {"imports","contract"}
        if path not in files and not migration(path) and not (path in tests and re.fullmatch(r"tests/(?:\w+/)*\w+Test\.php",path)):
            guarded=guarded | (flags & {"database","effects"})
        if "access" in flags and profile and profile["access"] in ("sql","eloquent"):
            style=conventions({path:(text.encode(),420)},[path])["access"]
            if style not in ("unknown",profile["access"]):
                guarded.add("access")
        require(not guarded-set(allowed),"Phase 1 permission required for "+path+": "+", ".join(sorted(guarded-set(allowed))))
        results[path]=dict(hunks=hunks,signals=sorted(flags),permissions=sorted(allowed))
    return results


def report(r,details,files):
    native=r.get("native_report",{})
    qa=r.get("qa",{})
    approved=set(r.get("native",{}).get("regions",{})) if native else {
        p for task in r["tasks"].values() for p in task["paths"]}
    changed=set(native.get("changed",r.get("changes",{})))
    rows=["# Legacy Impact Report","Run "+r["id"],"Baseline "+r["baseline"],
          "Candidate "+str(native.get("candidate",r.get("candidate","NOT LOCKED"))),
          "Approved files "+str(len(approved)),"Changed files "+str(len(changed)),
          "Outside file scope "+str(len(changed-approved)),
          "QA "+native.get("verdict",qa.get("verdict","NOT RUN")),
          "Review "+r.get("review","PENDING"),"## Changed regions",
          "Ranges show old start, removed lines, new start, added lines."]
    rows.extend(["## Integrity coverage",
        "Tracked source files "+str(len(files) if files is not None else "NOT CHECKED"),
        "Hidden configuration metadata "+("checked" if native and r.get("integrity") and not native.get("scope_errors") else "NOT VERIFIED"),
        "Excluded from source context: hidden files, credentials, runtime data and configured exclusions.",
        "Rejected attempts: consult dispatch history. Direct IDE edits are not intercepted.",
        "Caller review "+str(r.get("plan",{}).get("caller_review","NOT CHECKED")),
        "Local conventions "+str(r.get("plan",{}).get("conventions","NOT CHECKED")),
        "Unverified: dynamic callers, side-effect order and semantic equivalence."])
    rows.extend("Scope error: "+s for s in native.get("scope_errors",[]))
    for path in sorted(changed):
        item=details.get(path)
        rows.append(path+" "+(str(item) if item else "NOT CHECKED"))
    if not native and files and qa:
        from .navigation import related
        edges,unresolved=related(files)
        rows.append("## Baseline callers (static candidates only)")
        for path in sorted(changed):
            callers=sorted(name for name,targets in edges.items() if path in targets)
            rows.append(f"{path} · {len(callers)} direct references · "+", ".join(callers[:25]))
        rows.append("Unresolved examples: "+", ".join(unresolved[:15]))
        rows.append(f"Unresolved or skipped project files: {len(unresolved)}. Check dynamic calls manually.")
    rows.append("## Characterization")
    rows.append("Compare each result with the frozen expected value in QC_TEST_PLAN.md." if not native
                else "External evidence only. No Managed verification.")
    if native:
        rows.extend(k+" "+v["status"] for k,v in native["cases"].items())
    for tc in r.get("cases",[]):
        if tc["category"]!="regression":
            continue
        key=tc["id"]
        previous=next((v["baseline_evidence"]["results"][key] for v in qa.get("reports",{"all":qa}).values()
                       if key in v.get("baseline_evidence",{}).get("results",{})),{})
        result=qa.get("results",{}).get(key,{})
        rows.append(f'{tc["ac"]} / {key} baseline {previous.get("status","NOT RUN")} candidate {result.get("status","NOT RUN")}')
    rows.extend(["## Manual review required",
        "Check each hunk against its AC and local conventions. Static signals cannot prove compatibility.",
        "Verify shared and dynamic callers, contracts, effect order/count, data semantics, database locks, UI and fallback behavior.",
        "Check migration field explanations and comment permission. Keep unrelated findings separate from changes."])
    return "\n\n".join(rows)+"\n"
