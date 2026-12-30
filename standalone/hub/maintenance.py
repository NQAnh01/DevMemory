import ast
from collections import Counter
from difflib import SequenceMatcher
from io import StringIO
from pathlib import PurePosixPath
import re
import tokenize

from app.workflow.engine import require
from . import ruleset


VERSION="3.10.5"
RULES={
    "R01":("gate","Require cited discovery before planning"),
    "R02":("gate","Cover roots, callers, dependencies and rule files"),
    "R03":("review","Resolve unknowns, contradictions and dynamic links"),
    "R04":("gate","Answer the entire open frontier together"),
    "R05":("gate","Reuse valid decisions and reject duplicate questions"),
    "R06":("gate","Require a current human-approved package"),
    "R07":("gate","Enforce approved files and regions"),
    "R08":("review","Preserve legacy statements and verify behavior"),
    "R09":("review","Separate unrelated findings from requested edits"),
    "R10":("review","Reject unbound broad edits and refactors"),
    "R11":("gate","Reject formatting churn"),
    "R12":("approval","Require comment permission"),
    "R13":("approval","Require permission for dependencies and imports"),
    "R14":("approval","Review architecture changes"),
    "R15":("gate","Limit local Git operations to the allowlist"),
    "R16":("gate","Protect local work and baseline"),
    "R17":("gate","Freeze existing tests and locked cases"),
    "R18":("gate","Require complete evidence on the current candidate"),
    "R19":("gate","Bind cases to approved acceptance criteria"),
    "R20":("gate","Require consent for external sharing"),
    "R21":("gate","Require verified zero cost"),
    "R22":("gate","Separate QA and implementation"),
    "R23":("review","Follow local module conventions"),
    "R24":("approval","Preserve Eloquent access patterns"),
    "R25":("approval","Preserve SQL access patterns"),
    "R26":("review","Inventory compatible helpers before adding new ones"),
    "R27":("review","Minimize changes to existing functions"),
    "R28":("review","Compare isolated alternatives for shared callers"),
    "R29":("approval","Review callable signatures"),
    "R30":("approval","Review API response compatibility"),
    "R31":("approval","Preserve transaction, queue, retry and effect boundaries"),
    "R32":("approval","Ask before adding explanations"),
    "R33":("gate","Require one English field block above a new migration class"),
    "R34":("review","Match nearby declaration names"),
    "R35":("review","Avoid unnecessary abstractions"),
    "R36":("approval","Review UI changes against the approved scope"),
}
GUARDS={"comments":["R12","R32"],"imports":["R13"],"dependencies":["R13"],
        "architecture":["R14","R35"],"signature":["R29"],"contract":["R30"],
        "effects":["R31"],"database":["R31"],"access":["R24","R25"],"ui":["R36"],
        "values":["R08"],"fallback":["R08"],"naming":["R34"],"reuse":["R26"],
        "structure":["R09","R10","R27"]}


def policy():
    from .snapshot import digest
    return digest([VERSION,RULES,GUARDS,SIGNALS,sorted(MANIFESTS),DECL.pattern,TOKENS.pattern])


