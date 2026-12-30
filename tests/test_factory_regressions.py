"""Negative gates and evidence contract tests. No external providers or commits."""
import json
import os
from types import SimpleNamespace

import pytest

from integrations.standalone.hub import factory as f, local, sandbox, consent
from integrations.standalone.hub.navigation import impact
from integrations.standalone.hub.snapshot import candidate, digest, snapshot


def test_verify_cannot_finish_from_text():
    r = dict(mode="verify", index=0, tasks={}, frontier={}, state="active")
    with pytest.raises(ValueError, match="Read-only"):
        f.transition(r, "finish", "", {"report": "looks good"}, {}, 0)


def test_discovery_php_vue_and_unknown(tmp_path):
    for name, src in {
        "app/Controller.php": "<?php\nuse App\\Service;",
        "app/Service.php": "<?php",
        "routes/api.php": "<?php\nuse App\\Controller;\nRoute::post('/orders', [Controller::class, 'save']);",
        "client.vue": "axios.post('/api/orders'); api.get(dynamicPath)",
    }.items():
        (tmp_path/name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path/name).write_text(src)
    result = impact(tmp_path, "app/Service.php")
    assert "client.vue" in result["dependents"] and "client.vue" in result["skipped"]
    _, files = snapshot(tmp_path)
    r = dict(frontier={}, decisions={}, baseline="B")
    facts = [dict(file=p, line=1, quote=b.decode().splitlines()[0], finding="flow")
             for p, (b, _) in files.items()]
    context = dict(citations={k:[0] for k in ("callers","contracts","rules","legacy","contradictions","rationale")}, roots=["app/Service.php"], facts=facts, decisions=[], rationale="traced",
                   callers="vue client", contracts="orders", rules="local", legacy="unchanged",
                   contradictions="none found", resolutions={}, unknowns=[])
    context["citations"]["legacy"] = [1]
    context["citations"]["callers"] = list(range(len(facts)))
    for override in (dict(facts=facts[:1]), dict(unknowns=["insufficient"]), {}):
        with pytest.raises(ValueError):
            f.close_discovery(r, dict(context, **override), files)
    with pytest.raises(ValueError,match="Resolve dynamic"):
        f.close_discovery(r,dict(context,resolutions={"client.vue":"?"}),files)
    context["resolutions"] = {"client.vue": "dynamicPath is separate read-only lookup"}
    f.close_discovery(r, context, files)
    assert r["gate1"]


def test_regions_protect_newlines_structure_and_format():
    before = "x = 0\nlegacy = 1\n"
    for text in ("x = 2 # legacy = 1\n", "x = 2\n\nlegacy = 1\n",
                 "x = 2\\\nlegacy = 1\n"):
        with pytest.raises(ValueError):
            candidate({"x.py": (before.encode(), 420)}, {"x.py": [1, 1]}, {"x.py": text})
    with pytest.raises(ValueError):
        candidate({"x.py": (b"if enabled:\n    old()\n", 420)}, {"x.py": [1, 1]},
                  {"x.py": "if False:\n    old()\n"})


def tasks():
    return {key:dict(needs=needs, state="testing", paths=[key], repairs=0,
                     locked_cases=[dict(id=key)]) for key, needs in
            (("A", []), ("B", ["A"]), ("C", ["B"]), ("D", []))}


def test_repair_dependency_closure(monkeypatch):
    monkeypatch.setattr(f, "confirm", lambda *_: None)
    r = dict(state="blocked", tasks=tasks(), qa={"verdict":"FAIL"},
             changes=dict.fromkeys("ABCD", "change"), cases=[], candidate="old", suite="old")
    f.transition(r, "repair", "A", {}, {}, 0)
    assert set(r["changes"]) == {"D"} and r["cases"] == [{"id":"D"}]
    assert all(r["tasks"][i]["state"] == "todo" for i in "ABC")
    assert "qa" not in r and "suite" not in r
    assert r["tasks"]["A"]["locked_cases"] == [{"id":"A"}]


