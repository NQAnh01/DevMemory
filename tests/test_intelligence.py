import json
import sqlite3
from argparse import Namespace
from copy import deepcopy

import pytest

from integrations.standalone.hub import brief, factory, intelligence, navigation, recovery, regression
from integrations.standalone.hub.snapshot import snapshot


def member(key):
    r=dict(id=key,title="orders",baseline=key,decisions={},gate1="locked",
           recovery=dict(members={"one":"a","two":"b"}),state="active",plan_version=2,
           plan=dict(kind="FUNC-ONLY",contracts='{"version":1,"route":"orders"}',
                     ac={"AC-1":dict(given="7 units",when="reserve",then="PASS",coverage=["normal"])}))
    r["package"]=factory.package(r)
    return r


@pytest.mark.parametrize("field,value",[("given","no units"),("when","cancel"),("then","FAIL"),
                                         ("coverage",["retry"]),("when"," ")])
def test_pair_rejects_semantic_drift(field,value):
    a,b=member("a"),member("b")
    b["plan"]["ac"]["AC-1"][field]=value
    b["package"]=factory.package(b)
    with pytest.raises(ValueError,match="mismatch"):
        recovery.validate_pair(a,b)


def test_pair_explicit_cross_adapter_contract():
    a,b=member("a"),member("b")
    for r,kind in [(a,"phpunit"),(b,"vue")]:
        r["plan"]["shared_business"]=deepcopy(r["plan"]["ac"])
        r["plan"]["ac"]["AC-1"].update(given=kind,when=kind,then="ready" if kind=="vue" else "PASS")
        r["plan"]["suites"]=[dict(kind="UI-CHANGE" if kind=="vue" else "FUNC-ONLY",cases=[dict(ac="AC-1",action=kind)])]
        r["package"]=factory.package(r)
    for r in (a,b):
        r["plan"]["shared_business"]["AC-1"].update(
            phpunit=deepcopy(a["plan"]["ac"]["AC-1"]),vue=deepcopy(b["plan"]["ac"]["AC-1"]))
        r["package"]=factory.package(r)
    recovery.validate_pair(a,b)
    other=deepcopy(b)
    other["plan"]["ac"]["AC-1"]["then"]="cancelled"
    other["package"]=factory.package(other)
    with pytest.raises(ValueError,match="observation mismatch"):
        recovery.validate_pair(a,other)
    b["plan"]["shared_business"]["AC-1"]["when"]="cancel"
    b["package"]=factory.package(b)
    with pytest.raises(ValueError,match="business contract mismatch"):
        recovery.validate_pair(a,b)


def test_incremental_graph(tmp_path,monkeypatch):
    for name,src in {"app/Controller.php":"<?php\nuse App\\Inventory;",
                     "app/Inventory.php":"<?php class Inventory { function reserve() {} }",
                     "routes/api.php":"<?php\nuse App\\Controller;\nRoute::post('/orders',[]);",
                     "resources/js/order.js":"api.post('/api/orders');",
                     "Panel.vue":"import order from '@/order'",
                     ".env":"DO_NOT_STORE"}.items():
        p=tmp_path/name
        p.parent.mkdir(exist_ok=True,parents=True)
        p.write_text(src)
    db=sqlite3.connect(":memory:")
    reads=[]
    original=navigation.describe
    def trace(name,files):
        reads.append(name)
        return original(name,files)
    monkeypatch.setattr(navigation,"describe",trace)
    def refresh(project="a"):
        return intelligence.index(db,project,snapshot(tmp_path)[1])
    records,graph=refresh()
    assert len(reads)==5 and "reserve" in records["app/Inventory.php"]["symbols"]
    assert navigation.affected(records,["Panel.vue"],graph=graph)[0]==set(records)
    reads.clear()
    assert refresh()[1]==graph and not reads
    (tmp_path/"routes/api.php").write_text("<?php\nRoute::post('/new',[]);")
    assert "resources/js/order.js" in refresh()[1][1] and reads==["routes/api.php"]
    (tmp_path/"routes/api.php").unlink()
    reads.clear()
    assert "routes/api.php" not in refresh()[0] and not reads
    refresh("b")
    assert len(reads)==4
    assert all("DO_NOT_STORE" not in row and "/api/orders" not in row for row in db.iterdump())


