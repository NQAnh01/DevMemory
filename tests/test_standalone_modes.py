"""Synthetic Standalone lifecycle, approval, QA and scope regressions."""
import json
import os
from argparse import Namespace
from pathlib import Path
import subprocess
import sys

import pytest

from standalone.hub import factory, lifecycle, recovery, sandbox, scope, suites
from standalone.hub.snapshot import snapshot


def project(home, name, mode="dev"):
    state = home / ".devagent"
    (state / "data").mkdir(parents=True, exist_ok=True)
    root = home / name
    root.mkdir()
    (root / "A.php").write_text("<?php\n// original\n// preserve\n")
    engine = factory.Factory(state, root)
    key = recovery.identity(root)
    r = engine.apply(key,"fixture","start",summary=name,data=dict(mode=mode))
    return engine,key,r["id"]


def command(session, action, **options):
    engine,key,run = session
    version = engine.read(key,run)["version"]
    return lifecycle.execute(engine,key,Namespace(command=action,run=run,version=version,**options))


def test_link_and_recovery(tmp_path, monkeypatch):
    a = project(tmp_path,"web","plan")
    b = project(tmp_path,"api","discover")
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    command(a,"promote")
    assert command(a,"gate-check")["mode"] == "dev"
    options = dict(peer=b[0].folder,peer_run=b[2],peer_version=1)
    with pytest.raises(ValueError, match="Stale"):
        command(a,"link",**dict(options,peer_version=0))
    assert not command(a,"gate-check")["paired"]
    command(a,"link",**options)
    assert command(a,"gate-check")["paired"]
    assert command(b,"gate-check")["mode"] == "dev"
    (a[0].folder/"untracked").write_text("new")
    assert command(a,"gate-check")["changed"] == ["untracked"]
    command(a,"refresh")
    assert not command(a,"gate-check")["changed"]


def test_native_scope_and_evidence(tmp_path,monkeypatch):
    sess = project(tmp_path,"web","plan")
    e,key,rid = sess
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    plan = tmp_path/"native.json"
    plan.write_text(json.dumps(dict(regions={"A.php":[2,2]},maintenance={"A.php":{"comments":"Update approved fixture label"}},cases={"TC-1":"ok"},
                                    intent="fix",preserve="unchanged")))
    command(sess,"native",file=plan)
    dashboard = subprocess.check_output([sys.executable,"standalone/run.py","--root",str(e.folder),"dashboard",rid],
                                        env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd())),text=True)
    assert "Native" in dashboard and "NO MANAGED APPROVAL" in dashboard
    with pytest.raises(ValueError,match="managed actions disabled"):
        e.apply(key,"agent","pause",rid,2)
    (e.folder/"A.php").write_text("<?php\n// improved\n// preserve\n")
    report = command(sess,"native-check")
    assert not report["scope_errors"] and report["cases"]["TC-1"]["status"]=="NOT RUN"
    assert report["impact"]["A.php"]["signals"]==["comments"]
    evidence = tmp_path/"evidence.json"
    evidence.write_text(json.dumps(dict(candidate=report["candidate"],cases={"TC-1":dict(
        actual="ok",exit=0,argv=["phpunit"],stdout="local result")})))
    assert command(sess,"native-check",file=evidence)["cases"]["TC-1"]["status"]=="UNVERIFIED"
    (e.folder/"unexpected").touch()
    assert command(sess,"native-check")["verdict"]=="BLOCKED"
    with pytest.raises(ValueError, match="Stale"):
        command(sess,"native-close",file=evidence)
    (e.folder/"unexpected").unlink()
    command(sess,"native-close",file=evidence)
    assert not e.read(key,rid).get("approval")


