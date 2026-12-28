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