def test_reopen_inherits_independent_work_and_decisions():
    r = dict(state="active", version=3, index=1, tasks=tasks(), changes=dict.fromkeys("ABCD", "x"),
             cases=[], conflicts=[], plan={"ac":{}}, decisions={
                "A":dict(topic="cost", depends=[]), "B":dict(topic="price", depends=["A"]),
                "C":dict(topic="warehouse", depends=[])})
    f.transition(r, "reopen", "A", dict(reason="contract changed", evidence=dict(
        file="A", line=1, quote="new", finding="contract changed"), decision="A"), {"A":(b"new",420)}, 0)
    assert set(r["decisions"]) == {"C"} and set(r["pending_topics"]) == {"A","B"}
    assert set(r["held"]["changes"]) == {"D"} and not r["changes"]


def test_baseline_reopen_before_first_task(tmp_path):
    root = tmp_path/"repo"
    root.mkdir()
    (tmp_path/"data").mkdir()
    e = f.Factory(tmp_path, root)
    r = e.apply("p","a","start",summary="x",data=dict(mode="guided"))
    (root/"new").write_text("new")
    with pytest.raises(ValueError, match="drift"):
        e.apply("p","a","pause",r["id"],1)
    reopened = e.apply("p","a","reopen",r["id"],1,data=dict(reason="new",evidence="new"))
    assert reopened["baseline"] != r["baseline"] and reopened["index"] == 0


def test_reconcile_checks_runner_and_requires_confirmation(monkeypatch):
    r = dict(tasks={}, index=2, version=4, attempt="a"*32)
    monkeypatch.setattr(sandbox, "docker", lambda *_: b"running")
    with pytest.raises(ValueError, match="Outstanding"):
        f.transition(r, "reconcile", "", {}, {}, 0)
    monkeypatch.setattr(sandbox, "docker", lambda *_: b"")
    prompts = []
    monkeypatch.setattr(f, "confirm", lambda _, op: prompts.append(op))
    f.transition(r, "reconcile", "", {}, {}, 0)
    assert prompts == ["reconcile"] and r["reconciled"] == 4


def test_no_self_attested_evidence_or_unsupported_review():
    data = dict(nonce="n", candidate="c", suite="s", leftovers=0, cleanup_log="ok",
                results=[dict(id="TC", actual="ok", status="PASS", log="ok", assertions=1, attempts=1)])
    with pytest.raises(ValueError, match="transport"):
        sandbox.evaluate(dict(data, exit=0, ui=False), data, {"TC":{"expected":"ok"}})
    with pytest.raises(ValueError, match="authenticated"):
        f.audit_review({"plan":{"review_policy":"independent"}})


def test_artifact_tamper_and_audit(tmp_path):
    case=dict(id="TC-1",category="normal",expected="ok")
    result=dict(**case,actual="ok",status="PASS",log="checked",log_hash=digest("checked"))
    r = dict(protocol=6, reports=str(tmp_path), candidate="c", suite=digest([case]), cases=[case],
             plan=dict(maintenance_version=f.maintenance.VERSION,rule_set=f.maintenance.policy(),review_policy="local",audit_na={}), evidence={"changes.txt":digest(b"diff")},
             qa=dict(verdict="PASS", candidate="c", suite=digest([case]), stdout="{}",leftovers=0,
                     stdout_hash=digest(b"{}"), results={"TC-1":result}, container="x", image="im", nonce="n"))
    r["receipt"] = f.receipt(r)
    (tmp_path/"changes.txt").write_bytes(b"diff")
    with pytest.raises(ValueError, match="Missing runner audit"):
        f.audit_review(r)
    (tmp_path/"changes.txt").write_bytes(b"other")
    with pytest.raises(ValueError, match="Evidence changed"):
        f.verify_receipt(r)


