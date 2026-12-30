import json
import os
import uuid
from argparse import Namespace
from pathlib import Path

import pytest

from app.workflow.engine import Engine
from integrations.standalone.hub import gateway, sandbox
from integrations.standalone.hub.snapshot import snapshot, candidate
from integrations.standalone.hub import maintenance
from integrations.standalone.hub.navigation import impact, menu


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "data").mkdir()
    (root / "calc.py").write_text("def add(x,y): return x-y\n")
    (root / "client.py").write_text("from calc import add\n")
    (root / "page.ts").write_text("import {x} from './data'\n")
    (root / "data.ts").write_text("export const x = 1\n")
    (root / ".env").write_text("dummy")
    (root / "checks.py").write_text("from calc import add\n")
    return root


def test_menu_and_graph(repo, tmp_path):
    e = Engine(tmp_path)
    assert "/dev analyze" in menu(e, "p", repo, "main")
    r = e.apply("p", "local-agent", "start", summary="test")
    (repo / "dirty").touch()
    panel = menu(e, "p", repo, "main")
    assert "/dev-status " + r["id"] in panel and "/dev resume " not in panel and "→ /dev-review" in panel
    assert impact(repo, "calc.py")["dependents"] == ["checks.py", "client.py"]
    assert impact(repo, "page.ts")["imports"] == ["data.ts"]
    assert not list((tmp_path / "data").glob("hub.db"))


def test_patch_scope(repo):
    _, files = snapshot(repo)
    assert ".env" not in files
    for bad in ("../escape", ".git/config", ".env", "checks.py"):
        with pytest.raises(ValueError):
            candidate(files, {"calc.py": [1, 1]}, {bad: "text\n"})
    assert candidate(files, {"new.py": [1, 0]}, {"new.py": "pass\n"})["new.py"][0] == b"pass\n"


@pytest.mark.skipif(not os.getenv("DEVAGENT_QA_IMAGE"), reason="Local QA image required")
@pytest.mark.parametrize("mode", ["dev", "quick"])
def test_real_container(repo, mode):
    image = os.environ["DEVAGENT_QA_IMAGE"]
    _, files = snapshot(repo)
    for change, expected in (("x*y", "6"), ("x+y", "5")):
        result = candidate(files, {"calc.py": [1, 1]}, {"calc.py": f"def add(x,y): return {change}\n"})
        request = dict(nonce=uuid.uuid4().hex, cases=[dict(id="TC-1", action="add", input="[2,3]")])
        record = {}
        output = sandbox.isolated(image, {"calc.py": result["calc.py"]}, request, record)
        assert output["results"][0]["actual"] == expected and record["exit"] == 0
        assert "exec denied" in output["results"][0]["log"]
        assert "x-y" in (repo / "calc.py").read_text()


def test_exchange(tmp_path):
    from integrations.standalone.hub.exchange import exchange, usage

    (tmp_path / "data").mkdir()
    engine = Engine(tmp_path)
    r = engine.apply("p", "local-agent", "start", summary="test")
    file = tmp_path / "usage.json"
    file.write_text(
        json.dumps(
            [
                dict(
                    run=r["id"],
                    event="one",
                    phase="explore",
                    input_tokens=23,
                    output_tokens=5,
                )
            ]
        )
    )
    args = Namespace(command="import-usage", run=r["id"], file=file)
    assert exchange(engine, "p", args)["imported"] == 1
    assert exchange(engine, "p", args)["imported"] == 0
    assert usage(engine, "p", r["id"])[0]["input"] == 23
    args = Namespace(
        command="notes",
        action="add",
        note="Testing notes",
        directory=tmp_path / "shared",
    )
    exchange(engine, "p", args)
    args.action = "sync"
    assert exchange(engine, "p", args)["exported"] == 1
    assert exchange(engine, "q", args)["total"] == 1
    assert exchange(engine, "q", args)["exported"] == 0
    args.action = "list"
    assert exchange(engine, "q", args)[0]["note"] == "Testing notes"
    args.action = "add"
    args.note = "password=bad"
    with pytest.raises(ValueError):
        exchange(engine, "q", args)


def test_quota_headers():
    assert gateway.remaining(
        {"x-ratelimit-remaining-requests": "7", "x-ratelimit-remaining-tokens": "256"}
    ) == (7, 256)
    assert gateway.remaining({}) == (None, None)


