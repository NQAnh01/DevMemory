import pytest

from integrations.standalone.hub import maintenance as m


@pytest.mark.parametrize("name,old,new,kind",[
    ("a.py","x=1","x=2 # test","comments"),
    ("a.php","return 1;","return 2; // text","comments"),
    ("a.php","function x($a) {}","function x($a,$b) {}","signature"),
    ("a.php","return 1;","return response()->json($value);","contract"),
    ("a.php","dispatch($a);","dispatch($b);","effects"),
    ("a.php","return $a;","return $a ?? $b;","fallback"),
    ("a.php","$x = false;","$x = true;","values"),
    ("a.php","run();","DB::commit();","database"),
    ("a.php","run();","class FooService {}","architecture"),
    ("a.php","run();","DB::table('x');","access"),
    ("a.vue","<p>old</p>","<p>new</p>","ui"),
    ("composer.lock","{}",'{"version":1}',"dependencies"),
])
def test_risk_is_not_a_generic_file_grant(name,old,new,kind):
    files={name:(old.encode(),420)}
    with pytest.raises(ValueError):
        m.inspect(files,{name:new},{})
    permissions={name:{kind:"Approved synthetic requirement"}}
    result=m.inspect(files,{name:new},permissions)
    assert kind in result[name]["signals"]


def test_migration_class_header():
    path="database/migrations/001_create_orders.php"
    header="/** quantity - Number of units ordered. */"
    text="<?php\n"+header+"\nreturn new class extends Migration {\n$table->integer('quantity');\n};"
    m.inspect({},{path:text},{})
    for invalid in (text.replace(header,""),text+" // extra",text.replace("quantity -","other -"),
                    text.replace("units","units"+chr(233)),text.replace("return new class","run(); class")):
        with pytest.raises(ValueError):
            m.inspect({},{path:invalid},{})
    with pytest.raises(ValueError,match="immutable"):
        m.validate({path:(text.encode(),420)},[path],{})


def test_strings_and_permissions():
    assert not m.comments("a.php",'$link="https://example.invalid/#x";')
    assert not m.comments("a.py",'x=4//2')
    for rules in ({"other":{}},{"a":{"all":"Allow any edits"}},{"a":{"comments":"short"}}):
        with pytest.raises(ValueError):
            m.validate({},["a"],rules)


def test_report_cannot_claim_unrun_regression():
    r=dict(id="run",baseline="base",changes={"a":"b"},tasks={"A":{"paths":["a"]}},
           cases=[dict(id="TC-1",ac="AC-1",category="regression")])
    report=m.report(r,{}, {})
    assert "baseline NOT RUN candidate NOT RUN" in report and "PASS" not in report


def test_unapproved_imports_and_new_effects():
    with pytest.raises(ValueError,match="imports"):
        m.inspect({"a.py":(b"import a\nimport b\n",420)},{"a.py":"import b\nimport a\n"},{})
    with pytest.raises(ValueError,match="effects"):
        m.inspect({},{"New.php":"<?php dispatch($job);"},{})
    with pytest.raises(ValueError,match="comments"):
        m.inspect({},{"New.php":"<?php // new\n"},{})


def test_manifest_exception_does_not_authorize_value_changes():
    with pytest.raises(ValueError,match="values"):
        m.inspect({"composer.lock":(b"{}",420)},{"composer.lock":"[]"},
                  {"composer.lock":{"dependencies":"Update one approved dependency"}})


@pytest.mark.parametrize("path,old,new,kind",[
    ("Order.php",'return ["ok" => $x];','return ["no" => $x];',"contract"),
    ("Order.php","return $n === 1;","return $n == 1;","values"),
    ("Order.php","return $n !== 1;","return $n != 1;","values"),
    ("Order.php","return $n;","return empty($n);","values"),
    ("Order.vue",'const title = "Approve";','const title = "Decline";',"ui"),
    ("Order.vue","const enabled = canBuy;","const enabled = canSell;","ui"),
    ("Order.js","return item;","return item || defaultItem;","fallback"),
    ("Order.js","run();","require('external');","imports"),
    ("Order.php","run();","class SalesHelper {}","architecture"),
    ("Order.php","run();","DB::statement('DROP INDEX idx');","database"),
    ("bun.lock","old","new","Dependency"),
])
def test_maintenance_regressions(path,old,new,kind):
    with pytest.raises(ValueError,match=kind):
        m.inspect({path:(old.encode(),420)},{path:new},{})


