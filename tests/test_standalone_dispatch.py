import json
import os
from argparse import Namespace
from pathlib import Path
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event

import pytest

from integrations.standalone.hub import factory, orchestrator as router, recovery, workers
from integrations.standalone.hub.workers import invoke as real_invoke


@pytest.fixture
def job(tmp_path,monkeypatch):
    return fixture(tmp_path,monkeypatch)


def fixture(tmp_path,monkeypatch,name="project",split=False,access=None):
    monkeypatch.setenv("HOME",str(tmp_path))
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    state=tmp_path/".devagent"
    (state/"data").mkdir(parents=True,exist_ok=True)
    folder=tmp_path/name
    folder.mkdir()
    original="def add(x,y): return x-y\nlegacy = 42\n"
    (folder/"calc.py").write_text(original)
    if split:
        (folder/"other.py").write_text(original)
    engine=factory.Factory(state,folder)
    project=recovery.identity(folder)
    run=engine.apply(project,"local-agent","start",summary="demo",data={"mode":"dev"})["id"]
    def send(action,task="",**data):
        version=engine.read(project,run)["version"]
        return engine.apply(project,"local-agent",action,run,version,"fixture",task,data)

    fact = dict(file="calc.py", line=1, finding="subtracts", quote=original.splitlines()[0])
    legacy = dict(file="calc.py", line=2, finding="constant", quote="legacy = 42")
    context = dict(citations=dict(callers=[0], contracts=[0], rules=[0], legacy=[1],
                                  contradictions=[0], rationale=[0]), roots=["calc.py"],
                   facts=[fact, legacy], decisions=[], callers="fixture", rules="no format",
                   contracts="integer", legacy="preserve", resolutions={}, contradictions="none found",
                   unknowns=[], rationale="synthetic")
    plan = dict(cleanup="fixture-only", invariants={"AC-2": dict(
                    file="calc.py", line=2, quote="legacy = 42", finding="constant preserved")}, intent="sum", rules="no formatting", flow="call add", impact="calc",
                dependencies="none", contracts="int", reuse="add", risks="wrong sign",
                non_goals="UI", preserve="legacy", allowed_behavior="add only",
                facts=[fact], unknowns=[], kind="FUNC-ONLY", risk="low",
                image=os.getenv("DEVAGENT_QA_IMAGE", "sha256:" + "0"*64),
                waivers=dict(negative="integers only", boundary="no bounds", retry="pure function"),
                regression_files=[], review_policy="local",
                audit_na={k:"isolated arithmetic only" for k in ("API_CONTRACT_STATUS",
                    "SECURITY_L1_STATUS", "SAST_STATUS", "OFFLOAD_VERIFY_STATUS")},
                prohibited="legacy", validation="add via QA", inputs=["calc.py"], ac={"AC-1": dict(given="[2,3]", when="add",
                                                    then="5", coverage=["normal"]),
                    "AC-2": dict(given="constant", when="legacy", then="42", coverage=["regression"])},
                tasks=[dict(id="A", goal="add", needs=[], regions={"calc.py": [1, 1]},
                            criteria=["AC-1", "AC-2"])])
    cases = [dict(id="TC-1", ac="AC-1", category="normal", input="[2,3]",
                  action="add", expected="5"),
             dict(id="TC-2", ac="AC-2", category="regression", input="constant",
                  action="legacy", expected="42")]
    plan.update(offload=True,dispatch={"A":"backend"})
    plan["audit_na"].pop("OFFLOAD_VERIFY_STATUS")
    if split:
        context["roots"].append("other.py")
        context["facts"].append(dict(fact,file="other.py"))
        context["citations"]["callers"].append(2)
        plan["facts"].append(dict(fact,file="other.py"))
        plan["inputs"].append("other.py")
        plan["tasks"][0]["criteria"]=["AC-1"]
        plan["tasks"].append(dict(id="B",goal="secondary",needs=[],regions={"other.py":[1,1]},
                                  criteria=["AC-2"]))
        plan["dispatch"]["B"]="frontend"
    if access:
        for task in plan["tasks"]:
            task["resources"]={"db:stock":access}
    send("share")
    send("context",**context)
    send("plan",**plan)
    send("approve")
    row=send("claim","A")
    lease=row["tasks"]["A"]["lease"]
    profiles={client:dict(project=project,client=client,model="free/model",pool=client,
              expires=int(time.time())+900,image="sha256:"+"a"*64,network="b"*64,
              enforcement="provider-hard-zero-no-overage") for client in ("codex","antigravity","opencode")}
    evidence={k:profiles["antigravity"][k] for k in ("pool","image","network","client")}
    evidence.update(checked=int(time.time()),useG1Credits=False)
    monkeypatch.setattr(workers,"trusted",lambda path:evidence)
    profiles["alias"]=dict(profiles["codex"])
    route=["codex","alias","antigravity","opencode"]
    request=dict(brief=original,lease=lease,cases=cases,routes={"backend.easy":route,"backend.hard":route})
    path=tmp_path/(name+".json")
    monkeypatch.setattr(workers,"policy",lambda:profiles)
    attempts=[]
    outcomes=["quota","login","ok"]
    answer={"calc.py":original.replace("x-y","x+y")}
    def invoke(item,prompt,nonce):
        assert lease not in prompt
        attempts.append((item["client"],prompt))
        result=dict(status=outcomes.pop(0),answer=json.dumps(dict(files=answer)))
        return result,nonce*2
    monkeypatch.setattr(workers,"invoke",invoke)
    def execute(command="dispatch",**args):
        path.write_text(json.dumps(request))
        return router.execute(engine,state,project,Namespace(command=command,run=run,
            version=row["version"],task="A",file=path,auto_qa=bool(os.getenv("DEVAGENT_QA_IMAGE")),**args))
    router.Hub(state,project).change("policy",dict(enabled=True,daily=0))
    return Namespace(**locals())