def test_native_lease():
    from integrations.standalone.hub.factory import submit_candidate
    task = dict(state="working", until=10**12, lease="real")
    with pytest.raises(ValueError, match="lease"):
        submit_candidate({"tasks": {"T": task}}, "T", {"lease": "wrong"}, {})


@pytest.mark.parametrize("kind", ["symlink", "hardlink", "fifo"])
def test_special_file(repo, kind):
    path = repo / "trap"
    if kind == "symlink":
        path.symlink_to(repo / "calc.py")
    elif kind == "hardlink":
        path.hardlink_to(repo / "calc.py")
    else:
        os.mkfifo(path)
    with pytest.raises(ValueError, match="Unsafe"):
        snapshot(repo)


def test_baseline_and_regions(repo):
    path = repo / "calc.py"
    path.write_bytes(b"one\r\ntwo\r\n")
    base, files = snapshot(repo)
    for text in ("one\nnew\n", "new\r\ntwo\r\n", "one\r\n", "one\r\nt wo\r\n"):
        with pytest.raises(ValueError):
            candidate(files, {"calc.py": [2, 2]}, {"calc.py": text})
    path.chmod(0o700)
    assert base != snapshot(repo)[0]
    path.rename(repo / "other.py")
    assert "calc.py" not in snapshot(repo)[0]


def test_php_and_vue(repo):
    (repo / "app").mkdir()
    (repo / "app/Store.php").write_text("<?php")
    (repo / "api.php").write_text("<?php\nuse App\\Store;")
    (repo / "src").mkdir()
    (repo / "src/client.ts").write_text("export default 1")
    (repo / "page.vue").write_text("import x from '@/client'")
    assert impact(repo, "app/Store.php")["dependents"] == ["api.php"]
    assert impact(repo, "src/client.ts")["dependents"] == ["page.vue"]


@pytest.mark.parametrize("fault", ["empty", "missing", "skip", "stale", "retry",
                                   "leftovers", "flaky", "blank", "wrong"])
def test_reject_fake_pass(monkeypatch, fault):
    def broken(image, files, request, report):
        report.update(exit=0, stdout="")
        row = dict(id="TC-1", actual="yes", assertions=1, attempts=1, log="tested", status="PASS")
        data = dict(**request, results=[row], cleanup_log="count", leftovers=0)
        if fault == "empty":
            return json.loads("")
        if fault == "missing":
            data["results"] = []
        if fault == "skip":
            row["status"] = "SKIPPED"
        if fault == "stale":
            data["candidate"] = "old"
        if fault == "retry":
            row["attempts"] = 2
        if fault == "leftovers":
            data["leftovers"] = 1
        if fault == "flaky":
            row["flaky"] = True
        if fault == "blank":
            row["log"] = ""
        if fault == "wrong":
            row["actual"] = "no"
        stdout = json.dumps(data)
        report.update(container="a"*64, removed=True, stdout=stdout,
                      transport_hash=sandbox.digest(stdout.encode()))
        return data

    monkeypatch.setattr(sandbox, "isolated", broken)
    run = dict(plan=dict(image="local", kind="FUNC-ONLY", inputs=[]), candidate="current",
               cases=[dict(id="TC-1", input="x", action="do", expected="yes")])
    assert sandbox.verify(run, {})["verdict"] != "PASS"
    run["plan"]["kind"] = "UI-CHANGE"
    assert sandbox.verify(run, {})["verdict"] == "BLOCKED"


def test_legacy_and_quick(tmp_path, repo):
    from integrations.standalone.hub.factory import Factory
    old = Engine(tmp_path).apply("p", "a", "start", summary="old")
    engine = Factory(tmp_path, repo)
    assert engine.read("p", old["id"])["title"] == "old"
    with pytest.raises(ValueError, match="Legacy"):
        engine.apply("p", "a", "advance", old["id"], 1)
    r = engine.apply("p", "a", "start", summary="v3", data={"mode": "quick"})
    for action in ("claim", "submit", "approve", "qa", "resume", "advance"):
        with pytest.raises(ValueError):
            engine.apply("p", "a", action, r["id"], 1)
    (repo / "new").write_text("unrelated")
    with pytest.raises(ValueError, match="drift"):
        engine.apply("p", "a", "pause", r["id"], 1)