def test_egress_denied_for_paid_and_missing_or_stale_consent(monkeypatch):
    from io import StringIO
    r = dict(id="r",version=5)
    model = dict(input=0,output=0,free=False,base="https://example.invalid",model="x")
    with pytest.raises(ValueError, match="zero-cost"):
        consent(r,"m",model,"tester","T","snippet")
    monkeypatch.setattr("builtins.open", lambda *a, **kw: StringIO("share old\n"))
    with pytest.raises(ValueError, match="consent"):
        consent(r,"m",dict(model, free=True),"tester","T","changed")


@pytest.mark.parametrize("op", ["apply","stage"])
def test_local_postcondition_drift(tmp_path, monkeypatch, op):
    root = tmp_path / "project"
    root.mkdir()
    changed = {"new.py":"pass\n"}
    manifest = tmp_path/"base"
    manifest.write_text("{}")
    r = dict(factory=3, version=3, id="X", title="title", changes=changed, state="completed",
             review="APPROVED", baseline=digest({}), manifest=str(manifest), plan_version=1,
             plan={"kind":"FUNC-ONLY"}, decisions={}, tasks={"A":{"regions":{"new.py":[1,0]}}})
    r["package"] = r["approval"] = f.package(r)
    r["candidate"] = digest([r["package"], changed])
    if op == "stage":
        (root/"new.py").write_text(changed["new.py"])
        (root/"new.py").chmod(0o644)
    def command(args, *data):
        if args[0] == "apply" and "--check" not in args:
            (root/"other").write_text("parallel edit")
        if args[0] == "add":
            (root/"other").write_text("parallel edit")
        return b""
    monkeypatch.setattr(local, "client", lambda _:command)
    monkeypatch.setattr(local, "confirm", lambda *_:None)
    monkeypatch.setattr(local, "verify_receipt", lambda *_:None)
    (tmp_path/"data").mkdir(exist_ok=True)
    with pytest.raises(ValueError, match="BLOCKED"):
        local.execute(SimpleNamespace(folder=root,read=lambda *_:r,connect=f.Engine(tmp_path).connect),"p",
                      SimpleNamespace(operation=op, run="X", version=3))
    assert (root/"other").read_text() == "parallel edit"


@pytest.mark.skipif(not os.getenv("DEVAGENT_QA_IMAGE"), reason="Local QA image required")
@pytest.mark.parametrize("check,verdict", [("assertEqual(calc.add(1, 2), 3)", "PASS"),
                                            ("assertEqual(1, 1)", "BLOCKED"),
                                            ("assertEqual(1, 2)", "BLOCKED"),
                                            ("id()", "BLOCKED"),
                                            ("skipTest('missing')", "BLOCKED")])
def test_frozen_suite_runs_in_docker(check, verdict):
    test = ("import unittest, calc\nclass Regression(unittest.TestCase):\n"
            "    def test_it(self): self." + check + "\n")
    files = {"calc.py":(b"def add(x,y): return x+y\n",420),"test_calc.py":(test.encode(),420)}
    r = dict(plan=dict(image=os.environ["DEVAGENT_QA_IMAGE"], kind="FUNC-ONLY",
                       inputs=list(files), regression_files=["test_calc.py"]),
             candidate="new", cases=[dict(id="TC-1",input="[1,2]",action="add",expected="3")])
    report = sandbox.verify(r, files)
    assert report["verdict"] == verdict, report.get("stderr")