def test_large_cli(tmp_path):
    folder=tmp_path/"repo"
    folder.mkdir()
    def call(*args):
        return subprocess.run([sys.executable,"standalone/run.py","--root",str(folder),*args],
            capture_output=True,text=True,env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd())))
    rid=json.loads(call("start","plan","survey").stdout)["id"]
    body=tmp_path/"body.json"
    body.write_text(json.dumps(dict(version=1,action="finish",summary="survey",data={"report":"synthetic evidence "*6000})))
    assert call("submit",rid,"--file",str(body)).returncode==0
    diagnosis=call("doctor","--run",rid)
    assert diagnosis.returncode==2 and json.loads(diagnosis.stdout)["mode"]=="plan"
    (folder/"bad:").touch()
    assert "bad:" in call("doctor").stderr


def test_multi_region_and_prior_edits():
    p="A.php"
    files={p:(b"foo(1);\nkeep();\nx = 1;\n",420)}
    t1=dict(regions={p:[1,1]},replacements={p:{"1":"bar(2);\n"}})
    t2=dict(regions={p:[3,3]})
    tasks={"one":t1,"two":t2}
    first={p:"bar(2);\nkeep();\nx = 1;\n"}
    result={p:"bar(2);\nkeep();\nx = 2;\n"}
    scope.submit(files,tasks,t1,{},first)
    scope.submit(files,tasks,t2,first,result)
    for bad in ("foo(1);\nkeep();\nx = 2;\n","bar(2);\nother();\nx = 2;\n"):
        with pytest.raises(ValueError):
            scope.submit(files,tasks,t2,first,{p:bad})
    with pytest.raises(ValueError):
        scope.validate(files,{p:[[1,2],[2,3]]},{})


def fixture():
    old="tests/OldTest.php"
    new="tests/NewTest.php"
    files={old:(b"""<?php
class OldTest extends PHPUnit\\Framework\\TestCase {
    public function testKept(): void {
        $this->assertSame('testing', app()->environment());
    }
}
""",420),"Panel.vue":(b"""<script lang="ts">
import Label from './Label.vue'
export default {components:{Label}}
</script><template><Label/></template><style scoped>span { color:red }</style>""",420),
        "Label.vue":(b'<template><span data-testid="result">ready</span></template>',420)}
    php=os.getenv("DEVAGENT_PHP_IMAGE","sha256:"+"a"*64)
    vue=os.getenv("DEVAGENT_VUE_IMAGE","sha256:"+"b"*64)
    tests=[dict(id="TC-1",ac="AC-1",action="phpunit",input=old+"::testKept",expected="PASS",category="regression"),
           dict(id="TC-2",ac="AC-1",action="phpunit",input=new+"::testQueue",expected="PASS",category="normal")]
    ui=dict(id="TC-3",ac="AC-1",action="vue",input=json.dumps(dict(component="Panel.vue",click=[],observe="result")),
            expected="ready/ready",category="normal")
    fact=dict(file=old,line=2,quote=files[old][0].decode().splitlines()[1],finding="frozen regression")
    plan=dict.fromkeys("intent rules flow impact dependencies contracts reuse risks non_goals preserve allowed_behavior prohibited validation".split(),"synthetic")
    plan.update(kind="UI-CHANGE",invariants={"AC-1":fact},facts=[fact],unknowns=[],risk="low",
        inputs=[*files,new],new_tests=[new],regression_files=[old],review_policy="session",cleanup="fixture-only",
        audit_na=dict.fromkeys(sandbox.AUDITS[1:],"offline fixture only"),waivers=dict.fromkeys(
            ["retry","boundary","negative"],"synthetic only"),ac={"AC-1":dict(given="pending order",
            when="dispatch order",then="ready",coverage=["normal","regression"])},
        tasks=[dict(id="A",goal="cover",needs=[],regions={new:[1,0]},criteria=["AC-1"])],
        suites=[dict(id="api",kind="FUNC-ONLY",image=php,inputs=[old,new],tests=[old,new],cases=tests),
                dict(id="ui",kind="UI-CHANGE",image=vue,inputs=["Panel.vue","Label.vue"],tests=[],cases=[ui])])
    tests[1]["ac"]="AC-2"
    ui["ac"]="AC-3"
    plan["tasks"][0]["criteria"]=["AC-1","AC-2","AC-3"]
    plan["ac"]={tc["ac"]:dict(given=tc["input"],when=action,then=tc["expected"],coverage=[tc["category"]])
                for tc,action in zip([*tests,ui],["$this->assertSame('testing', app()->environment());","$this->assertTrue(app()->isBooted());\n$this->assertInstanceOf(Illuminate\\Support\\Testing\\Fakes\\QueueFake::class, app('queue'));\n$this->assertInstanceOf(Illuminate\\Support\\Testing\\Fakes\\MailFake::class, app('mailer'));","vue"])}
    r=dict(id="demo",version=1,title="fixture",baseline="original",frontier={},decisions={},changes={},
           context=dict(roots=[new],facts=[fact],citations=dict(legacy=[0])),cases=[],state="active",index=0)
    r["gate1"]=factory.digest([r["baseline"],r["context"],{}])
    return r,plan,files