@pytest.mark.parametrize("path,statement",[
    ("app/AnythingTest.php","dispatch($job);"),
    ("app/Order.php","Order::create($values);"),
    ("app/Order.php","$item->decrement('stock');"),
    ("app/Order.php","$order->save();"),
    ("app/Order.php","Order::where('id',$id)->delete();"),
    ("tests/OrderTest.php","dispatch($job);"),
])
def test_new_production_effects(path,statement):
    with pytest.raises(ValueError,match="effects"):
        m.inspect({},{path:"<?php\n"+statement},{})


def test_behavior_grant_pins_each_region():
    from integrations.standalone.hub import scope
    files={"A.php":(b"dispatch($a);\nkeep();\ndispatch($b);\n",420)}
    regions={"A.php":[[1,1],[3,3]]}
    permission={"A.php":{"effects":"Only change the approved jobs"}}
    edits={"A.php":{"1":"dispatch($c);\n"}}
    with pytest.raises(ValueError,match="exact approved"):
        m.authorize(files,regions,edits,permission)
    edits["A.php"]["3"]="dispatch($d);\n"
    m.authorize(files,regions,edits,permission)
    with pytest.raises(ValueError,match="Different from approved"):
        scope.check(files,regions,{"A.php":"dispatch($c);\nkeep();\ndispatch($e);\n"},edits)


def test_local_style_and_reuse():
    files={"Order.php":(b"function getOrder() {return Order::query();}",420)}
    profile=m.conventions(files,files)
    assert profile==dict(access="eloquent",helpers=["getOrder"])
    with pytest.raises(ValueError,match="access"):
        m.inspect(files,{"New.php":"<?php DB::table('orders');"},{},profile=profile)
    assert m.conventions({},[])["access"]=="unknown"


def test_report_discloses_blind_spots():
    r=dict(id="r",baseline="b",changes={},tasks={},cases=[])
    report=m.report(r,{}, {})
    for label in ("NOT VERIFIED","Excluded","Rejected attempts","dynamic callers","Local conventions"):
        assert label in report


@pytest.mark.parametrize("field",["unsignedInteger","unsignedSmallInteger","string","dateTimeTz"])
def test_field_explanation_required(field):
    path="database/migrations/create_orders.php"
    src='<?php\n/** abc */\nreturn new class extends Migration {\n$table->'+field+'("quantity");\n};'
    with pytest.raises(ValueError,match="quantity"):
        m.inspect({},{path:src},{})
    m.inspect({},{path:src.replace("abc","quantity - Stock on hand.")},{})


@pytest.fixture
def discovery310():
    from pathlib import Path
    import json
    from integrations.standalone.hub import factory as f
    guide=Path(__file__).parents[1]/"skills/dev/references/isolation.md"
    context,plan,submission=[json.loads(x.split("~~~")[0]) for x in guide.read_text().split("~~~json")[1:]]
    plan["image"]="sha256:"+"a"*64
    files={"calc.py":(b"def add(x,y): return x-y\nlegacy = 42\n",420)}
    r=dict(id="run",title="test",version=1,baseline="B",frontier={},decisions={},index=0,
           cases=[],changes={},state="active",tasks={})
    return f,context,plan,submission,files,r