def test_documented_gates_and_frozen_inventory(tmp_path):
    from pathlib import Path
    guide = Path(__file__).parents[1] / "skills/dev/references/isolation.md"
    context, plan, submission = [json.loads(x.split("~~~")[0])
                                 for x in guide.read_text().split("~~~json")[1:]]
    plan["image"] = "sha256:" + "a"*64
    (tmp_path / "calc.py").write_text("def add(x,y): return x-y\nlegacy = 42\n")
    (tmp_path / "test_calc.py").write_text("import calc\n")
    _, files = snapshot(tmp_path)
    context["facts"].append(dict(file="test_calc.py", line=1, quote="import calc", finding="imports"))
    context["citations"]["callers"] = [2]
    r = dict(id="run", title="test", version=1, baseline="B", frontier={}, decisions={},
             cases=[], changes={})
    f.close_discovery(r, context, files)
    with pytest.raises(ValueError, match="Incomplete coverage"):
        f.prepare(r, dict(plan, waivers={}), files)
    with pytest.raises(ValueError, match="Missing existing"):
        f.prepare(r, plan, files)
    plan.update(regression_files=["test_calc.py"], inputs=["calc.py", "test_calc.py"])
    context["roots"].append("test_calc.py")
    f.close_discovery(r, context, files)
    task = plan["tasks"][0]
    with pytest.raises(ValueError, match="read-only"):
        f.prepare(r, dict(plan, tasks=[dict(task, regions={"test_calc.py":[1,1]})]), files)
    f.prepare(r, plan, files)
    r["tasks"]["A"].update(state="working", until=10**12, lease=submission["lease"])
    f.submit_candidate(r, "A", submission, files)
    assert r["candidate"] and r["suite"]


def test_offload_audit_requires_real_successful_dispatch():
    key = "OFFLOAD_VERIFY_STATUS"
    r = dict(plan=dict(audit_na={}), candidate="c", qa=dict(checks={key:{"status":"PASS"}}))
    call = dict(role="developer", model="demo", mid="m", cost=0, status="ok")
    for calls in ([], [dict(call, role="jev")], [dict(call, cost=None)],
                  [dict(call, status="HTTP 429")], [dict(call, status="ok-ish")]):
        f.reconcile_calls(r, calls)
        assert key not in r["qa"]["checks"]
    f.reconcile_calls(r, [call])
    assert key not in r["qa"]["checks"]
    r["plan"]["audit_na"][key] = "offline"
    f.reconcile_calls(r, [call])
    assert r["qa"]["verdict"] == "BLOCKED"


@pytest.mark.parametrize("path,old,new", [
    ("x.php", "$qty=7;", "$qty=7; return;"),
    ("x.py", "n=1", "n=2; return"),
    ("x.py", "n=1", "n=2; raise Exception()"),
    ("x.vue", "if (ready) {", "if (false) {"),
    ("x.js", "reserve();", "cancel();"),
    ("x.py", "n=1", "n = 2"),
])
def test_legacy_and_mixed_format(path, old, new):
    before = (old+"\nlegacy()\n").encode()
    with pytest.raises(ValueError):
        candidate({path:(before,420)}, {path:[1,1]}, {path:new+"\nlegacy()\n"})


def test_indirect_inventory_duplicate_categories_and_discovery():
    from pathlib import Path
    guide = Path(__file__).parents[1] / "skills/dev/references/isolation.md"
    context, plan, _ = [json.loads(x.split("~~~")[0]) for x in guide.read_text().split("~~~json")[1:]]
    plan["image"] = "sha256:"+"a"*64
    files = {"calc.py":(b"def add(x,y): return x-y\nlegacy = 42\n",420),
             "tests/test_api.py":(b"def test_api(client): assert client.get('/add')\n",420)}
    r = dict(id="run", version=1, title="test", frontier={}, decisions={}, baseline="b",
             tasks={}, conflicts=[], index=0)
    with pytest.raises(ValueError, match="citations"):
        f.close_discovery(r,dict(context,citations={}),files)
    f.close_discovery(r,context,files)
    with pytest.raises(ValueError, match="New conflict"):
        f.transition(r,"reopen","",dict(reason="same fact repeated",evidence=context["facts"][0]),files,0)
    with pytest.raises(ValueError, match="indirect"):
        f.prepare(r,plan,files)
    with pytest.raises(ValueError, match="invariants"):
        f.prepare(r,dict(plan,invariants={}),files)
    plan["excluded_tests"] = {"tests/test_api.py":"Unrelated API endpoint for mock demo"}
    ac = plan["ac"]["AC-1"]
    ac["coverage"] = ["normal","negative","retry","boundary","regression"]
    with pytest.raises(ValueError, match="One scenario"):
        f.prepare(r,dict(plan,waivers={}),files)
    ac["coverage"] = ["normal"]
    plan["ac"]["AC-2"].update(given="[2, 3]",when="add")
    with pytest.raises(ValueError, match="Duplicate scenario"):
        f.prepare(r,plan,files)


