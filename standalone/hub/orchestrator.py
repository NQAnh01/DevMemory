"""Foreground coordinator. Only the ordinary Factory can submit, run QA or approve."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import json
import os
import stat
import re
import subprocess
import time
import uuid

from app.safety import clean
from app.workflow.engine import live, require
from . import factory, lifecycle, recovery, workers
from .core import CODERS, Hub, difficulty
from . import scheduler, maintenance
from .snapshot import digest, snapshot


def register(commands):
    part=commands.add_parser("dispatch")
    part.add_argument("run")
    part.add_argument("version",type=int)
    part.add_argument("task")
    part.add_argument("--adaptive",action="store_true")
    part.add_argument("--routes-file",type=Path)
    part.add_argument("--file",required=True,type=Path)
    part.add_argument("--auto-qa",action="store_true")
    for name in ("dispatch-resume","dispatch-reconcile","dispatch-status"):
        part=commands.add_parser(name)
        part.add_argument("run")
        if name=="dispatch-resume":
            part.add_argument("--retry-rejected",action="store_true")
        if name!="dispatch-status":
            part.add_argument("job")
    commands.add_parser("routes")
    commands.add_parser("pool-reset").add_argument("pool")


def init(db):
    scheduler.init(db)
    db.execute("""CREATE TABLE IF NOT EXISTS cli_jobs(
        id TEXT PRIMARY KEY,project TEXT,run TEXT,task TEXT,grant TEXT UNIQUE,
        body TEXT,state TEXT,answer TEXT,updated INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS cli_attempts(
        call_id INTEGER PRIMARY KEY,job TEXT,nonce TEXT,profile TEXT,pool TEXT,
        container TEXT,result TEXT,reset INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS cli_pools(
        pool TEXT PRIMARY KEY,reason TEXT,until INTEGER)""")


def status(hub,run):
    with hub.db() as db:
        init(db)
        entries=[dict(row) for row in db.execute("""
            SELECT j.id AS job,j.task,j.state,j.updated,a.profile,a.pool,a.result,a.nonce,
            a.container,a.reset,c.model,c.sent,c.received FROM cli_jobs j
            LEFT JOIN cli_attempts a ON j.id=a.job LEFT JOIN calls c ON c.rowid=a.call_id
            WHERE j.project=? AND j.run=? ORDER BY j.updated DESC,a.call_id DESC LIMIT 50""",
            (hub.project,run))]
        for entry in entries:
            if entry["state"]=="RUNNING" and entry["result"]=="pending":
                entry["owner"]=scheduler.owner(hub,entry["job"])
                entry["age_seconds"]=max(0,int(time.time())-entry["updated"])
                if entry["owner"]=="RECONCILE_REQUIRED":
                    entry["next"]="dispatch-reconcile"
                elif entry["age_seconds"]>180:
                    entry["next"]="Inspect overdue worker and do not retry"
            elif entry["state"]=="PROPOSED":
                entry["next"]="dispatch-resume"
        return entries


def availability(db,project,targets):
    blocked=dict(db.execute("SELECT pool,until FROM cli_pools WHERE until IS NULL OR until>?",(time.time(),)))
    busy={r[0] for r in db.execute("""SELECT a.pool FROM cli_attempts a JOIN cli_jobs j ON j.id=a.job
        WHERE j.state='RUNNING' AND a.result='pending'""")}
    recent=db.execute("""SELECT a.profile,a.pool,c.model FROM cli_attempts a JOIN cli_jobs j ON j.id=a.job
        JOIN calls c ON c.rowid=a.call_id WHERE j.project=? AND j.state='SUBMITTED'
        AND a.result='ok' AND j.updated>? ORDER BY j.updated DESC LIMIT 32""",(project,time.time()-86400))
    recent={tuple(row) for row in recent}
    stats={}
    for pool,model,status in db.execute("""SELECT a.pool,c.model,a.result
            FROM cli_attempts a JOIN calls c ON c.rowid=a.call_id
            WHERE c.project=? AND c.at>? AND a.result!='pending' ORDER BY c.rowid DESC LIMIT 128""",
            (project,time.time()-86400)):
        stats.setdefault((pool,model),[]).append(status)
    def quality(item):
        sample=stats.get((item["pool"],item["model"]),[])[:8]
        ok=sample.count("ok")
        return dict(attempts=len(sample),successes=ok,estimate=(ok+1)/(len(sample)+2))
    return {k:dict(history=quality(v),state="COOLDOWN" if v["pool"] in blocked else "BUSY" if v["pool"] in busy else "ELIGIBLE",
                   retry_at=blocked.get(v["pool"]),submitted=(k,v["pool"],v["model"]) in recent,
                   quota="unknown") for k,v in targets.items()}


def pools(hub):
    with hub.db() as db:
        init(db)
        return [dict(row) for row in db.execute("SELECT * FROM cli_pools WHERE until IS NULL OR until>?",
                                                  (time.time(),))]


def validate(engine,project,grant,db):
    r=engine.get(db,project,grant["run"])
    task=grant["task"]
    require(r.get("protocol")==6 and r.get("factory")==3 and r.get("execution","managed")=="managed"
            and scheduler.compatible(db,project,r,task,grant["version"]) and r["index"]==1 and task in r["tasks"],
            "Wrong phase, task or version")
    role=r.get("plan",{}).get("dispatch",{}).get(task)
    require(role in CODERS and role==grant["role"] and r["package"]==grant["package"]==factory.package(r),
            "Dispatch outside approved package")
    factory.check_role(r,role)
    recovery.peer_check(engine,db,r)
    t=r["tasks"][task]
    approved=next(item for item in r["plan"]["tasks"] if item["id"]==task).get("resources",{})
    require(approved==t.get("resources",{}) and ("targets" not in grant or
            grant.get("resources",{})=={digest(k):v for k,v in approved.items()}),"Resource grant changed")
    require(live(t,time.time()) and digest(t["lease"])==grant["lease_hash"],"Stale task lease")
    factory.check_overlaps(db,project,r["id"],t["paths"])
    manifest,files=snapshot(engine.folder)
    require(digest(manifest)==r["baseline"],"Workspace changed")
    return r,files


def prepare(engine,hub,args,request):
    require(set(request)=={"brief","lease","routes","cases"} and isinstance(request["brief"],str)
            and 0<len(request["brief"].strip())<=64000 and isinstance(request["lease"],str)
            and isinstance(request["routes"],dict) and isinstance(request["cases"],list),
            "Expected sanitized brief, lease, routes and cases")
    with closing(engine.connect()) as db:
        r=engine.get(db,hub.project,args.run)
        role=r.get("plan",{}).get("dispatch",{}).get(args.task)
        grant=dict(project=hub.project,run=args.run,version=args.version,task=args.task,
                   role=role,lease_hash=digest(request["lease"]),package=r.get("package"),qa=args.auto_qa)
        require(args.version==r["version"],"Stale version")
        r,_=validate(engine,hub.project,grant,db)
    paired=len(r.get("recovery",{}).get("members",{}))>1
    tier="hard" if difficulty(r,args.task) or paired else "easy"
    route=request["routes"].get(role+"."+tier)
    require(isinstance(route,list) and 1<=len(route)<=8 and all(isinstance(k,str) for k in route)
            and len(set(route))==len(route),"Missing or invalid route for "+role+"."+tier)
    profiles=workers.policy()
    grant["targets"]={key:workers.profile(profiles,key,hub.project) for key in route}
    if getattr(args,"adaptive",False):
        with hub.db() as db:
            init(db)
            states=availability(db,hub.project,grant["targets"])
        route=sorted(route,key=lambda k:(states[k]["state"]!="ELIGIBLE",-states[k]["history"]["estimate"],not states[k]["submitted"]))
        grant["adaptive"]=True
    grant["order"]=route
    grant["tier"]=tier
    t=r["tasks"][args.task]
    grant["resources"]={digest(k):v for k,v in t.get("resources",{}).items()}
    grant["paths"]=[digest(os.fsencode(engine.folder/path)) for path in t["paths"]]
    grant["cases"]=factory.validate_cases(r,t,request)
    grant["prompt"]=clean(json.dumps(dict(task=args.task,goal=t["goal"],regions=t["regions"],
        criteria={k:r["plan"]["ac"][k] for k in t["criteria"]},brief=request["brief"],
        **({"access":r["plan"]["conventions"]["access"]} if r["plan"].get("conventions",{}).get("access") in ("sql","eloquent") else {}),
        **({"project_rules":[x["id"]+" "+x["text"] for x in own]} if (own:=r["plan"].get("conventions",{}).get("project",{}).get("rules")) else {}),
        instruction=maintenance.BRIEF+' Return only JSON {"files":{"approved/path":"complete replacement text"}}. No tools.'),
        ensure_ascii=False,separators=(",",":")))
    require(request["lease"] not in grant["prompt"],"Lease disclosure")
    return grant


def private(hub, job, kind, value=None):
    require(re.fullmatch("[0-9a-f]{32}",job),"Invalid checkpoint")
    path=hub.path.parent/("dispatch-"+job+"."+kind)
    if value is not None:
        with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w",encoding="utf8") as out:
            out.write(value)
            out.flush()
            os.fsync(out.fileno())
        return
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as src:
        info=os.fstat(src.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and not info.st_mode&0o077
                and info.st_uid==os.getuid() and info.st_size<=32000000,"Unsafe checkpoint")
        return src.read().decode()


def enabled(db,project):
    row=db.execute("SELECT body FROM policies WHERE project=?",(project,)).fetchone()
    policy=json.loads(row[0]) if row else {}
    require(policy.get("enabled") is True and policy.get("daily")==0,"Hybrid and zero daily budget required")


def checkpoint(hub,grant):
    key=digest(grant)
    job=uuid.uuid4().hex
    with hub.db() as db:
        enabled(db,hub.project)
    factory.confirm(dict(id=key,dispatch=grant),"dispatch")
    with hub.db() as db:
        init(db)
        require(not db.execute("SELECT 1 FROM cli_jobs WHERE project=? AND run=? AND task=? AND json_extract(body,'$.lease_hash')=?",
                    (hub.project,grant["run"],grant["task"],grant["lease_hash"])).fetchone(),
                "Existing checkpoint for this lease. Inspect dispatch-status")
        require(not db.execute("SELECT 1 FROM calls WHERE project=? AND run=? AND task=? AND status='pending'",
                    (hub.project,grant["run"],grant["task"])).fetchone(),"Pending worker")
        private(hub,job,"request",json.dumps(grant,ensure_ascii=False))
        db.execute("INSERT INTO cli_jobs VALUES(?,?,?,?,?,?,?,NULL,?)",
                   (job,hub.project,grant["run"],grant["task"],key,json.dumps(dict(lease_hash=grant["lease_hash"],package=grant["package"],paths=grant["paths"],resources=grant["resources"])),"READY",int(time.time())))
        scheduler.event(db,hub.project,grant["run"],grant["task"],job,"READY")
    return job


def read_job(db,hub,run,job):
    row=db.execute("SELECT * FROM cli_jobs WHERE project=? AND run=? AND id=?",
                   (hub.project,run,job)).fetchone()
    require(row,"Missing job")
    grant=json.loads(private(hub,job,"request"))
    require(digest(grant)==row["grant"] and grant["run"]==run and grant["project"]==hub.project
            and grant["task"]==row["task"],"Damaged dispatch grant")
    return row,grant


def move(db,job,state,reason="",holder=""):
    row=db.execute("SELECT project,run,task FROM cli_jobs WHERE id=?",(job,)).fetchone()
    scheduler.event(db,*row,job,state,reason,holder)
    db.execute("UPDATE cli_jobs SET state=?,updated=? WHERE id=?",(state,int(time.time()),job))


def start_call(hub,job,g,key,item):
    with hub.db() as db:
        row,_=read_job(db,hub,g["run"],job)
        require(row["state"] in ("READY","WAITING"),"Checkpoint unavailable")
        enabled(db,hub.project)
        busy=scheduler.conflict(db,g,item["pool"])
        if busy:
            move(db,job,"WAITING",*busy)
            return busy
        if db.execute("SELECT 1 FROM cli_pools WHERE pool=? AND (until IS NULL OR until>?)",
                      (item["pool"],time.time())).fetchone():
            return None
        nonce=uuid.uuid4().hex
        call=db.execute("INSERT INTO calls VALUES(?,?,?,?,?,?,?,'pending',NULL,NULL,0,NULL)",
            (hub.project,g["run"],g["task"],g["role"],"cli:"+key,item["model"],int(time.time()))).lastrowid
        db.execute("INSERT INTO cli_attempts VALUES(?,?,?,?,?,NULL,'pending',NULL)",
                   (call,job,nonce,key,item["pool"]))
        move(db,job,"RUNNING")
        return call,nonce


def finish(hub,job,g,item,call,result,cid,elapsed):
    kind=result["status"]
    require(kind in ("ok","quota","login","rejected"),"Unknown provider state")
    with hub.db() as db:
        row,_=read_job(db,hub,g["run"],job)
        require(row["state"]=="RUNNING","Stale attempt")
        db.execute("UPDATE cli_attempts SET result=?,container=?,reset=? WHERE call_id=?",
                   (kind,cid,result.get("reset"),call))
        db.execute("UPDATE calls SET status=?,sent=?,received=?,ms=? WHERE rowid=?",
                   ("ok" if kind=="ok" else "cli:"+kind,result.get("sent"),result.get("received"),elapsed,call))
        if kind=="rejected":
            move(db,job,"WAITING","Rejected proposal, resume after inspection")
            return
        if kind!="ok":
            db.execute("INSERT OR REPLACE INTO cli_pools VALUES(?,?,?)",
                       (item["pool"],kind,result.get("reset")))
            move(db,job,"WAITING",kind)
            return
        answer=result["answer"]
        db.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",(call,g["package"],g["lease_hash"],
                   digest(g["prompt"]),digest(answer),digest(json.loads(answer)["files"])))
        private(hub,job,"response",answer)
        db.execute("UPDATE cli_jobs SET answer=? WHERE id=?",(digest(answer),job))
        move(db,job,"PROPOSED")


def payload(g,r,answer):
    proposal=json.loads(answer)
    require(isinstance(proposal,dict) and set(proposal)=={"files"} and isinstance(proposal["files"],dict)
            and all(isinstance(v,str) for v in proposal["files"].values()),"Expected files only")
    return dict(files=proposal["files"],cases=g["cases"],lease=r["tasks"][g["task"]]["lease"])


def run_job(engine,hub,run,job):
    with hub.db() as db:
        row,g=read_job(db,hub,run,job)
    require(row["state"] in ("READY","WAITING","PROPOSED"),"No resumable checkpoint")
    if row["state"]!="PROPOSED":
        seen=set()
        blocked=None
        for key in g["order"]:
            item=g["targets"][key]
            if item["pool"] in seen:
                continue
            seen.add(item["pool"])
            with closing(engine.connect()) as db:
                r,_=validate(engine,hub.project,g,db)
            require(workers.profile(workers.policy(),key,hub.project)==item,"Route changed since consent")
            attempt=start_call(hub,job,g,key,item)
            if not attempt:
                continue
            if isinstance(attempt[0],str):
                blocked=attempt
                continue
            call,nonce=attempt
            start=time.monotonic()
            try:
                result,cid=workers.invoke(item,g["prompt"],nonce)
                require(re.fullmatch(workers.HEX,cid),"Invalid container receipt")
                with closing(engine.connect()) as db:
                    r,files=validate(engine,hub.project,g,db)
                require(workers.profile(workers.policy(),key,hub.project)==item,"Policy changed")
                if result["status"]=="ok":
                    try:
                        factory.submit_candidate(deepcopy(r),g["task"],payload(g,r,result["answer"]),files)
                    except ValueError:
                        result=dict(result,status="rejected")
                finish(hub,job,g,item,call,result,cid,int((time.monotonic()-start)*1000))
            except (ValueError,OSError,TypeError,KeyError,IndexError,AttributeError,subprocess.SubprocessError):
                raise ValueError("BLOCKED: uncertain or invalid worker result. Inspect dispatch-status "+run+
                                 " before dispatch-reconcile "+run+" "+job) from None
            if result["status"]=="rejected":
                raise ValueError("Rejected proposal. Inspect dispatch-status before dispatch-resume "+run+" "+job)
            if result["status"]=="ok":
                break
        else:
            if blocked:
                return dict(job=job,state="WAITING",reason=blocked[0],holder=blocked[1])
            with hub.db() as db:
                states=availability(db,hub.project,g["targets"])
                times=[s["retry_at"] for s in states.values() if s["state"]=="COOLDOWN" and s["retry_at"]]
                move(db,job,"WAITING","Quota cooldown")
            return dict(job=job,state="WAITING",reason="No independent quota pool available",
                        capacity="WAITING_QUOTA",retry_at=min(times,default=None),resume="dispatch-resume")
    with hub.db() as db:
        enabled(db,hub.project)
        row,g=read_job(db,hub,run,job)
        receipt=db.execute("SELECT response_hash FROM proposals JOIN cli_attempts USING(call_id) WHERE job=?",
                           (job,)).fetchone()
        answer=private(hub,job,"response")
        require(row["state"]=="PROPOSED" and receipt and receipt[0]==row["answer"]==digest(answer),"Proposal changed")
    # Serialize only the final state transition and its receipt, never the worker.
    with scheduler.lock(hub,hub.project,blocking=True):
        with closing(engine.connect()) as db:
            current=engine.get(db,hub.project,run)
            task=current["tasks"].get(g["task"],{})
            accepted=(current.get("package")==g["package"] and task.get("accepted_lease")==g["lease_hash"]
                      and task.get("locked_cases")==g["cases"] and
                      json.loads(answer)["files"]=={p:current["changes"].get(p) for p in task["paths"]})
            if not accepted:
                r,_=validate(engine,hub.project,g,db)
        if accepted:
            result=current
        else:
            data=payload(g,r,answer)
            result=engine.apply(hub.project,"local-agent","submit",run,r["version"],"CLI proposal",g["task"],data)
        with hub.db() as db:
            move(db,job,"SUBMITTED","Recovered receipt" if accepted else "")
    if not accepted and g["qa"] and result["index"]==2:
        result=engine.apply(hub.project,"qa-runner","qa",run,result["version"],"QA")
    return dict(job=job,state="SUBMITTED",run=run,version=result["version"],reports=result.get("reports"),
                qa=result.get("qa",{}).get("verdict","NOT RUN"))


def execute(engine,root,project,args):
    hub=Hub(root,project)
    with hub.db() as db:
        init(db)
    if args.command=="dispatch-status":
        return status(hub,args.run)
    if args.command=="routes":
        config=workers.policy()
        profiles={k:workers.profile(config,k,project) for k,item in config.items()
                  if isinstance(item,dict) and item.get("project")==project}
        require(profiles,"No authorized worker for this project")
        with hub.db() as db:
            init(db)
            states=availability(db,project,profiles)
        return dict(project=project,profiles=profiles,pools=pools(hub),availability=states)
    job=getattr(args,"job","")
    try:
        if args.command=="pool-reset":
            row=next((x for x in pools(hub) if x["pool"]==args.pool),None)
            require(row,"No active cooldown")
            factory.confirm(dict(id=digest(row),pool=row),"pool-reset")
            with hub.db() as db:
                current=db.execute("SELECT * FROM cli_pools WHERE pool=?",(args.pool,)).fetchone()
                require(current and dict(current)==row,"Cooldown changed")
                db.execute("DELETE FROM cli_pools WHERE pool=?",(args.pool,))
            return dict(reset=args.pool)
        if args.command=="dispatch":
            request=lifecycle.read_body(args.file,engine.folder)
            if getattr(args,"routes_file",None):
                require("routes" not in request,"Conflicting routing policies")
                request["routes"]=lifecycle.read_body(args.routes_file,engine.folder)
            grant=prepare(engine,hub,args,request)
            job=checkpoint(hub,grant)
        else:
            job=args.job
        with scheduler.lock(hub,job):
            if args.command=="dispatch-reconcile":
                return reconcile(hub,args)
            if args.command=="dispatch-resume":
                with hub.db() as db:
                    last=db.execute("SELECT result FROM cli_attempts WHERE job=? ORDER BY call_id DESC LIMIT 1",(job,)).fetchone()
                if last and last[0]=="rejected":
                    require(getattr(args,"retry_rejected",False),"Inspect rejection, then explicitly retry with --retry-rejected")
                    factory.confirm(dict(id=job,run=args.run),"retry-rejected")
            return run_job(engine,hub,args.run,job)
    except (Exception,KeyboardInterrupt) as exc:
        if getattr(args,"run",None):
            # Never persist CLI output, validation details, paths, prompts or credentials.
            reasons=("Stale version","Worker still active","Outstanding CLI container",
                     "Workspace changed","Stale task lease","No resumable checkpoint",
                     "Hybrid and zero daily budget required","Cancelled","Manual terminal required",
                     "BLOCKED: Antigravity overage not verified off","BLOCKED: no trusted zero-cost policy",
                     "Existing checkpoint for this lease. Inspect dispatch-status")
            reason=str(exc) if str(exc) in reasons else "Blocked "+args.command+" ("+type(exc).__name__+")"
            with hub.db() as db:
                row=db.execute("SELECT task,state FROM cli_jobs WHERE project=? AND run=? AND id=?",
                               (project,args.run,job)).fetchone()
                if row and row["state"]=="RUNNING" and str(exc).startswith("BLOCKED: uncertain"):
                    reason="Uncertain worker outcome, inspect before reconciliation"
                scheduler.event(db,project,args.run,row["task"] if row else getattr(args,"task",""),
                                job if row else "","BLOCKED",reason)
        raise


def reconcile(hub,args):
    with hub.db() as db:
        row,_=read_job(db,hub,args.run,args.job)
        require(row["state"]=="RUNNING","No interrupted execution")
        attempt=db.execute("SELECT nonce FROM cli_attempts WHERE job=? AND result='pending'",(args.job,)).fetchone()
    require(attempt and not workers.docker(["ps","-a","--filter","name=^/devagent-cli-"+attempt[0]+"$",
                                           "--format","{{.ID}}"]).strip(),"Outstanding CLI container")
    factory.confirm(dict(id=args.job,nonce=attempt[0]),"dispatch-reconcile")
    with hub.db() as db:
        call=db.execute("SELECT call_id FROM cli_attempts WHERE job=? AND nonce=? AND result='pending'",
                        (args.job,attempt[0])).fetchone()
        require(call,"Attempt changed")
        db.execute("UPDATE cli_attempts SET result='uncertain' WHERE call_id=?",(call[0],))
        db.execute("UPDATE calls SET status='cli:uncertain' WHERE rowid=?",(call[0],))
        move(db,args.job,"UNCERTAIN","Manual reconciliation, no retry or QA credit")
    return dict(state="UNCERTAIN",job=args.job,reason="No retry or QA credit. Review manually")
