"""Synthetic Standalone lifecycle, approval, QA and scope regressions."""
import json
import os
from argparse import Namespace
from pathlib import Path
import subprocess
import sys

import pytest

from integrations.standalone.hub import factory, lifecycle, recovery, sandbox, scope, suites
from integrations.standalone.hub.snapshot import snapshot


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
    plan.write_text(json.dumps(dict(regions={"A.php":[2,2]},cases={"TC-1":"ok"},
                                    intent="fix",preserve="unchanged")))
    command(sess,"native",file=plan)
    dashboard = subprocess.check_output([sys.executable,"integrations/standalone/run.py","--root",str(e.folder),"dashboard",rid],
                                        env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd())),text=True)
    assert "Native" in dashboard and "NO MANAGED APPROVAL" in dashboard
    with pytest.raises(ValueError,match="managed actions disabled"):
        e.apply(key,"agent","pause",rid,2)
    (e.folder/"A.php").write_text("<?php\n// improved\n// preserve\n")
    report = command(sess,"native-check")
    assert not report["scope_errors"] and report["cases"]["TC-1"]["status"]=="NOT RUN"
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
        return subprocess.run([sys.executable,"integrations/standalone/run.py","--root",str(folder),*args],
            capture_output=True,text=True,env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd())))
    rid=json.loads(call("start","plan","survey").stdout)["id"]
    body=tmp_path/"body.json"
    body.write_text(json.dumps(dict(version=1,action="finish",summary="survey",data={"report":"synthetic evidence "*6000})))
    assert call("submit",rid,"--file",str(body)).returncode==0
    assert json.loads(call("doctor","--run",rid).stdout)["mode"]=="plan"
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
def test_multiple_suites(monkeypatch):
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