def test_quota_chain(job):
    j=job
    result=j.execute()
    assert result["state"]=="SUBMITTED"
    impact=(Path(result["reports"])/"LEGACY_IMPACT.md").read_text()
    assert "calc.py" in impact and "Outside file scope 0" in impact
    if os.getenv("DEVAGENT_QA_IMAGE"):
        assert "TC-2 baseline PASS candidate PASS" in impact
    assert [x[0] for x in j.attempts]==["codex","antigravity","opencode"]
    assert len(set(x[1] for x in j.attempts))==1
    assert (j.folder/"calc.py").read_text()==j.original
    assert [x["result"] for x in j.execute("dispatch-status")]==["ok","login","quota"]
    if os.getenv("DEVAGENT_QA_IMAGE"):
        assert result["qa"]=="PASS",j.engine.read(j.project,j.run).get("qa",{}).get("reason")
    with pytest.raises(ValueError):
        j.execute("dispatch-resume",job=result["job"])
    data=subprocess.check_output([sys.executable,"integrations/standalone/run.py","--root",
        str(j.folder),"dispatch-status",j.run],env=dict(os.environ,PYTHONPATH=str(Path.cwd())))
    assert json.loads(data)[0]["state"]=="SUBMITTED" and j.lease.encode() not in data


def test_wait_and_resume(job):
    job.outcomes[:]=["quota"]*3+["ok"]
    result=job.execute()
    assert result["state"]=="WAITING"
    assert job.execute("dispatch-resume",job=result["job"])["state"]=="WAITING"
    assert len(job.attempts)==3
    job.execute("pool-reset",pool="antigravity")
    assert job.execute("dispatch-resume",job=result["job"])["state"]=="SUBMITTED"
    assert job.attempts[-1]==job.attempts[1]