def test_missing_method_and_capabilities(monkeypatch):
    r,plan,files=fixture()
    factory.prepare(r,plan,files)
    monkeypatch.setattr(sandbox,"inspect_image",lambda *a: (_ for _ in ()).throw(ValueError("missing image")))
    assert len(suites.preflight(r["plan"],files))==2
    plan["suites"][0]["cases"][0]["input"]="tests/OldTest.php::testMissing"
    with pytest.raises(ValueError,match="Missing PHPUnit method"):
        factory.prepare(r,plan,files)


@pytest.mark.skipif(not (os.getenv("DEVAGENT_PHP_IMAGE") and os.getenv("DEVAGENT_VUE_IMAGE")), reason="Docker images")
def test_multiple_suites(monkeypatch,tmp_path):
    r,plan,files=fixture()
    factory.prepare(r,plan,files)
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    factory.transition(r,"approve","",{},files,0)
    import time
    factory.transition(r,"claim","A",{},files,time.time())
    test="""<?php
class NewTest extends PHPUnit\\Framework\\TestCase {
    public function testQueue(): void {
        $this->assertTrue(app()->isBooted());
        $this->assertInstanceOf(Illuminate\\Support\\Testing\\Fakes\\QueueFake::class, app('queue'));
        $this->assertInstanceOf(Illuminate\\Support\\Testing\\Fakes\\MailFake::class, app('mailer'));
    }
}
"""
    changes={"tests/NewTest.php":test}
    cases=[tc for suite in plan["suites"] for tc in suite["cases"]]
    factory.submit_candidate(r,"A",dict(files=changes,lease=r["tasks"]["A"]["lease"],cases=cases),files)
    import uuid
    r["attempt"]=uuid.uuid4().hex
    factory.transition(r,"qa","",{},files,0)
    assert r["qa"]["verdict"]=="PASS", [(v.get("reason"),v.get("stderr","")[-500:]) for v in r["qa"]["reports"].values()]
    assert len(r["qa"]["results"])==3 and len(set(r["qa"]["container"]))==2
    assert r["qa"]["leftovers"]==0 and len(r["qa"]["artifacts"])==2
    from standalone.hub import regression
    for path,(content,mode) in files.items():
        target=tmp_path/path
        target.parent.mkdir(exist_ok=True,parents=True)
        target.write_bytes(content)
        target.chmod(mode)
    current,source=snapshot(tmp_path)
    expected=dict(current)
    expected["tests/NewTest.php"]=[factory.digest(test.encode()),420]
    # Exercise actual replay adapters independently of the review (covered by installed CLI).
    monkeypatch.setattr(regression,"verified",lambda _:expected)
    fresh=regression.replay(r,current,source,True,None,uuid.uuid4().hex)
    assert fresh["verdict"]=="PASS" and len(fresh["artifacts"])==2
    assert not set(fresh["container"]).intersection(r["qa"]["container"])
    assert fresh["nonce"]!=r["attempt"] and len(fresh["results"])==3


