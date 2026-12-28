"""V3.6 uses disposable projects, mock sign-ins and no model requests."""
from argparse import Namespace
from contextlib import closing
from pathlib import Path
import json
import os
import subprocess
import sys

import pytest

from integrations.standalone.hub import brief, connections, factory, gateway, lifecycle, recovery, regression
from integrations.standalone.hub.snapshot import snapshot


def fixture(tmp_path):
    root = tmp_path/"app"
    root.mkdir()
    (root/"A.php").write_text("<?php\n// feature\n")
    state = tmp_path/".devagent"
    (state/"data").mkdir(parents=True)
    engine = factory.Factory(state,root)
    key = recovery.identity(root)
    ids = [engine.apply(key,"local-agent","start",summary=name,data=dict(mode="dev"))["id"]
           for name in ("first","second")]
    return engine,key,ids


def test_project_memory_cache(tmp_path):
    e,key,ids=fixture(tmp_path)
    args=Namespace(run=ids[0],profile="balanced",find="feature",line=None,path=None,since=None,page=1)
    first=brief.build(e,key,args)
    args.run=ids[1]
    args.since=first["cursor"]
    assert brief.build(e,key,args)["matches"]==1
    with closing(e.connect()) as db:
        assert db.execute("SELECT count(*) FROM brief_index").fetchone()[0]==1
    (e.folder/"A.php").write_text("<?php\n// unrelated\n")
    assert brief.build(e,key,args)["matches"]==0


def test_other_run_conflict(tmp_path,monkeypatch):
    e,key,ids=fixture(tmp_path)
    monkeypatch.setattr(factory,"confirm",lambda *a:None)
    path=tmp_path/"scope.json"
    path.write_text(json.dumps(dict(intent="label",preserve="flow",regions={"A.php":[2,2]},cases={"TC-1":"ok"})))
    def begin(rid):
        return lifecycle.execute(e,key,Namespace(command="native",run=rid,version=1,file=path))
    begin(ids[0])
    with pytest.raises(ValueError,match="Conflicting"):
        begin(ids[1])
    with closing(e.connect()) as db:
        factory.check_overlaps(db,key,ids[1],["different.php"])
        assert e.get(db,key,ids[1])["version"]==1


def test_unreviewed_is_never_passed(tmp_path):
    e,key,ids=fixture(tmp_path)
    def cli(*args,code=0):
        result=subprocess.run([sys.executable,"integrations/standalone/run.py","--root",str(e.folder),*args],
            env=dict(os.environ,HOME=str(tmp_path),PYTHONPATH=str(Path.cwd())),capture_output=True,text=True)
        assert result.returncode==code,result.stderr
        return json.loads(result.stdout)
    assert cli("test","--all",code=3)["verdict"]=="NOT RUN"
    assert cli("test",ids[0],code=3)["verdict"]=="BLOCKED"
    assert cli("test","history")["history"][0]["run"]==ids[0]
    assert not cli("memory")["features"]
    assert len(cli("today")["tasks"])==2
    assert cli("budget")["daily_usd"]==0
    assert set(cli("connections"))=={"codex","opencode","antigravity"}
    assert all(row["quota"]=="UNKNOWN" for row in cli("quota").values())


@pytest.mark.parametrize("provider",["antigravity","codex","opencode"])
def test_login_adapter(tmp_path,monkeypatch,provider):
    name,login,check,_,_=connections.CLIENTS[provider]
    seen=[]
    def fake(argv,**kwargs):
        assert "OPENAI_API_KEY" not in kwargs["env"]
        assert kwargs["cwd"]!=str(tmp_path)
        seen.append(argv)
        return Namespace(returncode=0,stdout=b"ChatGPT",stderr=b"")
    monkeypatch.setattr(sys.stdin,"isatty",lambda:True)
    monkeypatch.setattr(sys.stderr,"isatty",lambda:True)
    monkeypatch.setattr("builtins.input",lambda:provider)
    monkeypatch.setattr(subprocess,"run",fake)
    monkeypatch.setenv("OPENAI_API_KEY","dummy")
    result=connections.auth(provider,name,True)
    assert seen==[[name,*login],[name,*check]]
    assert result==("LIST_AVAILABLE_AUTH_UNVERIFIED" if provider=="opencode" else "SIGNED_IN")


def test_zero_budget_and_project_binary(tmp_path,monkeypatch):
    exe=tmp_path/"agy"
    exe.write_text("exit 0")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH",str(tmp_path))
    assert connections.executable("agy",tmp_path) is None
    for free in (True,False):
        with pytest.raises(ValueError,match="Zero budget"):
            gateway.check_budget({"daily":0},{"base":"https://example.org/v1","free":free})
    gateway.check_budget({"daily":0},{"base":"http://127.0.0.1:8080","free":True})


def test_missing_original_and_modified_test(tmp_path,monkeypatch):
    e,key,ids=fixture(tmp_path)
    root=e.folder
    test=root/"test_a.py"
    test.write_text("def test_a(): assert True\n")
    manifest,_=snapshot(root)
    monkeypatch.setattr(regression,"verified",lambda _:manifest)
    row=dict(plan=dict(inputs=["test_a.py"],regression_files=["test_a.py"]),changes={})
    test.write_text("def test_a(): pass\n")
    current,files=snapshot(root)
    with pytest.raises(ValueError,match="Frozen"):
        regression.replay(row,current,files,False,None,"attempt")
    test.unlink()
    current,files=snapshot(root)
    with pytest.raises(ValueError,match="Missing"):
        regression.replay(row,current,files,True,None,"attempt")
