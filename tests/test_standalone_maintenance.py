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