def test_local_index_and_history(tmp_path):
    import subprocess
    from integrations.standalone.hub.local import client, READS
    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "mine").write_text("local")
    git = client(root)
    git(["add", "--", "mine"])
    assert b"+local" in git(READS["staged"])
    assert git(["cat-file", "blob", ":mine"]) == b"local"
    for command in ("commit", "push", "commit-tree", "update-ref", "send-pack", "merge"):
        with pytest.raises(ValueError, match="Unsupported"):
            git([command])
    # Read history from the existing development repository, never create a commit.
    assert client(Path(__file__).resolve().parents[1])(READS["history"])


@pytest.mark.skipif(not os.getenv("DEVAGENT_UI_IMAGE"), reason="Local Playwright image required")
def test_ui_evidence():
    run = dict(plan=dict(image=os.environ["DEVAGENT_UI_IMAGE"], kind="UI-CHANGE",
                         inputs=["index.html"]), candidate="ui",
               cases=[dict(id="TC-1", input="h1", action="read heading", expected="Local/Local")])
    qa = sandbox.verify(run, {"index.html": (b"<h1>Local</h1>", 0o644)})
    assert qa["verdict"] == "PASS", (qa.get("reason"), qa.get("stderr"))
    assert set(qa["results"]["TC-1"]["screens"]) == {"1440x900", "390x844"}
    assert len(qa["artifacts"]) == 2 and qa["leftovers"] == 0


def test_explicit_stage_preserves_index(tmp_path, monkeypatch):
    import subprocess
    from integrations.standalone.hub import local
    from integrations.standalone.hub.snapshot import digest
    root = tmp_path / "local"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    git = local.client(root)
    (root / "mine").write_text("existing")
    git(["add", "--", "mine"])
    (root / "mine").write_text("dirty")
    manifest, _ = snapshot(root)
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(json.dumps(manifest))
    r = dict(factory=3, version=10, state="completed", review="APPROVED", title="new",
             id="r", changes={"new.py": "pass\n"}, baseline=digest(manifest),
             manifest=str(manifest_path), plan_version=2, plan={"kind": "FUNC-ONLY", "maintenance_version":maintenance.VERSION,"rule_set":maintenance.policy()}, decisions={})
    r["approval"] = r["package"] = local.package(r)
    r["candidate"] = digest([r["package"], r["changes"]])
    (root / "new.py").write_text("pass\n")
    (root / "new.py").chmod(0o644)
    args = Namespace(operation="stage", run="r", version=10)
    (tmp_path/"data").mkdir(exist_ok=True)
    engine = Namespace(read=lambda *a: r, folder=root, connect=Engine(tmp_path).connect)
    monkeypatch.setattr(local, "confirm", lambda state, op: None)
    with pytest.raises(ValueError, match="QA receipt"):
        local.execute(engine, "p", args)
    # Isolate index checks after exercising the missing-receipt guard.
    monkeypatch.setattr(local, "verify_receipt", lambda state: None)
    local.execute(engine, "p", args)
    assert git(["cat-file", "blob", ":mine"]) == b"existing"
    assert git(["cat-file", "blob", ":new.py"]) == b"pass\n"
    assert (root / "mine").read_text() == "dirty"
    with pytest.raises(ValueError, match="Existing index"):
        local.execute(engine, "p", args)


def test_conflict_and_lease_recovery(monkeypatch):
    from integrations.standalone.hub import factory
    monkeypatch.setattr(factory, "confirm", lambda *_: None)
    r = dict(state="active", tasks={"T": dict(lease="k", state="working", paths=["T"])}, index=1,
             approval="old", decisions={"D1": "keep", "D2": "conflict"}, conflicts=[],
             version=7, plan={"ac": {}}, package="old", cases=[], changes={})
    factory.transition(r, "release", "T", {}, {}, 1)
    assert "lease" not in r["tasks"]["T"]
    factory.transition(r, "reopen", "T", dict(reason="new caller discovered", evidence=dict(file="T",line=1,quote="new",finding="new caller"),
                                              decision="D2"), {"T":(b"new",420)}, 1)
    assert r["index"] == 0 and r["decisions"] == {"D1": "keep"} and "approval" not in r