def test_paired_modes_and_return(tmp_path, monkeypatch):
    a,b = project(tmp_path,"client"),project(tmp_path,"api")
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    command(a,"link",peer=b[0].folder,peer_run=b[2],peer_version=1)
    spec=tmp_path/"scope.json"
    spec.write_text(json.dumps(dict(intent="label",preserve="legacy",regions={"A.php":[2,2]},maintenance={"A.php":{"comments":"Update approved fixture label"}},cases={"TC-1":"ok"})))
    with pytest.raises(ValueError,match="peer-version"):
        command(a,"native",file=spec)
    with pytest.raises(ValueError,match="Stale"):
        command(a,"native",file=spec,peer_version=1,peer_file=spec)
    assert command(a,"gate-check")["version"]==2
    command(a,"native",file=spec,peer_version=2,peer_file=spec)
    (a[0].folder/"A.php").write_text("<?php\n// new\n// preserve\n")
    with pytest.raises(ValueError,match="Close Native"):
        command(a,"managed",peer_version=3)
    (b[0].folder/"unrelated").touch()
    with pytest.raises(ValueError,match="scope violations"):
        command(a,"native-close",peer_version=3)
    assert command(a,"gate-check")["state"]=="native"
    (b[0].folder/"unrelated").unlink()
    command(a,"native-close",peer_version=3)
    assert command(a,"gate-check")["report"].endswith("NATIVE_REPORT.json")
    assert "NOT RUN" in command(b,"gate-check")["verdict"]
    command(a,"managed",peer_version=4)
    for sess in (a,b):
        d=command(sess,"gate-check")
        assert d["version"]==5 and d["paired"] and not d["gate1"] and not d["approval"]
        assert d["execution"]=="managed" and not d["changed"]


def test_brief_cli_and_cache(tmp_path):
    e,key,rid=project(tmp_path,"client")
    def cli(*args,code=0):
        proc=subprocess.run([sys.executable,"standalone/run.py","--root",str(e.folder),*args],
            capture_output=True,text=True,env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd())))
        assert proc.returncode==code,proc.stderr
        return proc.stdout
    assert "resume" not in cli("menu")
    assert "no live worker" in cli("dashboard",rid)
    assert json.loads(cli("check",code=2))["blockers"]
    assert json.loads(cli("tasks"))[0]["id"]==rid
    first=json.loads(cli("continue","--find","original"))
    assert first["excerpts"][0]["line"]==2
    follow=["brief",rid,"--find","original","--since",first["cursor"]]
    assert json.loads(cli(*follow))["unchanged"]
    (e.folder/"A.php").write_text("<?php\n// changed\n")
    latest=json.loads(cli(*follow))
    assert latest["baseline_changed"] and latest["matches"]==0
    assert "original" not in cli("brief","--path","A.php","--line","2")
    other=json.loads(cli("--compact","start","guided","second"))
    assert "changes" not in other and other["id"]!=rid
    cli("continue",code=1)
    cli("check",code=1)
    cli("brief",rid,"--path","../A.php","--line","1",code=1)


def test_native_rechecks_decisions(tmp_path,monkeypatch):
    e,key,rid=sess=project(tmp_path,"app")
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    question=dict(id="X",topic="legacy",question="change?",depends=[],options=["yes","no"],
                  recommendation="yes",source=dict(file="A.php",line=2,quote="// original",finding="legacy"))
    e.apply(key,"local-agent","frontier",rid,1,summary="clarify",data={"questions":[question]})
    e.apply(key,"local-agent","decision",rid,2,summary="answer",data={"X":"yes"})
    spec=tmp_path/"scope.json"
    spec.write_text(json.dumps(dict(intent="label",preserve="flow",regions={"A.php":[2,2]},maintenance={"A.php":{"comments":"Update approved fixture label"}},cases={"TC-1":"ok"})))
    command(sess,"native",file=spec)
    (e.folder/"A.php").write_text("<?php\n// new\n// preserve\n")
    command(sess,"native-close")
    (e.folder/"extra").touch()
    with pytest.raises(ValueError,match="Changed since"):
        command(sess,"managed")
    (e.folder/"extra").unlink()
    command(sess,"managed")
    assert e.read(key,rid)["pending_topics"]=={"X":"legacy"}
    assert "Open decisions" in command(sess,"gate-check")["blockers"]