def test_dispatch_receipts_and_closed_ledger():
    key = "OFFLOAD_VERIFY_STATUS"
    r = dict(plan=dict(audit_na={},dispatch={"A":"backend"}),candidate="c",package="pkg",
             changes={"x":"new"},tasks={"A":dict(paths=["x"],accepted_lease="lease")},qa={})
    row = dict(task="A",role="backend",package="pkg",lease_hash="lease",files_hash=digest(r["changes"]),
               model="free",mid="m",cost=0,status="ok",request_hash="q",response_hash="a")
    for field in ("role","task","package","lease_hash","files_hash","request_hash","response_hash"):
        f.reconcile_calls(r,[dict(row,**{field:"analyst" if field=="role" else ""})])
        assert key not in r["qa"]["checks"]
    f.reconcile_calls(r,[row])
    assert r["qa"]["checks"][key]["candidate"] == "c"
    with pytest.raises(ValueError,match="closed"):
        f.check_role(r,"reviewer")


def test_independent_approval_and_routing():
    from integrations.standalone.hub import worker
    with pytest.raises(ValueError,match="identity"):
        f.confirm(dict(plan=dict(review_policy="independent")),"approve")
    engine = SimpleNamespace(read=lambda *_:dict(factory=3,state="active"))
    for level, model in (("easy",""),("auto","override")):
        with pytest.raises(ValueError,match="override"):
            worker(SimpleNamespace(project="p"),engine,
                   SimpleNamespace(run="r",role="backend",difficulty=level,model=model))


@pytest.mark.parametrize("fault",["attributes","concurrent"])
def test_preflight_stops_before_write(tmp_path,fault):
    def git(args,*data):
        if args[0]=="hash-object" and args[-1]=="--no-filters":
            if fault=="attributes":
                return b"different"
            (tmp_path/"parallel").write_text("user")
        assert args[0] in ("hash-object","ls-files")
        return b""
    with pytest.raises(ValueError, match="BLOCKED"):
        local.preflight(git,tmp_path,{},b"",{"new.py":"pass\n"},False)


@pytest.mark.skipif(not os.getenv("DEVAGENT_QA_IMAGE"), reason="Local QA image required")
@pytest.mark.parametrize("persistent", [True,False])
def test_unsupported_evidence_blocked(persistent):
    r = dict(plan=dict(image=os.environ["DEVAGENT_QA_IMAGE"],kind="FUNC-ONLY",inputs=["calc.py"],
                       cleanup="persistent" if persistent else "fixture-only"),
             candidate="c",cases=[dict(id="TC-1",input="[1,2]",action="add",expected="3",
                                       category="normal" if persistent else "retry")])
    report = sandbox.verify(r,{"calc.py":(b"def add(x,y): return x+y\n",420)})
    assert report["verdict"]=="BLOCKED"
    assert report["results"]["TC-1"]["status"]=="BLOCKED"
    if persistent:
        assert report["leftovers"] is None
    else:
        assert "Retry" in report["reason"]


@pytest.mark.parametrize("old,new", [("enabled = True","enabled = False"),
                                      ("reserve(7);","reserve(0);"),("n= 1","n =2")])
def test_preserve_flags_arguments_and_spacing(old,new):
    path = "order.php" if ";" in old else "order.py"
    with pytest.raises(ValueError):
        candidate({path:((old+"\nlegacy()\n").encode(),420)}, {path:[1,1]},
                  {path:new+"\nlegacy()\n"})