@pytest.mark.parametrize("problem",["cost","lease","drift","consent","scope","expired","paid","uncertain"])
def test_fail_closed(job,problem,monkeypatch):
    j=job
    if problem=="cost":
        j.profiles["opencode"]["enforcement"]="free-trial"
    if problem=="lease":
        j.request["lease"]="wrong"
    if problem=="drift":
        (j.folder/"calc.py").write_text("edited")
    if problem=="consent":
        def deny(*args):
            raise ValueError("deny")
        monkeypatch.setattr(factory,"confirm",deny)
    if problem=="scope":
        j.outcomes[:]=["ok"]
        j.answer["calc.py"]+="other\n"
    if problem=="expired":
        j.profiles["codex"]["expires"]=0
    if problem=="paid":
        with router.Hub(j.state,j.project).db() as db:
            db.execute("INSERT OR REPLACE INTO policies VALUES(?,?)",(j.project,'{"daily":1,"enabled":true}'))
    if problem=="uncertain":
        j.outcomes[:]=["timeout"]
    with pytest.raises(ValueError):
        j.execute()
    assert len(j.attempts)==int(problem in ("scope","uncertain"))
    if j.attempts:
        previous=j.execute("dispatch-status")[0]
        with pytest.raises(ValueError):
            j.execute("dispatch-resume",job=previous["job"])
        assert len(j.attempts)==1


def test_native_events():
    def parse(client,*rows,code=0):
        return workers.parse(client,code,"\n".join(map(json.dumps,rows)).encode())
    text=dict(type="item.completed",item=dict(type="agent_message",text="{}"))
    end=dict(type="turn.completed",usage=dict(input_tokens=2))
    assert parse("codex",text,end)["sent"]==2
    assert parse("antigravity",dict(status="SUCCESS",response="{}"))["answer"]=="{}"
    message=dict(type="text",part=dict(text="{}"))
    final=dict(type="step_finish",part=dict(reason="stop",cost=0))
    assert parse("opencode",message,final)["status"]=="ok"
    quota=dict(type="error",error=dict(code="usage_limit_reached"))
    assert parse("codex",quota,code=1)["status"]=="quota"
    for sequence in ([quota],[text],[text,quota],[dict(type="error",error=dict(code=429))],
                     [dict(type="item.started"),text,end]):
        with pytest.raises(ValueError):
            parse("codex",*sequence,code=int(sequence!=[quota]))
    final["part"]["cost"]=1
    with pytest.raises(ValueError):
        parse("opencode",message,final)


@pytest.mark.parametrize("fault",["version","checkpoint","disabled","same_pool","policy"])
def test_resume_guard(job,fault):
    j=job
    j.outcomes[:]=["quota"]*3+["ok"]
    result=j.execute()
    jid=result["job"]
    j.execute("pool-reset",pool="codex")
    if fault=="version":
        j.send("pause")
    if fault=="checkpoint":
        (j.state/"data"/("dispatch-"+jid+".request")).write_text("{}")
    if fault=="disabled":
        router.Hub(j.state,j.project).change("policy",dict(enabled=False,daily=0))
    if fault=="policy":
        j.profiles["codex"]["model"]="changed"
    if fault=="same_pool":
        out=j.execute("dispatch-resume",job=jid)
        assert out["state"]=="SUBMITTED" and j.attempts[0]==j.attempts[-1]
        if os.getenv("DEVAGENT_QA_IMAGE"):
            assert out["qa"]=="PASS"
        return
    with pytest.raises(ValueError):
        j.execute("dispatch-resume",job=jid)
    assert len(j.attempts)==3


def test_no_egress_when_expected_changed(job):
    job.cases[0]["expected"]="0"
    with pytest.raises(ValueError):
        job.execute()
    assert not job.attempts


def test_disallow_public_network(job,monkeypatch):
    item=job.profiles["opencode"]
    def inspect(argv):
        if argv[0]=="image":
            return json.dumps([dict(Id=item["image"],Config=dict(Labels={"devagent.worker":"opencode"}))])
        assert argv[0]=="network"
        return json.dumps([dict(Id=item["network"],Internal=False)])
    monkeypatch.setattr(workers,"docker",inspect)
    with pytest.raises(ValueError,match="gateway"):
        real_invoke(item,"demo","f"*32)


def test_no_model_or_charge_substitution():
    for row in (dict(model="replacement"),dict(cost_usd=1)):
        with pytest.raises(ValueError):
            workers.parse("antigravity",0,json.dumps(dict(status="SUCCESS",response="{}",**row)).encode(),"fixed")


