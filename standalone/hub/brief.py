"""Advisory task context. Never used as a gate, approval or QA evidence."""
from contextlib import closing
from base64 import urlsafe_b64encode
import json
import re

from app.safety import clean
from app.workflow.engine import require
from .navigation import EXT
from .ruleset import pointer
from .scope import pinned
from .snapshot import digest, snapshot

PROFILES = {"eco": (2, 3), "balanced": (5, 6), "deep": (12, 12)}
CLOSED = ("completed","cancelled","native_closed")


def register(commands):
    part = commands.add_parser("brief", aliases=["continue"])
    part.add_argument("run", nargs="?")
    part.add_argument("--profile", choices=PROFILES, default="balanced")
    part.add_argument("--find")
    part.add_argument("--path")
    part.add_argument("--line", type=int)
    part.add_argument("--since")
    part.add_argument("--full",action="store_true")
    part.add_argument("--page", type=int, default=1)
    part.add_argument("--target",type=int)
    commands.add_parser("project-map").add_argument("--path")
    commands.add_parser("tokens").add_argument("run")
    commands.add_parser("tasks")
    for name in ("check","watch"):
        commands.add_parser(name).add_argument("run",nargs="?")


def active(engine, project):
    with closing(engine.connect()) as db:
        return [dict(id=i,title=t,state=s,version=v) for i,t,s,v in db.execute(
            """SELECT id,json_extract(body,'$.title'),json_extract(body,'$.state'),
            json_extract(body,'$.version') FROM runs WHERE project=? AND
            json_extract(body,'$.state') NOT IN (?,?,?) ORDER BY updated DESC,rowid DESC""",
            (project,*CLOSED))]


def select(engine, project, run):
    if run:
        return run
    rows = active(engine, project)
    require(len(rows)==1, "Cần đúng một phiên mở. Xem devagent tasks và chọn ID.")
    return rows[0]["id"]


def next_action(r):
    state = r["state"]
    if state in CLOSED:
        return "read report"
    if state == "native":
        return "native-check"
    if state == "paused":
        return "resume"
    if state == "blocked":
        return "inspect QA report"
    if state == "awaiting_approval":
        return "qa-check then manual approval"
    if r.get("frontier") or r.get("pending_topics"):
        return "resolve open decisions"
    if r.get("index")==0:
        if r["mode"] in ("plan","analyze","discover","audit","review"):
            return "analysis only, promote for development"
        return "prepare plan" if r.get("gate1") else "complete discovery"
    if r.get("index")==1:
        return "build" if pinned(r.get("tasks")) else "inspect task leases and ready tasks"
    return "review evidence" if r.get("qa") else "check candidate before QA"


def search(db, project, run, files, args):
    radius, limit = PROFILES[args.profile]
    require(args.page>0 and (args.line is None or (args.path and args.line>0 and not args.find)),
            "Use --path FILE --line N or --find SYMBOL")
    require(args.path is None or args.path in files, "File not in snapshot")
    require(not args.path or args.line or args.find, "Specify --line or --find")
    if args.find is None and args.line is None:
        return {}
    if args.find is not None:
        require(re.fullmatch(r'\w{1,128}', args.find), "Expected identifier")
    db.execute("""CREATE TABLE IF NOT EXISTS brief_index(
        project TEXT, run TEXT, path TEXT, hash TEXT, query TEXT, hits TEXT,
        PRIMARY KEY(project,run,path,query))""")
    query = digest(["v1",args.find])
    candidates = [args.path] if args.path else sorted(p for p in files if p.endswith(EXT))
    indexed = {p:(sha,hits) for p,sha,hits in db.execute(
        "SELECT path,hash,hits FROM brief_index WHERE project=? AND run=? AND query=?",
        (project,"shared-v36",query))}
    offset = (args.page-1)*limit
    total, skipped, excerpts = 0, [], []
    for path in candidates:
        sha = files.entries[path][0]
        lines = None
        if args.line:
            hits = [args.line]
        else:
            cached = indexed.get(path)
            if cached and cached[0]==sha:
                hits = json.loads(cached[1])
            else:
                if files.sizes[path]>2<<20:
                    skipped.append(path)
                    continue
                try:
                    lines = clean(files[path][0].decode()).splitlines()
                except (UnicodeError, ValueError):
                    skipped.append(path)
                    continue
                hits = [i for i,line in enumerate(lines,1) if args.find in line]
                db.execute("INSERT OR REPLACE INTO brief_index VALUES(?,?,?,?,?,?)",
                           (project,"shared-v36",path,sha,query,json.dumps(hits)))
        for line in hits:
            total += 1
            if not offset < total <= offset+limit:
                continue
            if lines is None:
                lines = clean(files[path][0].decode()).splitlines()
            require(line<=len(lines), "Line unavailable")
            start = max(1,line-radius)
            prev=excerpts[-1] if excerpts else None
            if prev and prev["path"]==path and not prev["truncated"] and start<=prev.get("hits",[prev["line"]])[-1]+radius+1:
                combined="\n".join(lines[prev["start"]-1:line+radius])
                if len(combined)<=4000:
                    prev.setdefault("hits",[prev["line"]]).append(line)
                    prev.update(text=combined)
                    continue
            part = "\n".join(lines[start-1:line+radius])
            excerpts.append(dict(path=path,line=line,start=start,sha256=sha,
                                 text=part[:4000],truncated=len(part)>4000))
    return dict(matches=total, excerpts=excerpts, skipped=skipped[:20], skipped_count=len(skipped),
                next_page=args.page+1 if total>offset+limit else None,
                scope="Source hints only. Expand partial results and verify dependencies.")