@pytest.mark.parametrize("config,body,path", [
    ("cypress.config.ts","{}","flows/order.cy.ts"),
    ("playwright.config.ts","testDir: 'flows'","flows/order.ts"),
    ("vitest.config.ts","include: ['qa/**/*.{ts,js}']","qa/order.js"),
    ("phpunit.xml","<directory>checks</directory>","checks/order.php"),
    ("Pest.php","uses(User::class)->in('cases');","cases/order.php"),
    ("package.json",'{"scripts":{"test":"node smoke/order.js"}}',"smoke/order.js"),
])
def test_configured_test_inventory(config,body,path):
    assert path in f.inventory_files({config:(body.encode(),420),path:(b"test",420)})


def test_unknown_dynamic_inventory():
    with pytest.raises(ValueError,match="Dynamic"):
        f.inventory_files({"playwright.config.ts":(b"testDir: process.env.DIR",420)})


@pytest.mark.parametrize("action,value,kind", [("legacy","label","FUNC-ONLY"),
                                               ("read heading","label","UI-CHANGE"),
                                               ("add","[true, 3]","FUNC-ONLY")])
def test_ignored_action_inputs(action,value,kind):
    with pytest.raises(ValueError):
        sandbox.scenario(action,value,"regression",kind)


def test_source_provenance_and_known_invariant():
    files = {"x.py":(b"value = 1\n",420)}
    proof = dict(file="x.py",line=1,quote="value = 1",finding="existing value")
    for field in ("invariant","decision"):
        r = dict(tasks={"A":dict(paths=["x.py"])},conflicts=[],decisions={"D":dict(topic="x")},
                 plan=dict(invariants={}))
        if field == "invariant":
            r["plan"]["invariants"]["AC-1"] = proof
        else:
            r["decisions"]["D"]["source"] = proof
        with pytest.raises(ValueError,match="New conflict"):
            f.transition(r,"reopen","A",dict(reason="same line repeated",decision="D",evidence=proof),files,0)


def test_exclusive_and_interrupted_local_write(tmp_path,monkeypatch):
    with local.exclusive(tmp_path):
        with pytest.raises(ValueError, match="concurrent"):
            with local.exclusive(tmp_path):
                pytest.fail("second writer")
    root = tmp_path/"project"
    root.mkdir()
    state = dict(factory=3,version=1,state="completed",review="APPROVED",id="r",
                 title="t",decisions={},baseline=digest({}),plan_version=1,plan={"kind":"FUNC-ONLY"},
                 manifest=str(tmp_path/"manifest"),changes={"new.py":"pass\n"},
                 tasks={"A":{"regions":{"new.py":[1,0]}}})
    state["approval"]=state["package"]=f.package(state)
    state["candidate"]=digest([state["package"],state["changes"]])
    def run(args,*data):
        if args[0]=="apply" and "--check" not in args:
            raise InterruptedError
        return b""
    monkeypatch.setattr(local,"client",lambda _:run)
    monkeypatch.setattr(local,"verify_receipt",lambda _:None)
    monkeypatch.setattr(local,"confirm",lambda *_:None)
    (tmp_path/"data").mkdir(exist_ok=True)
    engine=SimpleNamespace(folder=root,read=lambda *_:state,connect=f.Engine(tmp_path).connect)
    args=SimpleNamespace(operation="apply",run="r",version=1)
    with pytest.raises(InterruptedError):
        local.execute(engine,"p",args)
    with pytest.raises(ValueError,match="reconcile-write"):
        local.execute(engine,"p",args)
    args.operation="reconcile-write"
    local.execute(engine,"p",args)
    assert not list(root.iterdir()) and list(tmp_path.glob("reviewed-*"))