def test_interactive_keys(tmp_path):
    import pty
    import select
    master,slave=pty.openpty()
    env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd()))
    root=tmp_path/"empty"
    root.mkdir()
    proc=subprocess.Popen([sys.executable,"standalone/run.py","--root",str(root),"menu"],
                          stdin=slave,stdout=slave,stderr=slave,env=env)
    def read_to(label):
        data=b""
        while label.encode() not in data:
            assert select.select([master],[],[],10)[0],data
            data+=os.read(master,4096)
        return data
    try:
        read_to("Esc/q")
        os.write(master,b"\x1b[B")
        assert b"> 2" in read_to("Esc/q")
        os.write(master,b"7")
        report = read_to("Esc/q")
        assert b"Codex" in report and b"R36" in report and b"R01" in report
        os.write(master,b"4")
        assert "Chưa có".encode() in read_to("Esc/q")
        os.write(master,b"\x1b")
        assert proc.wait(timeout=5)==0
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait()
        os.close(master)
        os.close(slave)


def test_legacy_split_mode_recovery(tmp_path,monkeypatch):
    a,b=project(tmp_path,"client"),project(tmp_path,"api")
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    command(a,"link",peer=b[0].folder,peer_run=b[2],peer_version=1)
    # Model an existing V3.4.1 row where only the client transitioned.
    e,key,rid=a
    with e.connect() as db:
        row=e.get(db,key,rid)
        current,files=snapshot(e.folder)
        originals=lifecycle.begin_native(row,files,dict(intent="change",preserve="flow",
            regions={"A.php":[2,2]},maintenance={"A.php":{"comments":"Update approved fixture label"}},cases={"TC-1":"expected"}))
        lifecycle.save(e,db,key,row,"native",current)
        (Path(row["reports"])/"native-originals.json").write_text(json.dumps(originals))
    (e.folder/"A.php").write_text("<?php\n// new\n// preserve\n")
    command(a,"native-close",peer_version=2)
    assert command(b,"gate-check")["version"]==2
    command(a,"managed",peer_version=2)
    assert all(command(s,"gate-check")["execution"]=="managed" for s in (a,b))


@pytest.mark.parametrize("name",[".editorconfig",".github/workflows/test.yml",".htaccess",".prettierrc"])
def test_native_config_integrity(tmp_path,monkeypatch,name):
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    sess=project(tmp_path,"web")
    root=sess[0].folder
    target=root/name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text("baseline")
    spec=tmp_path/"scope.json"
    spec.write_text(json.dumps(dict(intent="change",preserve="other",regions={"A.php":[2,2]},
        maintenance={"A.php":{"comments":"Update fixture label"}},cases={"TC-1":"ok"})))
    command(sess,"native",file=spec)
    (root/"A.php").write_text("<?php\n// changed\n// preserve\n")
    (root/".env").write_text("synthetic")
    assert not command(sess,"native-check")["scope_errors"]
    target.write_text("modified")
    report=command(sess,"native-check")
    assert report["scope_errors"] and report["verdict"]=="BLOCKED"
    assert name not in snapshot(root)[1]
    with pytest.raises(ValueError,match="Hidden configuration"):
        command(sess,"native-close")


@pytest.mark.parametrize("category",["retry","concurrency","boundary","negative"])
def test_phpunit_cannot_attest_categories_by_label(category):
    r,plan,files=fixture()
    plan["waivers"].pop(category,None)
    plan["ac"]["AC-2"]["coverage"]=[category]
    plan["suites"][0]["cases"][1]["category"]=category
    with pytest.raises(ValueError,match="BLOCKED"):
        factory.prepare(r,plan,files)