def registry():
    return {key:dict(priority="P0" if key<="R22" else "P1",control=kind,rule=text)
            for key,(kind,text) in RULES.items()}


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
SIGNALS["effects"]+=r"|\b(?:dispatchAfterResponse|dispatchNow|dispatchIf|afterCommit|onQueue|onConnection|retryUntil|backoff|release|delay|tries|timeout|retry|ShouldQueue|notifyNow|sendNow|enqueue|emitTo)\b"
SIGNALS["database"]+=r"|\b(?:beginTransaction|commit|rollBack|transaction|lockForUpdate|sharedLock|withoutEvents|savepoint|transactionLevel)\b"
SIGNALS["contract"]+=r"|\b(?:setStatusCode|withHeaders|setHeader|json_encode|responseCode|statusText|JsonSerializable|middleware)\b"
SIGNALS["architecture"]+=r"|\b(?:extends|implements|singleton|bind|mixin|namespace)\b"
SIGNALS["access"]+=r"|\b(?:DB::(?:statement|insert|update|delete|connection)|joinRaw|orderByRaw|[A-Z]\w*::(?:where\w+|findOrFail|firstOrFail))\b"
KINDS = {"structure","naming","reuse"} | set(SIGNALS) | {"comments","dependencies","signature","ui","imports"}
DECL = re.compile(r"\b(?:function|def)\s+&?\s*(\w+)\s*\([^)]*\)(?:[ \t]*(?:->|:)[ \t]*[?\w|]+(?=\s*[:{;]))?")
TOKENS = re.compile(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|\x60(?:\\.|[^\x60\\])*\x60|(?P<comment>/\*[\s\S]*?\*/|<!--.*?-->|//[^\n]*|\#(?!\[)[^\n]*)""",re.S)


def migration(path):
    p=PurePosixPath(path.lower())
    return "migrations" in p.parts and p.suffix in (".php",".sql",".py")


def validate(files, paths, permissions):
    require(isinstance(permissions,dict) and permissions.keys() <= set(paths),"Permission outside scope")
    for path in paths:
        rules=permissions.get(path,{})
        require(isinstance(rules,dict) and all(k in KINDS or ruleset.ID.fullmatch(k) for k in rules) and all(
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
    implicit={"id":["id"],"timestamps":["created_at","updated_at"],"timestampsTz":["created_at","updated_at"],
              "nullableTimestamps":["created_at","updated_at"],"rememberToken":["remember_token"],
              "softDeletes":["deleted_at"],"softDeletesTz":["deleted_at"],"uuid":["uuid"],"ulid":["ulid"]}
    fields={field for method in re.findall(r"\$table\s*->\s*(\w+)\s*\(\s*\)",text)
            for field in implicit.get(method,[])}
    fields.update(re.findall(r"""\$table\s*->\s*(?!(?:index|unique|foreign|primary|drop\w*|rename\w*)\b)\w+\s*\(\s*['"]([\w]+)['"]""",text))
    for field in sorted(fields):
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
    if path.lower().endswith((".vue",".jsx",".tsx")) and re.search(r"<[a-zA-Z]",after) and not before:
        flags.add("ui")
    if path.lower().endswith((".css",".scss",".sass",".less",".html",".blade.php")) and before!=after:
        flags.add("ui")
    if path.lower().endswith((".vue",".jsx",".tsx")):
        markup=r"(?is)<(?:template|style)\b.*?</(?:template|style)\s*>"
        if re.findall(markup,before)!=re.findall(markup,after):
            flags.add("ui")
        if any(re.search(r"\b(?:v-if|v-show|v-model|v-bind|readonly|hidden|aria-\w+|className)\b",s)
               for s in set(old).symmetric_difference(new)):
            flags.add("ui")
    if before and path.lower().endswith((".js",".ts",".vue",".jsx",".tsx")):
        arrow=r"(?m)\b(?:let|const|var)\s+\w+\s*=\s*(?:async\s*)?\w+\s*=>"
        if Counter(re.findall(arrow,before))-Counter(re.findall(arrow,after)):
            flags.add("signature")
    if before:
        signature=r"(?m)^[ \t]*(?:(?:public|protected|private|export|static|async|final|abstract)\s+)*(?:function\s+&?\w+|(?:const|let|var)\s+\w+\s*=\s*(?:async\s*)?)\s*\([^)]*\)\s*(?::\s*[\w\\?|&]+)?"
        if Counter(re.findall(signature,before))-Counter(re.findall(signature,after)):
            flags.add("signature")
        removed=Counter(comments(path,before))-Counter(comments(path,after))
        if removed:
            flags.add("comments")
    if not before and path.endswith(".py"):
        try:
            if any(isinstance(node,(ast.Import,ast.ImportFrom)) for node in ast.walk(ast.parse(after))):
                flags.add("imports")
        except SyntaxError as error:
            raise ValueError("Invalid Python candidate") from error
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


def naming(names):
    styles=Counter("snake" if "_" in name.strip("_") else "camel" for name in names
                   if "_" in name.strip("_") or re.search(r"[a-z][A-Z]",name))
    return next(iter(styles)) if len(styles)==1 else "mixed" if styles else "unknown"


def local_profile(files,path,profile):
    before=files[path][0].decode() if path in files else ""
    nearby=(profile or {}).get("modules",{}).get(str(PurePosixPath(path).parent),{})
    local=conventions(files,[path])
    access=local["access"]
    if access=="unknown":
        access=nearby.get("access","unknown")
    if access=="unknown":
        access=(profile or {}).get("access","unknown")
    style=naming(DECL.findall(before))
    if style=="unknown":
        style=nearby.get("naming","unknown")
    return access,style


def plan_profile(files,inputs,paths):
    profile=conventions(files,inputs)
    modules={}
    for folder in sorted({str(PurePosixPath(p).parent) for p in paths}):
        neighbors=[p for p in inputs if str(PurePosixPath(p).parent)==folder]
        sample=conventions(files,neighbors)
        modules[folder]=dict(access=sample["access"],naming=naming(sample["helpers"]))
    profile["modules"]=modules
    if hasattr(files,"project"):
        # Pinned in the plan, so a later edit of the rule set cannot change what was approved.
        profile["project"]=ruleset.relevant(files.project,paths)
    return profile


def method_access(path,before,hunks):
    if not path.endswith(".php") or not before:
        return "unknown"
    starts=[n for n,line in enumerate(before.splitlines(),1) if DECL.search(line)]
    styles=set()
    lines=before.splitlines()
    for start,removed,_,_ in hunks:
        enclosing=[n for n in starts if n<=start]
        if not enclosing:
            continue
        first=enclosing[-1]
        last=next((n for n in starts if n>first),len(lines)+1)
        if start+removed>last:
            continue
        body="\n".join(lines[first-1:last-1])
        styles.add(conventions({path:(body.encode(),420)},[path])["access"])
    return next(iter(styles)) if len(styles)==1 else "unknown"


def minimal(path,before,text,hunks,profile,files):
    existing=DECL.findall(before)
    introduced=list((Counter(DECL.findall(text))-Counter(existing)).elements())
    access,style=local_profile(files,path,profile)
    method=method_access(path,before,hunks)
    if method in ("sql","eloquent"):
        access=method
    flags=set()
    if style in ("snake","camel") and any(naming([n]) not in ("unknown",style) for n in introduced):
        flags.add("naming")
    if set(introduced).intersection((profile or {}).get("helpers",[])):
        flags.add("reuse")
    if before and (len(introduced)>1 or len(existing)>len(DECL.findall(text))):
        flags.add("structure")
    changed=sum(max(b,d) for a,b,c,d in hunks)
    return flags,dict(lines=changed,local_access=access,naming=style,added_functions=sorted(introduced)[:12])


def inspect(files,changes,permissions,tests=(),profile=None):
    validate(files,changes,{p:v for p,v in permissions.items() if p in changes})
    results={}
    for path,text in changes.items():
        before=files[path][0].decode() if path in files else ""
        flags,hunks=signals(path,before,text)
        extra,metrics=minimal(path,before,text,hunks,profile,files)
        if path not in tests and not migration(path):
            flags.update(extra)
        allowed=permissions.get(path,{})
        if "dependencies" in allowed:
            flags.add("dependencies")
        guarded=flags if path in files else flags & {"comments","architecture","dependencies","fallback"}
        if "architecture" in guarded and (path in tests or migration(path)):
            base=r"\\?(?:PHPUnit\\Framework\\|Tests\\)?TestCase" if path in tests else r"\\?(?:Illuminate\\Database\\Migrations\\)?Migration"
            rest=re.sub(r"\bextends\s+"+base+r"\b","",text,count=1)
            if path in tests:
                rest=re.sub(r"(?m)^\s*namespace\s+Tests(?:\\\w+)*\s*;","",rest,count=1)
            if not re.search(SIGNALS["architecture"],rest,re.I):
                guarded.discard("architecture")
        guarded |= flags & {"imports","contract","naming","reuse","structure","ui"}
        if path not in files and not migration(path) and not (path in tests and re.fullmatch(r"tests/(?:\w+/)*\w+Test\.php",path)):
            guarded=guarded | (flags & {"database","effects"})
        if "access" in flags and metrics["local_access"] in ("sql","eloquent"):
            style=conventions({path:(text.encode(),420)},[path])["access"]
            if style not in ("unknown",metrics["local_access"]):
                guarded.add("access")
        # Plans made before project rule sets existed keep the strict behavior.
        project=(profile or {}).get("project")
        if project is not None and "access" not in project["enable"]:
            guarded=guarded-{"access"}
        denied=guarded-set(allowed)
        ids=sorted({rule for kind in denied for rule in GUARDS[kind]})
        missed=[rule for rule in ruleset.broken((project or {}).get("rules",[]),path,before,text) if rule["id"] not in allowed]
        require(not missed,"Project rule not met for "+path+": "+" ".join(rule["id"]+" "+rule["text"] for rule in missed))
        require(not denied,"Phase 1 permission required for "+path+": "+", ".join(sorted(denied))+" "+" ".join(ids))
        results[path]=dict(hunks=hunks,signals=sorted(flags),permissions=sorted(allowed),metrics=metrics)
    return results


def protect(invariants,files,proposed):
    for key,proof in invariants.items():
        path=proof["file"]
        src=files[path][0].decode().splitlines()
        dst=proposed[path][0].decode().splitlines()
        index=proof["line"]-1
        require(0<=index<len(src) and src[index].strip()==proof["quote"],"R08 stale legacy citation")
        if src!=dst:
            require(src.count(src[index])==dst.count(src[index]) and any(
                a<=index<a+length for a,b,length in SequenceMatcher(None,src,dst,autojunk=False).get_matching_blocks()),
                "R08 Legacy invariant removed or moved: "+key)


def audit(r,details):
    plan=r.get("plan",{})
    native=r.get("native_report",{})
    qa=r.get("qa",{})
    rows=["# Rule audit "+VERSION,"Run "+r["id"],"Policy "+str(plan.get("rule_set","Native observation only")),
          "Static controls do not establish business correctness. Check each listed hunk against the approved AC.",
          "QA "+str(qa.get("verdict","NOT RUN")),"## Scope and reuse"]
    for key,task in r.get("tasks",{}).items():
        rows.append(key+" · "+", ".join(task["criteria"])+" · "+", ".join(task["paths"]))
    for path,reason in sorted(plan.get("alternatives",{}).items()):
        rows.append("R28 "+path+" · "+reason)
    for path,item in sorted(details.items()):
        rows.append(path+" · "+str(item.get("metrics",{}))+" · "+str(item.get("hunks",[])))
    rows.append("## Legacy invariants")
    for ac,proof in plan.get("invariants",{}).items():
        tests=[case["id"] for case in r.get("cases",[]) if case["ac"]==ac and case["category"]=="regression"]
        verdicts=[key+" "+qa.get("results",{}).get(key,{}).get("status","NOT RUN") for key in tests]
        rows.append(ac+" · "+proof["file"]+"#"+str(proof["line"])+" · "+(", ".join(verdicts) or "NOT RUN"))
    rows.append("## Controls and review obligations")
    for key,(kind,label) in RULES.items():
        hits=[p for p,info in details.items() if any(key in GUARDS[k] for k in info.get("signals",[]))]
        rows.append(key+" · "+kind+" · "+label+" · "+(", ".join(hits) if hits else "No specific signal recorded"))
    project=plan.get("conventions",{}).get("project")
    if project:
        rows.append("## Project rules "+(", ".join(project["sets"]) or "none"))
        if "access" not in project["enable"]:
            rows.append("R24 and R25 · off for this project")
        for rule in project["rules"]:
            rows.append(rule["id"]+" · "+("gate" if "forbid" in rule or "match" in rule else "review")+" · "+rule["text"])
    rows.extend(native.get("scope_errors",[]))
    return "\n\n".join(rows)+"\n"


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