@pytest.mark.skipif(not os.getenv("DEVAGENT_QA_IMAGE"),reason="Local QA image required")
def test_unrelated_assertion_after_business_call():
    test = b"import unittest, calc\nclass T(unittest.TestCase):\n def test_x(self):\n  calc.add(1,2)\n  self.assertEqual(1,1)\n"
    files={"calc.py":(b"def add(x,y): return x+y\n",420),"test_calc.py":(test,420)}
    r=dict(plan=dict(image=os.environ["DEVAGENT_QA_IMAGE"],kind="FUNC-ONLY",inputs=list(files),
                     regression_files=["test_calc.py"]),candidate="c",
           cases=[dict(id="TC-1",action="add",input="[1,2]",expected="3")])
    assert sandbox.verify(r,files)["verdict"]=="BLOCKED"


@pytest.mark.skipif(not os.getenv("DEVAGENT_QA_IMAGE"),reason="Local QA image required")
def test_inventory_state_oracle_and_retry():
    src = b"""def reserve(state, name, qty):
    if name not in state['accepted'] and 0 < qty <= state['stock']:
        state['stock'] -= qty
        state['accepted'].append(name)
"""
    r=dict(plan=dict(image=os.environ["DEVAGENT_QA_IMAGE"],kind="FUNC-ONLY",inputs=["calc.py"]),
           candidate="c",cases=[dict(id="TC-1",action="reserve",category="retry",
              input='[10,[["A",7],["B",7],["A",7]]]',expected='[[3,["A"]],[3,["A"]],[3,["A"]]]')])
    assert sandbox.verify(r,{"calc.py":(src,420)})["verdict"]=="PASS"
    r["cases"][0]["expected"]='[[3,["A"]],[-4,["A","B"]],[-4,["A","B"]]]'
    bad=src.replace(b"qty <= state['stock']",b"qty <= 10")
    assert sandbox.verify(r,{"calc.py":(bad,420)})["verdict"]=="FAIL"


def test_concurrent_resume_single_version(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    root = tmp_path / "app"
    root.mkdir()
    (tmp_path / "data").mkdir()
    engine = f.Factory(tmp_path,root)
    r = engine.apply("p","a","start",summary="resume",data=dict(mode="guided"))
    paused = engine.apply("p","a","pause",r["id"],r["version"])
    def resume(_):
        try:
            return engine.apply("p","a","resume",r["id"],paused["version"])["state"]
        except ValueError as exc:
            return str(exc)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(resume,range(2))) == ["Stale version","active"]


@pytest.mark.skipif(not os.getenv("DEVAGENT_QA_IMAGE"),reason="Local QA image required")
def test_legacy_baseline_cannot_be_rewritten():
    run=dict(candidate="candidate",baseline="baseline",attempt="b"*32,
             plan=dict(image=os.environ["DEVAGENT_QA_IMAGE"],kind="FUNC-ONLY",inputs=["calc.py"]),
             cases=[dict(id="TC-1",action="legacy",input="constant",expected="43",category="regression")])
    before={"calc.py":(b"legacy = 42\n",420)}
    after={"calc.py":(b"legacy = 43\n",420)}
    report=sandbox.verify(run,after,before)
    assert report["baseline_evidence"]["verdict"]=="FAIL"
    assert report["verdict"]==report["results"]["TC-1"]["status"]=="BLOCKED"
    assert report["container"] != report["baseline_evidence"]["container"]


def test_missing_distinct_citations():
    from pathlib import Path
    sample=(Path(__file__).parents[1]/"skills/dev/references/isolation.md").read_text()
    data=json.loads(sample.split("~~~json")[1].split("~~~")[0])
    data["citations"]["legacy"]=[0]
    data["citations"]["rules"]=[1]
    with pytest.raises(ValueError,match="Separate legacy"):
        f.close_discovery(dict(frontier={},decisions={}),data,
                          {"calc.py":(b"def add(x,y): return x-y\nlegacy = 42\n",420)})


def test_assignment_feeding_legacy_call():
    with pytest.raises(ValueError,match="protected legacy"):
        candidate({"x.php":(b"$qty=7;\nreserve($qty);\n",420)},{"x.php":[1,1]},
                  {"x.php":"$qty=0;\nreserve($qty);\n"})