@pytest.mark.parametrize("bad",["enabled","missing","null","zero","stale","other"])
@pytest.mark.parametrize("adaptive",[False,True])
def test_antigravity_overage(job,bad,adaptive):
    e=job.evidence
    if bad=="missing":
        del e["useG1Credits"]
    elif bad=="stale":
        e["checked"]-=301
    elif bad=="other":
        e["pool"]="different"
    else:
        e["useG1Credits"]={"enabled":True,"zero":0,"null":None}[bad]
    with pytest.raises(ValueError,match="overage"):
        job.execute(adaptive=adaptive)
    assert not job.attempts


@pytest.mark.parametrize("bad",["changed","dirty","partial","live","leftover"])
def test_never_double_writer(job,bad,monkeypatch):
    cid="a"*64
    item=job.profiles["codex"]
    started=[]
    def docker(argv,*args,**kw):
        if argv[0]=="image":
            return json.dumps([dict(Id=item["image"],Config=dict(Labels={"devagent.worker":"codex"}))])
        if argv[0]=="network":
            return json.dumps([dict(Id=item["network"],Internal=True,Driver="bridge",Labels={"devagent.pool":"codex"})])
        if argv[0]=="create":
            assert "--read-only" in argv and not any(x.startswith(("--mount","--volume")) for x in argv)
            return cid.encode()
        if argv[0]=="start":
            started.append(cid)
            kw["record"]["exit"]=1
            if bad=="changed":
                job.evidence["useG1Credits"]=True
            if bad=="dirty":
                (job.folder/"calc.py").write_text("unapproved")
            row=dict(type="error",error=dict(code="quota_exceeded"))
            if bad=="partial":
                row["files"]={"other":"partial"}
            return json.dumps(row).encode()
        if argv[0]=="inspect":
            return json.dumps([dict(State=dict(Status="running" if bad=="live" else "exited",
                                               OOMKilled=False,ExitCode=1))])
        if argv[0]=="ps":
            return cid.encode() if bad=="leftover" else b""
        assert argv[0]=="rm"
    monkeypatch.setattr(workers,"docker",docker)
    monkeypatch.setattr(workers,"invoke",real_invoke)
    with pytest.raises(ValueError):
        job.execute()
    assert started==[cid]


def test_two_roots_and_third_waits(tmp_path,monkeypatch):
    jobs=[fixture(tmp_path,monkeypatch,name) for name in ("client","api","third")]
    profiles={}
    for j,key in zip(jobs,("codex","antigravity","opencode")):
        profiles[key]=j.profiles[key]
        j.route[:]=[key]
        j.profiles[key]["model"]="demo/model"
    monkeypatch.setattr(workers,"trusted",lambda p:jobs[1].evidence)
    monkeypatch.setattr(workers,"policy",lambda:profiles)
    barrier=Barrier(3)
    release=Event()
    seen=[]
    def invoke(item,prompt,nonce):
        seen.append(nonce)
        if len(seen)<=2:
            barrier.wait(15)
            assert release.wait(20)
        return dict(status="ok",answer=json.dumps(dict(files=jobs[0].answer))),nonce*2
    monkeypatch.setattr(workers,"invoke",invoke)
    with ThreadPoolExecutor(2) as pool:
        futures=[pool.submit(j.execute) for j in jobs[:2]]
        try:
            barrier.wait(15)
            wait=jobs[2].execute()
            assert wait["state"]=="WAITING" and wait["reason"]=="Two workers active"
            assert len(seen)==2
            for j in jobs[:2]:
                row=j.execute("dispatch-status")[0]
                assert row["owner"]=="ACTIVE"
                with pytest.raises(ValueError,match="still active"):
                    j.execute("dispatch-reconcile",job=row["job"])
        finally:
            release.set()
        assert all(f.result()["state"]=="SUBMITTED" for f in futures)
    assert jobs[2].execute("dispatch-resume",job=wait["job"])["state"]=="SUBMITTED"
    assert len(set(seen))==3