def budget(result,profile,phase,target=None):
    from app.workflow.engine import packet_tokens
    limit={"eco":900,"balanced":1800,"deep":4200}[profile]
    if phase=="execute":
        limit=limit*3//4
    elif phase=="verify":
        limit=limit*2//3
    if target is not None:
        limit=min(limit,target)
    if packet_tokens(result)<=limit:
        return
    result["target_tokens"]=limit
    result["expand"]="Repeat with --full for omitted detail"
    for feature in reversed(result.get("history_hints",[])):
        for key in ("facts","contracts","decisions","roots","changed","regressions"):
            feature.pop(key,None)
        if packet_tokens(result)<=limit:
            return
    for row in reversed(result.get("excerpts",[])):
        if packet_tokens(result)<=limit:
            return
        row.pop("text",None)
        row["truncated"]=True
    if packet_tokens(result)>limit:
        result["over_budget"]="Retained task state and warnings"


def delta(db,result,project,args):
    db.execute("""CREATE TABLE IF NOT EXISTS brief_receipts(
        project TEXT,cursor TEXT,scope TEXT,fields TEXT,PRIMARY KEY(project,cursor))""")
    scope=digest(["395",result["id"],args.profile,args.path,args.find,args.line,args.page,getattr(args,"target",None)])
    allowed=("excerpts","tasks","acceptance","reports","peers","scope","title","mode","execution","profile")
    fields={k:digest(v) for k,v in result.items() if k in allowed and v
            and (k!="excerpts" or all("text" in row for row in v))}
    fields["_rows"]=[digest(row) if "text" in row else None for row in result.get("excerpts",[])]
    previous=db.execute("SELECT fields FROM brief_receipts WHERE project=? AND cursor=? AND scope=?",
                        (project,args.since,scope)).fetchone()
    db.execute("INSERT OR REPLACE INTO brief_receipts VALUES(?,?,?,?)",
               (project,result["cursor"],scope,json.dumps(fields)))
    db.execute("""DELETE FROM brief_receipts WHERE project=? AND rowid NOT IN
        (SELECT rowid FROM brief_receipts WHERE project=? ORDER BY rowid DESC LIMIT 128)""",(project,project))
    if previous:
        original=result.copy()
        original["excerpts"]=list(result.get("excerpts",[]))
        old=json.loads(previous[0])
        reused=[k for k,v in fields.items() if k!="_rows" and old.get(k)==v]
        if "excerpts" not in reused and old.get("excerpts") and result.get("excerpts"):
            unchanged=old.get("_rows",[])
            for n,row in enumerate(result["excerpts"]):
                if "text" in row and digest(row) in unchanged:
                    result["excerpts"][n]={"reuse_excerpt":unchanged.index(digest(row))}
        if reused:
            for k in reused:
                del result[k]
            result["reuse_from_since"]=reused
        from app.workflow.engine import packet_tokens
        if "matches" not in original:
            original.pop("excerpts",None)
        if packet_tokens(result)>=packet_tokens(original):
            result.clear()
            result.update(original)


