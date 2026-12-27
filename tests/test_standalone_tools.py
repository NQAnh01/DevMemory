import json
import os
import subprocess
from argparse import Namespace
from pathlib import Path

import pytest

from app.workflow.engine import Engine
from integrations.standalone.hub import Hub, gateway, sandbox
from integrations.standalone.hub.navigation import impact, menu


def git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "data").mkdir()
    git(root, "init", "-q")
    (root / "calc.py").write_text("def add(x,y): return x-y\n")
    (root / "client.py").write_text("from calc import add\n")
    (root / "page.ts").write_text("import {x} from './data'\n")
    (root / "data.ts").write_text("export const x = 1\n")
    (root / ".env").write_text("dummy")
    (root / "checks.py").write_text("""import os, pathlib
from calc import add
assert os.getuid()!=0
assert 'DEVAGENT_KEY' not in os.environ
assert not pathlib.Path('.env').exists()
assert not pathlib.Path('.git').exists()
assert not pathlib.Path('/var/run/docker.sock').exists()
assert set(os.listdir('/sys/class/net')) == {'lo'}
assert add(2,3)==5
print('Passed')
""")
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Unit",
        "-c",
        "user.email=a@example.org",
        "commit",
        "-qm",
        "base",
    )
    return root


def test_menu_and_graph(repo, tmp_path):
    e = Engine(tmp_path)
    assert "/dev-analyze" in menu(e, "p", repo, "main")
    r = e.apply("p", "local-agent", "start", summary="test")
    (repo / "dirty").touch()
    panel = menu(e, "p", repo, "main")
    assert "/dev-resume " + r["id"] in panel and "→ /dev-review" in panel
    assert impact(repo, "calc.py")["dependents"] == ["checks.py", "client.py"]
    assert impact(repo, "page.ts")["imports"] == ["data.ts"]
    assert not list((tmp_path / "data").glob("hub.db"))


def test_patch_scope(repo):
    _, files = sandbox.snapshot(repo)
    assert ".env" not in files
    for bad in ("../escape", ".git/config", ".env", "checks.py"):
        with pytest.raises(ValueError):
            sandbox.edits(json.dumps({"files": {bad: "text\n"}}), files, ["calc.py"])
    assert sandbox.edits('{"files":{"new.py":"pass\\n"}}', files, ["new.py"])[1] == [
        "new.py"
    ]


@pytest.mark.skipif(
    not os.getenv("DEVAGENT_DOCKER_TEST"),
    reason="Set DEVAGENT_DOCKER_TEST=1 to run isolated Docker integration",
)
@pytest.mark.parametrize("mode", ["dev", "quick"])
def test_real_container(tmp_path, repo, monkeypatch, mode):
    env = Hub(tmp_path, "p")
    engine = Engine(tmp_path)
    env.change(
        "save",
        dict(
            model=dict(
                name="fixture",
                model="local",
                base="http://127.0.0.1/v1",
                free=True,
                rpm=30,
            )
        ),
    )
    mid = next(iter(env.state()["models"]))
    env.change(
        "policy",
        dict(
            enabled=True,
            routes={
                r: [mid, mid if r == "developer" else ""]
                for r in ("analyst", "planner", "developer", "reviewer")
            },
        ),
    )
    answers = iter(
        [
            "Bug in add",
            *(['{"questions":[]}'] if mode == "dev" else []),
            '{"plan":"Fix addition","risk":"low"}',
            json.dumps(dict(files={"calc.py": "def add(x,y): return x*y\n"})),
            json.dumps(dict(files={"calc.py": "def add(x,y): return x+y\n"})),
            '{"accept":true}',
        ]
    )

    def stub(*args):
        return {"choices": [{"message": {"content": next(answers)}}]}

    monkeypatch.setattr(gateway, "request", stub)
    monkeypatch.setenv("DEVAGENT_KEY", "dummy")
    args = Namespace(
        command="run",
        mode=mode,
        goal="Fix addition",
        file=["calc.py"],
        role="developer",
        model="",
        difficulty="auto",
        free_only=True,
        image="python:3.12-slim",
        test=["python", "checks.py"],
        timeout=30,
    )
    result = sandbox.execute(tmp_path, engine, "p", repo, args)
    assert result["state"] == "completed" and result["attempts"] == 2
    git(repo, "apply", "--check", result["patch"])
    assert "x-y" in (repo / "calc.py").read_text()
    assert (Path(result["patch"]).parent / "verify.log").read_text().strip() == "Passed"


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


@pytest.mark.skipif(
    not os.getenv("DEVAGENT_DOCKER_TEST"), reason="requires local Docker"
)
def test_native_lease(tmp_path, repo, monkeypatch):
    import io
    import sys

    e = Engine(tmp_path)
    r = e.apply("p", "local-agent", "start", summary="native", data={"mode": "quick"})
    for phase in ("context", "analyze", "plan"):
        assert r["step"] == phase
        data = (
            {
                "risk": "low",
                "tasks": [
                    dict(id="A", goal="add", paths=["calc.py"], criteria=["sum"])
                ],
            }
            if phase == "plan"
            else {}
        )
        r = e.apply(
            "p", "local-agent", "advance", r["id"], r["version"], "checked", data=data
        )
    r = e.apply("p", "local-agent", "claim", r["id"], r["version"], "working", "A")
    args = Namespace(
        command="sandbox",
        run=r["id"],
        task="A",
        file=["calc.py"],
        native=True,
        image="python:3.12-slim",
        test=["python", "checks.py"],
        timeout=30,
    )
    for lease in ("wrong", r["tasks"]["A"]["lease"]):
        monkeypatch.setattr(
            sys,
            "stdin",
            io.StringIO(
                json.dumps(
                    dict(lease=lease, files={"calc.py": "def add(x,y): return x+y\n"})
                )
            ),
        )
        if lease == "wrong":
            with pytest.raises(ValueError, match="Stale lease"):
                sandbox.execute(tmp_path, e, "p", repo, args)
        else:
            result = sandbox.execute(tmp_path, e, "p", repo, args)
            git(repo, "apply", "--check", result["patch"])
            assert e.read("p", r["id"])["version"] == r["version"]