def test_independent_tasks_same_run(tmp_path,monkeypatch):
    j=fixture(tmp_path,monkeypatch,split=True)
    j.request["cases"]=j.cases[:1]
    j.route[:]=["codex"]
    started=Event()
    barrier=Barrier(2)
    def invoke(item,prompt,nonce):
        started.set()
        barrier.wait(10)
        path=next(iter(json.loads(prompt)["regions"]))
        return dict(status="ok",answer=json.dumps(dict(files={path:j.answer["calc.py"]}))),nonce*2
    monkeypatch.setattr(workers,"invoke",invoke)
    with ThreadPoolExecutor(2) as pool:
        first=pool.submit(j.execute)
        assert started.wait(5)
        row=j.send("claim","B")
        assert not row["tasks"]["A"].get("lease")
        path=tmp_path/"second.json"
        path.write_text(json.dumps(dict(lease=row["tasks"]["B"]["lease"],cases=j.cases[1:],
            routes={"frontend.easy":["opencode"]},brief=j.original)))
        second=router.execute(j.engine,j.state,j.project,Namespace(command="dispatch",run=j.run,
            version=row["version"],task="B",file=path,auto_qa=False))
        assert first.result()["state"]==second["state"]=="SUBMITTED"
    assert j.engine.read(j.project,j.run)["index"]==2
    assert (j.folder/"other.py").read_text()==j.original


def test_orphan_and_history(job,monkeypatch):
    job.outcomes[:]=["timeout"]
    with pytest.raises(ValueError):
        job.execute()
    row=job.execute("dispatch-status")[0]
    assert row["owner"]=="RECONCILE_REQUIRED"
    monkeypatch.setattr(workers,"docker",lambda args:b"container")
    with pytest.raises(ValueError,match="Outstanding"):
        job.execute("dispatch-reconcile",job=row["job"])
    monkeypatch.setattr(workers,"docker",lambda args:b"")
    assert job.execute("dispatch-reconcile",job=row["job"])["state"]=="UNCERTAIN"
    with pytest.raises(ValueError):
        job.execute("dispatch-resume",job=row["job"])
    assert len(job.attempts)==1
    records=router.scheduler.history(router.Hub(job.state,job.project),job.run)
    assert {"RUNNING","UNCERTAIN","BLOCKED"}<={x["event"] for x in records}


def test_early_rejection_visible_in_history(job):
    job.request["lease"]="invalid"
    with pytest.raises(ValueError):
        job.execute()
    raw=subprocess.check_output([sys.executable,"integrations/standalone/run.py","--root",str(job.folder),
                                 "history",job.run],env=dict(os.environ,PYTHONPATH=str(Path.cwd())))
    assert json.loads(raw)["dispatch_events"][0]["reason"]=="Stale task lease"
    assert job.lease.encode() not in raw and not job.attempts


@pytest.mark.parametrize("resource",[False,True])
def test_shared_pool_wait_and_resume(tmp_path,monkeypatch,resource):
    a=fixture(tmp_path,monkeypatch,"client",access="write" if resource else None)
    b=fixture(tmp_path,monkeypatch,"api",access="read" if resource else None)
    a.route[:]=["codex"]
    b.route[:]=["opencode"]
    if not resource:
        b.profiles["opencode"]["pool"]="codex"
    monkeypatch.setattr(workers,"policy",lambda:dict(codex=a.profiles["codex"],opencode=b.profiles["opencode"]))
    started=Event()
    end=Event()
    def invoke(item,prompt,nonce):
        started.set()
        assert end.wait(10)
        return dict(status="ok",answer=json.dumps(dict(files=a.answer))),nonce*2
    monkeypatch.setattr(workers,"invoke",invoke)
    with ThreadPoolExecutor(1) as pool:
        first=pool.submit(a.execute)
        try:
            assert started.wait(5)
            status=b.execute()
            assert status["reason"]==("Shared resource busy" if resource else "Quota pool busy")
            assert status["holder"]==a.execute("dispatch-status")[0]["job"]
        finally:
            end.set()
        assert first.result()["state"]=="SUBMITTED"
    assert b.execute("dispatch-resume",job=status["job"])["state"]=="SUBMITTED"