def test_unrelated_php_assertion_and_unbound_vue():
    r,plan,files=fixture()
    tc=plan["suites"][0]["cases"][1]
    ac=plan["ac"]["AC-2"]
    files["tests/NewTest.php"]=(files["tests/OldTest.php"][0].replace(b"testKept",b"testQueue"),420)
    with pytest.raises(ValueError,match="observation"):
        sandbox.binding(tc,ac,files)
    with pytest.raises(ValueError,match="Unbound"):
        sandbox.binding(tc,dict(ac,given="Two orders of seven",when="reserve",then="Only one succeeds"),files)
    plan["ac"]["AC-3"]["then"]="different"
    with pytest.raises(ValueError,match="Unbound"):
        factory.prepare(r,plan,files)


def test_external_caller_requires_frozen_invariant(monkeypatch):
    from standalone.hub import navigation
    r,plan,files=fixture()
    monkeypatch.setattr(navigation,"related",lambda files:({"Panel.vue":["tests/NewTest.php"]},[]))
    with pytest.raises(ValueError,match="external callers"):
        factory.prepare(r,plan,files)


def test_high_risk_dynamic_call_blocked(monkeypatch):
    from standalone.hub import navigation
    r,plan,files=fixture()
    plan["risk"]="high"
    monkeypatch.setattr(navigation,"related",lambda files:({},["tests/NewTest.php"]))
    with pytest.raises(ValueError,match="dynamic callers"):
        factory.prepare(r,plan,files)


@pytest.mark.parametrize("action,raw,category",[
    ("add","[1,2]","negative"),("add","[1,2]","boundary"),
    ("reserve",'[10,[["A",7]]]','retry'),("reserve",'[10,[["A",7]]]','negative'),
    ("reserve",'[10,[["A",7]]]','boundary')])
def test_unsupported_category_input(action,raw,category):
    with pytest.raises(ValueError):
        sandbox.scenario(action,raw,category,"FUNC-ONLY")


def test_stale_approval_never_grants_apply():
    with pytest.raises(ValueError,match="fresh plan"):
        factory.verify_receipt(dict(protocol=6,plan={},qa=dict(verdict="PASS")))


def test_cli_qa_exit_codes():
    from standalone.run import outcome
    assert outcome({"qa":{"verdict":"FAIL"}})==2
    assert outcome({"qa":"BLOCKED"})==3
    assert outcome({"verdict":"FAIL"})==2
    assert outcome({"verdict":"PARTIAL"})==3
    assert outcome({"scope_errors":["changed"]})==5
    assert outcome({"qa":{"verdict":"PASS"}})==0


def test_inspection_binding(tmp_path, monkeypatch):
    from standalone.hub import inspection, maintenance
    monkeypatch.setenv("HOME", str(tmp_path))
    engine, key, rid = project(tmp_path, "app")
    run = engine.read(key, rid)
    panel = inspection.panel(engine, key, rid)
    assert rid in panel and "Chưa có plan" in panel
    assert all(item["rule"] in panel for item in maintenance.registry().values())
    assert engine.read(key, rid) == run
    run.update(plan=dict(kind="FUNC-ONLY", maintenance_version=maintenance.VERSION,
                         rule_set=maintenance.policy()), plan_version=3)
    assert "chưa duyệt" in inspection.binding(run)
    run["approval"] = factory.package(run)
    assert "Managed" in inspection.binding(run)
    run["approval"] = "invalid"
    assert "Managed" not in inspection.binding(run)
    run["plan"]["rule_set"] = "old"
    assert "cũ" in inspection.binding(run)
    run["execution"] = "native"
    assert "Native" in inspection.binding(run)


def test_inspection_skill_integrity(tmp_path, monkeypatch):
    from standalone.hub import inspection
    from scripts.ai_hub import digest
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".agents/skills/dev"
    (path / "agents").mkdir(parents=True)
    file = path / "SKILL.md"
    file.write_text("skill")
    (path / "agents/openai.yaml").write_text("meta")
    assert "chưa xác minh" in inspection.skills()
    manifest = tmp_path / ".config/ai-hub/manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({str(path): digest(path)}))
    assert inspection.skills().count("đã cài") == 1
    file.write_text("edited")
    assert "khác bản cài" in inspection.skills()
    file.unlink()
    file.symlink_to(manifest)
    assert "liên kết" in inspection.skills() and "đã cài" not in inspection.skills()
