"""The guide only points at real commands and never changes a run."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import threading
from urllib.request import Request, urlopen

import pytest

from standalone.hub import factory, guide, recovery, web
from standalone.hub.core import Hub

HTML = Path("standalone/hub/index.html").read_text()


def run(**changes):
    return dict(dict(id="R", version=3, state="active", index=0, tasks={}, frontier={}, changes={}), **changes)


def test_next_step_per_state(tmp_path):
    A = {"A": dict(state="testing"), "B": dict(state="blocked")}
    plan = dict(review_policy="local")

    def step(**changes):
        return guide.advise(run(**changes), "D", tmp_path)

    assert "run" not in step() and "run" not in step(index=1, tasks=A)
    pinned = {"A": dict(state="todo", regions={"a": [[1, 2], [5, 5]]}, replacements={"a": {"1": "x", "5": "y"}})}
    assert step(index=1, tasks=pinned)["run"] == "D build R"
    pinned["A"]["replacements"]["a"].pop("5")
    assert "run" not in step(index=1, tasks=pinned)
    assert "2 câu hỏi" in step(frontier={"a": 1, "b": 2})["what"]
    assert step(state="awaiting_approval")["run"] == "D approve R 3"
    assert step(index=2, tasks=A)["run"] == "D qa R 3"
    assert step(index=2, tasks=A, plan=plan, qa=dict(verdict="PASS"))["run"] == "D review R 3 A accept"
    assert "--assessment" in step(index=2, tasks=A, plan=dict(review_policy="session"), qa=dict(verdict="PASS"))["run"]
    assert step(state="blocked", index=2, tasks=A, qa=dict(verdict="FAIL"))["run"] == "D repair R 3 B"
    done = dict(state="completed", index=3, review="APPROVED", changes={"a.txt": "new\n"})
    assert step(**done)["run"] == "D local apply R 3"
    (tmp_path/"a.txt").write_text("new\n")
    assert step(**done) is None and step(state="completed") is None


def test_page_shows_open_tasks_without_changing_them(tmp_path):
    state, root = tmp_path/".devagent", tmp_path/"my app"
    (state/"data").mkdir(parents=True)
    root.mkdir()
    engine = factory.Factory(state, root)
    key = recovery.identity(root)
    row = engine.apply(key, "x", "start", summary="fix", data=dict(mode="guided"))
    http, url = web.server(Hub(state, key), root, 0, engine)
    origin, token = url.split("/#")
    with http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        body = json.load(urlopen(Request(origin+"/state", data=b"{}", headers={"Origin": origin, "X-Hub": token})))
        http.shutdown()
    item, = body["guide"]["items"]
    assert item["id"] == row["id"]
    assert shlex.split(body["guide"]["cli"])[-1] == str(root)
    assert engine.read(key, row["id"])["version"] == row["version"]


def shown():
    block = HTML[HTML.index("const lookup = ["):HTML.index("const plain =")]
    rows = re.findall(r'\[\s*"([^"]+)",\s*"([^"@][^"]*)"', block)
    assert len(rows) == 16
    return sorted({cmd for _, cmd in rows} | {"qa ID VERSION", "native-check ID"})


@pytest.mark.parametrize("cmd", shown())
def test_shown_commands_exist(tmp_path, cmd):
    root = tmp_path/"repo"
    root.mkdir()
    args = [a.replace("VERSION", "1") for a in cmd.split()]
    proc = subprocess.run([sys.executable, "standalone/run.py", "--root", str(root), *args],
                          capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30,
                          env=dict(os.environ, HOME=str(tmp_path), PYTHONPATH=str(Path.cwd())))
    assert "usage:" not in proc.stderr and "Traceback" not in proc.stderr, proc.stderr