def test_crash_after_factory_submit(job,monkeypatch):
    job.outcomes[:]=["ok"]
    original=router.move
    def fail(db,jid,state,*args):
        if state=="SUBMITTED":
            raise OSError("simulated interruption")
        return original(db,jid,state,*args)
    monkeypatch.setattr(router,"move",fail)
    with pytest.raises(OSError):
        job.execute()
    monkeypatch.setattr(router,"move",original)
    status=job.execute("dispatch-status")[0]
    assert status["state"]=="PROPOSED"
    version=job.engine.read(job.project,job.run)["version"]
    result=job.execute("dispatch-resume",job=status["job"])
    assert result["version"]==version and result["state"]=="SUBMITTED"
    assert len(job.attempts)==1 and result["qa"]=="NOT RUN"


def test_scope_guard_and_dependencies(job):
    from copy import deepcopy
    with job.engine.connect() as db:
        state=job.engine.get(db,job.project,job.run)
    for mode,needs,paths in (("dev",[],["calc.py"]),("dev",["A"],["other.py"]),
                             ("guided",[],["other.py"])):
        r=deepcopy(state)
        r["mode"]=mode
        r["tasks"]["B"]=dict(state="todo",paths=paths,needs=needs)
        with pytest.raises(ValueError,match="Dependency"):
            factory.transition(r,"claim","B",{}, {},time.time())



def test_claim_rejection_history(job):
    cli=[sys.executable,"integrations/standalone/run.py","--root",str(job.folder)]
    env=dict(os.environ,PYTHONPATH=str(Path.cwd()))
    result=subprocess.run(cli+["submit",job.run],input=json.dumps(dict(version=job.row["version"],
        summary="synthetic",action="claim",task="A",data={})),capture_output=True,text=True,env=env)
    assert result.returncode and "Task unavailable" in result.stderr
    report=json.loads(subprocess.check_output(cli+["history",job.run],env=env))
    assert report["dispatch_events"][0]["reason"]=="Task unavailable"
    assert report["version"]==job.row["version"]


def test_worker_cannot_comment_even_with_exact_scope(job):
    job.outcomes[:]=["ok"]
    job.answer["calc.py"]=job.answer["calc.py"].replace("x+y","x+y # extra")
    with pytest.raises(ValueError):
        job.execute()
    assert job.engine.read(job.project,job.run)["tasks"]["A"]["state"]=="working"
    row=job.execute("dispatch-status")[0]
    assert row["state"]=="WAITING" and row["result"]=="rejected"
    job.answer["calc.py"]=job.original.replace("x-y","x+y")
    job.outcomes[:]=["ok"]
    result=job.execute("dispatch-resume",job=row["job"],retry_rejected=True)
    assert result["state"]=="SUBMITTED"
    if os.getenv("DEVAGENT_QA_IMAGE"):
        assert result["qa"]=="PASS"


def test_resource_dependencies(tmp_path,monkeypatch):
    with pytest.raises(ValueError,match="Shared resource requires dependency"):
        fixture(tmp_path,monkeypatch,"writers",True,"write")
    fixture(tmp_path,monkeypatch,"readers",True,"read")


def test_adaptive_pool(job):
    j=job
    hub=router.Hub(j.state,j.project)
    with hub.db() as db:
        router.init(db)
        db.execute("INSERT INTO cli_pools VALUES(?,?,?)",("codex","quota",int(time.time())+60))
    states=j.execute("routes")["availability"]
    assert states["codex"]["state"]==states["alias"]["state"]=="COOLDOWN"
    assert states["antigravity"]["quota"]=="unknown"
    j.outcomes[:]=["ok"]
    assert j.execute(adaptive=True)["state"]=="SUBMITTED"
    assert [x[0] for x in j.attempts]==["antigravity"]
    assert j.execute("routes")["availability"]["antigravity"]["submitted"]