def test_failure_annotation_expiry_and_isolation(monkeypatch):
    db=sqlite3.connect(":memory:")
    row=dict(case="TC-1",state="repaired",evidence="a")
    args=Namespace(case="TC-1",cause="Incorrect handling of retries",prevent="Keep retry regression")
    def lookup(project="p",item=row,write=None):
        return intelligence.learning(db,project,dict(id="r"),[dict(item)],write)[0]
    with pytest.raises(ValueError):
        lookup(item=dict(row,state="failed"),write=args)
    assert lookup(write=args)["cause"]==args.cause
    with pytest.raises(ValueError):
        lookup(write=args)
    assert "cause" not in lookup("other") and "cause" not in lookup(item=dict(row,evidence="b"))
    monkeypatch.setattr(intelligence.time,"time",lambda:10**11)
    assert lookup()["expired"] and "cause" not in lookup()


def test_merge_and_budget(tmp_path):
    root=tmp_path/"web"
    root.mkdir()
    (root/"stock.php").write_text("reserve();\n"*25)
    state=tmp_path/".devagent"
    (state/"data").mkdir(parents=True)
    e=factory.Factory(state,root)
    project=recovery.identity(root)
    run=e.apply(project,"local-agent","start",summary="stock",data={"mode":"dev"})["id"]
    args=Namespace(run=run,path=None,line=None,profile="balanced",page=1,find="reserve",since=None)
    first=brief.build(e,project,args)
    assert first["matches"]==25 and first["excerpts"][0]["hits"]==list(range(1,7))
    args.since=first["cursor"]
    assert brief.build(e,project,args)["unchanged"]
    args.full=True
    assert "unchanged" not in brief.build(e,project,args)
    body=dict(decisions={"D":"preserve"},excerpts=[dict(text="long "*3000)])
    brief.budget(body,"eco","execute")
    assert body["decisions"]["D"]=="preserve" and body["excerpts"][0]["truncated"]


def test_stale_dependency_disables_decision_and_contract(tmp_path,monkeypatch):
    db=sqlite3.connect(":memory:")
    regression.init(db)
    (tmp_path/"a.py").write_text("import b\n")
    (tmp_path/"b.py").write_text("value=1\n")
    expected,_=snapshot(tmp_path)
    r=dict(id="r",title="orders",context=dict(roots=["a.py"],facts=[]),changes={},
           decisions={"D":dict(topic="size",answer="7",source=dict(file="a.py"))},
           plan=dict(inputs=["a.py"],contracts="orders"),cases=[])
    monkeypatch.setattr(regression,"registered",lambda *_:[r])
    monkeypatch.setattr(regression,"verified",lambda _:expected)
    monkeypatch.setattr(intelligence,"failures",lambda *_:[])
    def get():
        current,files=snapshot(tmp_path)
        _,graph=intelligence.index(db,"p",files)
        return regression.memory(db,"p",current,Namespace(path="b.py",feature=None),
                                 files=files,graph=graph)["features"][0]
    assert get()["decisions"]["D"]==["size","7"]
    (tmp_path/"b.py").write_text("value=2\n")
    assert get()["stale"] and not get()["decisions"] and get()["contracts"] is None
    (tmp_path/"b.py").unlink()
    current,files=snapshot(tmp_path)
    _,graph=intelligence.index(db,"p",files)
    assert regression.memory(db,"p",current,Namespace(path="a.py",feature=None),
                             files=files,graph=graph)["features"][0]["dependency_drift"]


@pytest.mark.parametrize("contracts",['{"id":1,"id":2}',"{}",'{"id":'])
def test_ambiguous_contract(contracts):
    a,b=member("a"),member("b")
    for r in (a,b):
        r["plan"]["contracts"]=contracts
        r["package"]=factory.package(r)
    with pytest.raises(ValueError):
        recovery.validate_pair(a,b)