@pytest.mark.parametrize("rule",["R01","R02","R03","R04","R05","R06","R17","R19","R22","R28"])
def test_discovery_controls(discovery310,rule):
    f,context,plan,submission,files,r=discovery310
    assert rule in m.registry()
    if rule=="R01":
        with pytest.raises(ValueError,match="Gate 1"):
            f.prepare(r,plan,files)
    elif rule=="R02":
        files["AGENTS.md"]=(b"Preserve legacy\n",420)
        with pytest.raises(ValueError,match="rule evidence"):
            f.close_discovery(r,context,files)
    elif rule=="R03":
        with pytest.raises(ValueError,match="Unresolved"):
            f.close_discovery(r,dict(context,unknowns=["Unresolved flow"]),files)
    elif rule=="R04":
        r["frontier"]={"Q1":{},"Q2":{}}
        with pytest.raises(ValueError,match="together"):
            f.transition(r,"decision","",{"Q1":"yes"},files,0)
    elif rule=="R05":
        q=dict(id="Q1",question="Keep existing?",topic="flow",source=context["facts"][0],
               options=["yes","no"],recommendation="yes",depends=[])
        r["decisions"]["Q1"]=dict(q,answer="yes")
        with pytest.raises(ValueError,match="Repeated"):
            f.transition(r,"frontier","",dict(questions=[dict(q,id="Q2",topic="FLOW",depends=["Q1"])]),files,0)
    elif rule=="R28":
        for i in range(2):
            path=f"consumer{i}.py"
            files[path]=(b"import calc\n",420)
            fact=dict(file=path,line=1,quote="import calc",finding="direct import")
            context["citations"]["legacy"].append(len(context["facts"]))
            context["facts"].append(fact)
            plan["inputs"].append(path)
            ac="AC-"+str(i+2)
            plan["invariants"][ac]=fact
            if i:
                plan["ac"][ac]=dict(plan["ac"]["AC-2"],given="[4,5]",when="add",then="9")
                plan["tasks"][0]["criteria"].append(ac)
        f.close_discovery(r,context,files)
        with pytest.raises(ValueError,match="R28"):
            f.prepare(r,plan,files)
    else:
        f.close_discovery(r,context,files)
        f.prepare(r,plan,files)
        task=r["tasks"]["A"]
        if rule=="R06":
            r["plan"]["intent"]="different"
            with pytest.raises(ValueError,match="pending approval"):
                f.transition(r,"approve","",{},files,0)
        elif rule=="R22":
            r.update(index=2,approval=r["package"],state="active",candidate=f.digest([r["package"],{}]),suite=f.digest([]))
            with pytest.raises(ValueError,match="Independent QA"):
                f.transition(r,"submit","A",submission,files,0)
        else:
            if rule=="R17":
                task["locked_cases"]=f.validate_cases(r,task,submission)
                submission["cases"][0]["id"]="TC-replaced"
            else:
                submission["cases"][0]["expected"]="incorrect"
            with pytest.raises(ValueError,match="locked tests|changed expected"):
                f.validate_cases(r,task,submission)


@pytest.mark.parametrize("rule,path,old,new,reason",[
    ("R07","a.php","x\ny\n","b\nz\n","Outside"),
    ("R09","a.php","x\ny\nz\n","b\ny\na\n","R09"),
    ("R10","a.php","x\ny\n","b\nc\n","R10"),
    ("R11","a.php","x = 1;\n","x=1;\n","format"),
    ("R27","a.php","x\ny\nz\n","b\ny\na\n","R09"),
])
def test_minimal_rules(rule,path,old,new,reason):
    from integrations.standalone.hub.snapshot import candidate
    assert rule in m.registry()
    with pytest.raises(ValueError,match=reason):
        candidate({path:(old.encode(),420)},{path:[1,1 if rule=="R07" else len(old.splitlines())]},{path:new})


@pytest.mark.parametrize("rule,path,old,new",[
    ("R12","a.php","x(); // keep","x();"),
    ("R13","a.py","","import external"),
    ("R14","a.php","class A {}","class A extends B {}"),
    ("R24","a.php","Order::query();","DB::select('select id from t');"),
    ("R25","a.php","DB::table('x');","Order::query();"),
    ("R26","a.php","function runTask() {}","function runTask() {}\nfunction sharedHelper() {}"),
    ("R29","a.js","const save = x => x","const save = y => y"),
    ("R30","a.php","return $response;","return $response->setStatusCode(201);"),
    ("R31","a.php","$tries = 2;","$tries = 3;"),
    ("R32","a.php","f();","f(); /* explanation */"),
    ("R34","a.php","function getStock() {}","function getStock() {}\nfunction set_stock() {}"),
    ("R35","a.php","class A {}","class A implements I {}"),
    ("R36","a.vue","<style>.a{color:red}</style>","<style>.a{color:blue}</style>"),
])
def test_rule_signals(rule,path,old,new):
    files={path:(old.encode(),420)} if old else {}
    with pytest.raises(ValueError,match=rule):
        m.inspect(files,{path:new},{},profile={"helpers":["sharedHelper"],"access":"unknown"})