def test_runner_releases_writer_lock(job,monkeypatch):
    j=job
    monkeypatch.delenv("DEVAGENT_QA_IMAGE",raising=False)
    j.outcomes[:]=["ok"]
    receipt=j.execute()
    original=factory.transition
    def probe(r,action,*args):
        if action=="qa":
            with j.engine.connect() as db:
                db.execute("PRAGMA busy_timeout=1")
                db.execute("BEGIN IMMEDIATE")
                db.rollback()
            with pytest.raises(ValueError,match="Worker still active"):
                j.engine.apply(j.project,"local-agent","reconcile",j.run,receipt["version"])
            raise RuntimeError("runner interrupted")
        return original(r,action,*args)
    monkeypatch.setattr(factory,"transition",probe)
    with pytest.raises(RuntimeError,match="runner interrupted"):
        j.engine.apply(j.project,"qa-runner","qa",j.run,receipt["version"])
    with pytest.raises(ValueError,match="interrupted QA"):
        j.engine.apply(j.project,"qa-runner","qa",j.run,receipt["version"])


def test_derived_reservations():
    from types import SimpleNamespace
    files={"A.php":(b"DB::table('inventory');",420),"B.php":(b"DB::update('update inventory set available=0');",420)}
    items=[SimpleNamespace(id=k,regions={k+".php":[1,1]},resources={},replacements={},needs=[]) for k in "AB"]
    tasks={t.id:dict(paths=list(t.regions)) for t in items}
    plan=SimpleNamespace(tasks=items)
    with pytest.raises(ValueError,match="Add dependency"):
        router.scheduler.derive(plan,tasks,files,{})
    items[1].needs=["A"]
    router.scheduler.derive(plan,tasks,files,{})
    assert tasks["A"]["resources"]==tasks["B"]["resources"]=={"db:inventory":"write"}
    items[1].needs=[]
    items[1].resources={}
    with pytest.raises(ValueError,match="Add dependency"):
        router.scheduler.derive(plan,tasks,{},{"B.php":["A.php"]})


def test_quota_prediction_no_call(job):
    hub=router.Hub(job.state,job.project)
    until=int(time.time())+300
    with hub.db() as db:
        router.init(db)
        db.executemany("INSERT INTO cli_pools VALUES(?,?,?)",[(key,"quota",until+i) for i,key in enumerate(("codex","antigravity","opencode"))])
    row=job.execute(adaptive=True)
    assert row["capacity"]=="WAITING_QUOTA" and row["retry_at"]==until and not job.attempts


def test_adaptive_history(job):
    hub=router.Hub(job.state,job.project)
    with hub.db() as db:
        router.init(db)
        call=db.execute("INSERT INTO calls VALUES(?,?,?,?,?,?,?,'cli:quota',NULL,NULL,0,NULL)",
            (job.project,job.run,"A","backend","cli:codex","free/model",int(time.time()))).lastrowid
        db.execute("INSERT INTO cli_attempts VALUES(?,?,?,?,?,NULL,'quota',NULL)",(call,"past","receipt","codex","codex"))
    args=Namespace(run=job.run,task="A",version=job.row["version"],adaptive=True,auto_qa=False)
    grant=router.prepare(job.engine,hub,args,job.request)
    assert grant["order"][0]=="antigravity" and not job.attempts
    args.adaptive=False
    assert router.prepare(job.engine,hub,args,job.request)["order"]==job.route


def test_managed_wave_respects_lease_and_drift(tmp_path,monkeypatch):
    from integrations.standalone.hub import brief
    j=fixture(tmp_path,monkeypatch,split=True)
    args=Namespace(run=j.run,path=None,line=None,profile="balanced",page=1,find=None,since=None)
    first=brief.build(j.engine,j.project,args)
    assert first["ready"]==["B"]
    args.since=first["cursor"]
    monkeypatch.setattr(router.scheduler.time,"time",lambda:j.row["tasks"]["A"]["until"]+1)
    assert brief.build(j.engine,j.project,args)["ready"]==["A","B"]
    (j.folder/"other.py").write_text("modified")
    assert brief.build(j.engine,j.project,args)["ready"]==[]
