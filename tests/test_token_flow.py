"""Smaller agent payloads must not relax any scope or discovery check."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from app.workflow.engine import packet_tokens
from standalone.hub import factory, navigation, scope


def test_edits_match_complete_files():
    p = "A.php"
    files = {p: (b"foo(1);\nkeep();\nx = 1;\n", 420)}
    one = dict(regions={p: [1, 1]}, paths=[p], replacements={p: {"1": "bar(2);\n"}})
    two = dict(regions={p: [3, 3]}, paths=[p])
    tasks = {"one": one, "two": two}
    first = scope.expand(files, one, {}, {p: {"1": "bar(2);\n"}})
    assert first == {p: "bar(2);\nkeep();\nx = 1;\n"}
    scope.submit(files, tasks, one, {}, first)
    second = scope.expand(files, two, first, {p: {"3": "x = 2;\n"}})
    assert second == {p: "bar(2);\nkeep();\nx = 2;\n"}
    scope.submit(files, tasks, two, first, second)


def test_edits_with_changed_line_counts_and_new_file():
    p = "a.txt"
    files = {p: (b"1\n2\n3\n4\n5\n", 420)}
    task = dict(regions={p: [[1, 2], [4, 4]], "new.txt": [1, 0]}, paths=[p, "new.txt"])
    result = scope.expand(files, task, {}, {p: {"1": "one\n", "4": "four\nmore\n"}, "new.txt": {"1": "hi\n"}})
    assert result == {p: "one\n3\nfour\nmore\n5\n", "new.txt": "hi\n"}


@pytest.mark.parametrize("edits", [
    {}, {"A.php": {}}, {"A.php": {"2": "keep(9);\n"}}, {"A.php": {"1": 5}}, {"A.php": "text"},
    {"A.php": {"1": "x\n"}, "B.php": {"1": "x\n"}},
])
def test_edits_outside_scope(edits):
    task = dict(regions={"A.php": [1, 1]}, paths=["A.php"])
    with pytest.raises(ValueError):
        scope.expand({"A.php": (b"foo(1);\nkeep();\n", 420)}, task, {}, edits)


def test_edits_still_face_region_checks():
    files = {"A.php": (b"foo(1);\nkeep();\n", 420)}
    task = dict(regions={"A.php": [1, 1]}, paths=["A.php"])
    for text in ("foo(2);\n", "foo(1);", "if (x) {\n"):
        full = scope.expand(files, task, {}, {"A.php": {"1": text}})
        with pytest.raises(ValueError):
            scope.submit(files, {"t": task}, task, {}, full)


def test_submit_needs_one_format():
    t = dict(state="working", until=time.time()+60, lease="L", paths=["a"], regions={"a": [1, 1]})
    for data in (dict(lease="L"), dict(lease="L", files={}, edits={})):
        with pytest.raises(ValueError, match="either edits or files"):
            factory.submit_candidate(dict(tasks={"T": t}), "T", data, {})


def test_groups_never_hide_callers():
    text = {
        "app/Models/User.php": "<?php",
        "app/Services/OrderService.php": "<?php\nuse App\\Models\\User;",
        "app/Services/Caller.php": "<?php\nuse App\\Services\\OrderService;",
        "app/Services/Far.php": "<?php\nuse App\\Services\\Caller;",
        "app/Services/ReportService.php": "<?php\nuse App\\Models\\User;",
        "app/Services/StockService.php": "<?php\nuse App\\Models\\User;",
    }
    files = {p: (s.encode(), 420) for p, s in text.items()}
    root = "app/Services/OrderService.php"
    graph = navigation.related(files)
    callers = navigation.dependents([root], graph)
    assert callers == {"app/Services/Caller.php", "app/Services/Far.php"}
    indirect = navigation.affected(files, [root], classify=True, graph=graph)[1]
    group = {"app/Services/**": "unrelated: separate module"}
    with pytest.raises(ValueError, match="individually: app/Services/Far.php"):
        factory.grouped(group, indirect, callers)
    result = factory.grouped({**group, "app/Services/Far.php": "impact: reads the limit"}, indirect, callers)
    assert result == {"app/Services/Far.php": "impact: reads the limit",
                      "app/Services/ReportService.php": "unrelated: separate module",
                      "app/Services/StockService.php": "unrelated: separate module"}
    for bad in ({"app/**": "unrelated: everything else"}, {"/**": "unrelated: everything else"},
                {"app/Services/**": "impact: everything else"}, {"app/Nothing/**": "unrelated: empty folder"}):
        with pytest.raises(ValueError):
            factory.grouped(bad, indirect, set())


def test_flow_through_cli(tmp_path):
    """Discovery, plan, claim and submit on a long file, then a short status."""
    root = tmp_path/"app"
    root.mkdir()
    source = "def add(x,y): return x-y\n" + "".join(f"legacy_{i} = {i}\n" for i in range(3000))
    (root/"calc.py").write_text(source)
    env = dict(os.environ, HOME=str(tmp_path), PYTHONPATH=str(Path.cwd()))

    def cli(*args, body=None):
        proc = subprocess.run([sys.executable, "standalone/run.py", "--root", str(root), *args],
                              input=json.dumps(body) if body else None, capture_output=True, text=True, env=env)
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)

    blocks = Path("skills/dev/references/isolation.md").read_text().split("~~~json\n")[1:]
    context, plan, submit = (json.loads(b.split("~~~")[0].replace("REPLACE_WITH_LOCAL_ID", "a"*64)) for b in blocks)
    rows = [context["facts"][1], plan["invariants"]["AC-2"]]
    for row in rows:
        row["quote"] = "legacy_0 = 0"
    run = cli("--compact", "start", "guided", "fix add")
    rid = run["id"]
    for action, data in (("context", context), ("plan", plan)):
        run = cli("--compact", "submit", rid, body=dict(version=run["version"], action=action, summary=action, data=data))
    # Approval needs a terminal and Docker. Grant it in the fixture database only.
    import sqlite3
    with sqlite3.connect(tmp_path/".devagent/data/workflow.db") as db:
        r = json.loads(db.execute("SELECT body FROM runs WHERE id=?", (rid,)).fetchone()[0])
        r.update(approval=r["package"], state="active", index=1)
        db.execute("UPDATE runs SET body=? WHERE id=?", (json.dumps(r), rid))
    run = cli("--compact", "submit", rid, body=dict(version=run["version"], action="claim", summary="claim", task="A"))
    submit["lease"] = run["lease"]
    body = dict(version=run["version"], action="submit", summary="fix", task="A", data=submit)
    assert packet_tokens(body) < 400
    run = cli("--compact", "submit", rid, body=body)
    assert run["step"] == "verify"
    changed = json.loads((Path(run["reports"])/"proposal.json").read_text())["calc.py"]
    assert changed == source.replace("x-y", "x+y")
    short, full = cli("--compact", "status", rid), cli("status", rid)
    assert short["changed"] == ["calc.py"] and short["next"] == "check candidate before QA"
    assert "lease" not in json.dumps(short)
    assert packet_tokens(short) < 400 < 20000 < packet_tokens(full)
    print("TOKENS", packet_tokens(body), packet_tokens(short), packet_tokens(full))