def usage_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS brief_usage(
        project TEXT,run TEXT,phase TEXT,requests INTEGER,tokens INTEGER,reference INTEGER,
        unchanged INTEGER,delta INTEGER,PRIMARY KEY(project,run,phase))""")


def tokens(engine,project,run):
    engine.read(project,run)
    with closing(engine.connect()) as db,db:
        usage_table(db)
        rows=db.execute("""SELECT phase,requests,tokens,reference,unchanged,delta FROM brief_usage
            WHERE project=? AND run=? ORDER BY phase""",(project,run)).fetchall()
    return dict(run=run,unit="cl100k local brief JSON only",provider_usage="unknown",
                phases={phase:dict(requests=n,tokens=t,without_cursor=ref,saved=ref-t,
                                   unchanged=u,delta=d) for phase,n,t,ref,u,d in rows})


def build(engine, project, args):
    run = select(engine,project,args.run)
    r = engine.read(project,run)
    require(r.get("protocol")==6, "Legacy history only")
    manifest, files = snapshot(engine.folder)
    current = digest(manifest)
    phase = "native" if r.get("execution")=="native" else r["step"]
    plan = r.get("plan",{})
    result = dict(id=run,version=r["version"],state=r["state"],mode=r["mode"],
                  execution=r.get("execution","managed"),phase=phase,profile=args.profile,
                  title=r["title"],reports=r["reports"],next=next_action(r),
                  baseline_changed=current!=r["baseline"],gate1=bool(r.get("gate1")),
                  approval=bool(r.get("approval") and r.get("approval")==r.get("package")),
                  peers=r.get("recovery",{}).get("members",{}))
    if note:=pointer(files.project):
        result["project_rules"]=note
    if r.get("native") and r.get("integrity")!=digest(files.integrity):
        result.update(baseline_changed=True,next="check hidden configuration drift")
        current=digest([current,files.integrity])
    if result["baseline_changed"] and result["execution"]=="managed" and r["state"] not in CLOSED:
        result["next"]="check drift before proceeding"
    with closing(engine.connect()) as db, db:
        details = search(db,project,run,files,args)
        from . import intelligence
        details.update(intelligence.hints(db,project,r,manifest,files,details,args))
        full=getattr(args,"full",False)
        from app.workflow.engine import packet_tokens
        target=getattr(args,"target",None)
        require(target is None or (not full and 300<=target<=4200),"Use a target of 300 to 4200 without --full")
        from .scheduler import wave
        from .factory import current_rules
        stale_rules=bool(plan and result["execution"]=="managed" and not current_rules(plan))
        if stale_rules:
            result.update(approval=False,next="inspect prior rules and reopen Phase 1 before execution")
        if phase=="execute" and result["execution"]=="managed":
            r["ready"]=wave(db,project,r,result["baseline_changed"] or stale_rules)
        cursor = digest(["3.10.5",stale_rules,r["ready"],target,project,run,r["version"],current,full,args.profile,args.find,args.path,args.line,args.page,details])
        cursor="c"+urlsafe_b64encode(bytes.fromhex(cursor)).decode("ascii").rstrip("=")
        result.update(cursor=cursor)
        result.update(details,decisions={k:[v.get("topic"),v["answer"]] for k,v in r["decisions"].items()},
                      frontier=list(r["frontier"]),pending=list(r.get("pending_topics",{})),
                      tasks={k:v["state"] for k,v in r["tasks"].items()},ready=r["ready"],
                      acceptance=list(plan.get("ac",{})),qa=r.get("qa",{}).get("verdict"))
        if not full:
            budget(result,args.profile,phase,target)
        reference=packet_tokens(result)
        if args.since==cursor:
            result={k:result[k] for k in ("id","version","phase","state","cursor","baseline_changed","next")}
            result["unchanged"]=True
        elif not full:
            delta(db,result,project,args)
        usage_table(db)
        db.execute("""INSERT INTO brief_usage VALUES(?,?,?,1,?,?,?,?)
            ON CONFLICT(project,run,phase) DO UPDATE SET requests=requests+1,tokens=tokens+excluded.tokens,
            reference=reference+excluded.reference,unchanged=unchanged+excluded.unchanged,delta=delta+excluded.delta""",
            (project,run,phase,packet_tokens(result),reference,int("unchanged" in result),
             int("reuse_from_since" in result or any("reuse_excerpt" in x for x in result.get("excerpts",[])))))
        require(engine.get(db,project,run)["version"]==r["version"], "Run changed, retry")
        engine.record(db,project,phase,"brief",{k:v for k,v in vars(args).items() if k!="root"},result)
    return result