@pytest.mark.parametrize("rule",["R08","R15","R16","R18","R20","R21","R23","R33"])
def test_boundary_rules(rule,tmp_path):
    import argparse
    from integrations.standalone.hub import factory as f, local, consent
    from integrations.standalone.hub.snapshot import snapshot
    assert rule in m.registry()
    if rule=="R08":
        with pytest.raises(ValueError,match="R08"):
            m.protect({"AC-1":dict(file="x",line=1,quote="legacy")},
                      {"x":(b"legacy\nkeep\nlegacy\n",420)},{"x":(b"change\nkeep\nlegacy\n",420)})
    elif rule=="R15":
        parser=argparse.ArgumentParser()
        local.register(parser.add_subparsers())
        for command in ("commit","push","commit-tree","send-pack","merge"):
            with pytest.raises(SystemExit):
                parser.parse_args(["local",command])
    elif rule=="R16":
        (tmp_path/"x.php").write_text("old")
        _,files=snapshot(tmp_path)
        (tmp_path/"x.php").write_text("user change")
        with pytest.raises(ValueError,match="drift"):
            files["x.php"]
    elif rule=="R18":
        with pytest.raises(ValueError,match="R18"):
            f.verify_results(dict(cases=[{"id":"TC-1"}],qa=dict(stdout="",exit=0,verdict="PASS")))
    elif rule=="R20":
        with pytest.raises(ValueError,match="permission"):
            f.check_role(dict(state="active",index=0),"analyst")
    elif rule=="R21":
        for paid in (dict(free="yes",input=0,output=0),dict(free=True,input=None,output=0)):
            with pytest.raises(ValueError,match="zero-cost"):
                consent({},"id",paid,"backend","T","sample")
    elif rule=="R23":
        files={"orders/A.php":(b"Stock::query();",420),"other/B.php":(b"DB::table('x');",420)}
        profile=m.plan_profile(files,files,["orders/New.php"])
        assert profile["access"]=="mixed"
        with pytest.raises(ValueError,match="R24"):
            m.inspect(files,{"orders/New.php":"DB::table('x');"},{},profile=profile)
    elif rule=="R33":
        with pytest.raises(ValueError,match="field"):
            m.inspect({},{"database/migrations/create.php":'/** empty */\nclass M { $table->string("qty"); }'},{})


def test_rule_registry_and_version(discovery310):
    f,context,plan,_,files,r=discovery310
    assert set(m.registry())=={f"R{i:02}" for i in range(1,37)}
    f.close_discovery(r,context,files)
    f.prepare(r,plan,files)
    assert f.current_rules(r["plan"])
    assert "R36" in f.documents(dict(r,notes={},execution="managed"),files)["RULE_AUDIT.md"]
    r["plan"]["rule_set"]="stale"
    assert not f.current_rules(r["plan"]) and f.package(r)!=r["package"]


def test_implicit_migration_fields_and_architecture():
    path="database/migrations/setup.php"
    body="class M extends Migration { $table->id(); $table->timestamps(); }"
    with pytest.raises(ValueError,match="Missing field"):
        m.inspect({},{path:"/** empty */\n"+body},{})
    m.inspect({},{path:"/** id - Item number\ncreated_at - Creation time\nupdated_at - Update time */\n"+body},{})
    with pytest.raises(ValueError,match="R14"):
        m.inspect({},{"tests/FooTest.php":"class FooTest extends Unsafe {}; "},{},["tests/FooTest.php"])


def test_method_style_takes_precedence():
    path="orders/Stock.php"
    body="function place(){\nOrder::query();\n}\nfunction read(){\nDB::table('orders');\n}"
    files={path:(body.encode(),420)}
    assert m.conventions(files,files)["access"]=="mixed"
    row=m.inspect(files,{path:body.replace("::query","::find")},{path:{"access":"Approved exact data lookup"}})
    assert row[path]["metrics"]["local_access"]=="eloquent"


def test_rule_upgrade_is_explicit_and_invalidates_grants(discovery310,monkeypatch):
    f,context,plan,_,files,r=discovery310
    f.close_discovery(r,context,files)
    f.prepare(r,plan,files)
    payload={"upgrade_rules":m.VERSION}
    with pytest.raises(ValueError,match="legacy plan"):
        f.transition(r,"reopen","",payload,files,0)
    r["plan"]["rule_set"]="previous"
    r.update(conflicts=[],approval="old",sharing=True)
    with pytest.raises(ValueError,match="Manual terminal"):
        f.transition(r,"reopen","",payload,files,0)
    monkeypatch.setattr(f,"confirm",lambda row,action:None)
    f.transition(r,"reopen","",payload,files,0)
    assert r["context"]["roots"] and not r["sharing"] and not r.get("approval")
    assert not r.get("gate1") and not r.get("plan") and r["index"]==0
    with pytest.raises(ValueError,match="Gate 1"):
        f.prepare(r,plan,files)


def test_exact_edit_cannot_hide_spacing_churn():
    from integrations.standalone.hub.snapshot import candidate
    with pytest.raises(ValueError,match="R11"):
        candidate({"x.php":(b"$x=1;",420)},{"x.php":[1,1]},{"x.php":"$x = 2;"},{"x.php":{"1":"$x = 2;"}})
    with pytest.raises(ValueError,match="R27"):
        candidate({"x.php":(b"$x=1; $y=2;",420)},{"x.php":[1,1]},{"x.php":"$x=3; $y=4;"})
