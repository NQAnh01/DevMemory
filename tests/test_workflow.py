import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.workflow.engine import Engine

URL = "http://127.0.0.1:8765"
TASK = {"id": "A", "goal": "add feature", "paths": ["src"], "criteria": ["usable"]}
PROOF = {
    "revision": "a" * 64,
    "command": "pytest",
    "files": ["src/view.py"],
    "results": ["test_view"],
    "outcome": "passed",
}


@pytest.fixture
def engine(tmp_path):
    (tmp_path / "data").mkdir()
    return Engine(tmp_path)


def start(e, mode="quick"):
    return e.apply("p", "u", "start", summary="feature", data={"mode": mode})


def send(e, r, action="advance", task="", actor="u", **data):
    return e.apply("p", actor, action, r["id"], r["version"], "checked", task, data)


def until(e, r, step):
    while r["step"] != step:
        r = send(e, r)
    return r


def planned(e, *tasks, risk="low"):
    return send(e, until(e, start(e), "plan"), tasks=list(tasks or [TASK]), risk=risk)


def test_resume_decision_and_revision(engine, tmp_path):
    e = engine
    r = until(e, start(e, "dev"), "clarify")
    r = send(e, r, "decision", question="currency?")
    with pytest.raises(ValueError, match="Unanswered"):
        send(e, r)
    r = send(e, r, "pause")
    e = Engine(tmp_path)
    assert e.read("p", r["id"])["decisions"] == {"currency?": None}
    with pytest.raises(ValueError):
        e.read("q", r["id"])
    r = send(e, r, "resume")
    r = send(e, r, "decision", question="currency?", answer="VND")
    r = send(e, until(e, r, "plan"), tasks=[TASK], risk="migration")
    assert r["state"] == "awaiting_approval"
    with pytest.raises(ValueError):
        send(e, r, "claim", "A")
    r = send(e, r, "approve")
    r = send(e, r, "revise")
    assert not r["tasks"] and "approval" not in r and r["step"] == "clarify"


@pytest.mark.parametrize(
    "task",
    [
        dict(TASK, needs=["A"]),
        dict(TASK, needs=["B"]),
        dict(TASK, paths=["../file"]),
        dict(TASK, paths=[".git/config"]),
        dict(TASK, goal="password=unsafe"),
    ],
)
def test_bad_plan(engine, task):
    with pytest.raises(ValueError):
        planned(engine, task)


def test_race_and_overlap(engine, tmp_path):
    r = planned(
        engine,
        TASK,
        dict(TASK, id="B", paths=["src/view.py"]),
        dict(TASK, id="C", needs=["A"]),
    )
    assert r["ready"] == ["A", "B"]

    def claim(actor):
        try:
            return send(Engine(tmp_path), r, "claim", "A", actor)
        except ValueError:
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(filter(bool, pool.map(claim, ["a", "b"])))
    assert len(results) == 1
    with pytest.raises(ValueError, match="Scope"):
        send(engine, results[0], "claim", "B")
    with pytest.raises(ValueError, match="Scope"):
        send(engine, planned(engine), "claim", "A")
    with pytest.raises(ValueError, match="ready"):
        send(engine, results[0], "claim", "C")


def test_proof_and_identity(engine):
    e = engine
    r = send(e, planned(e, risk="permissions"), "approve")
    r = send(e, r, "claim", "A")
    lease = r["tasks"]["A"]["lease"]
    for bad in [
        dict(PROOF, outcome="skipped"),
        dict(PROOF, files=["tests/foo"]),
        dict(PROOF, results=["password=unsafe"]),
    ]:
        with pytest.raises(ValueError):
            send(e, r, "submit", "A", lease=lease, evidence=bad)
    r = send(e, r, "submit", "A", lease=lease, evidence=PROOF)
    with pytest.raises(ValueError, match="Different"):
        send(e, r, "review", "A", revision="a" * 64, decision="accept")
    r = send(e, r, "review", "A", "v", revision="a" * 64, decision="accept")
    with pytest.raises(ValueError):
        send(e, r, **dict(PROOF, revision="b" * 64))
    r = send(e, r, **PROOF)
    with pytest.raises(ValueError, match="Revision"):
        send(e, r, revision="b" * 64)
    r = send(e, r, revision=PROOF["revision"])
    assert r["state"] == "completed"
    assert len(e.read("p", r["id"], True)["events"]) == r["version"]


def test_timeout_and_retry(engine, monkeypatch):
    e = engine
    r = send(e, planned(e), "claim", "A")
    old = r["tasks"]["A"]
    monkeypatch.setattr("app.workflow.engine.time.time", lambda: old["until"] + 1)
    for _ in range(3):
        r = send(e, r, "claim", "A")
        with pytest.raises(ValueError):
            send(e, r, "fail", "A", lease=old["lease"])
        r = send(e, r, "fail", "A", lease=r["tasks"]["A"]["lease"])
    assert r["state"] == "blocked"
    with pytest.raises(ValueError):
        send(e, r, "resume")


def test_web_and_mcp(tmp_path, auth_env):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  a: {name: Demo, roots: [], id: demo}\n  b: {name: Hidden, roots: []}"
    )
    with TestClient(create_app(tmp_path), base_url=URL, follow_redirects=False) as c:

        def rpc(tool, project="demo", **args):
            return c.post(
                "/mcp",
                headers={
                    "Authorization": "Bearer " + auth_env["MCP_TOKEN1"],
                    "Accept": "application/json, text/event-stream",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {
                        "name": "workflow_" + tool,
                        "arguments": {"project": project, **args},
                    },
                },
            ).json()["result"]

        assert rpc("status", "b")["isError"]
        r = rpc("start", title="<script>test</script>", mode="quick")[
            "structuredContent"
        ]
        for data in [{}, {}, {"tasks": [TASK], "risk": "migration"}]:
            r = rpc(
                "submit",
                action="advance",
                run=r["id"],
                version=r["version"],
                summary="ok",
                data=data,
            )["structuredContent"]
        assert rpc("submit", action="approve", run=r["id"], version=r["version"])[
            "isError"
        ]
        query = "?project=demo&run=" + r["id"]
        assert c.get("/workflows" + query).status_code == 401
        headers = {"Origin": URL}
        c.post(
            "/login",
            headers=headers,
            data={"username": "reader", "password": auth_env["PASSWORD1"]},
        )
        page = c.get("/workflows" + query)
        assert page.status_code == 200 and "&lt;script&gt;" in page.text
        url = "/workflows/approve" + query + "&version=" + str(r["version"])
        assert c.post(url).status_code == 403
        assert c.post(url, headers=headers).status_code == 303
        assert c.post(url, headers=headers).status_code == 409
        assert rpc("status", run=r["id"])["structuredContent"]["state"] == "active"


def test_local_check(tmp_path):
    helper = Path(__file__).resolve().parents[1] / "skills/dev/devagent.py"

    def run(*args):
        return subprocess.run(
            args, check=False, cwd=tmp_path, capture_output=True, text=True
        )

    assert run("git", "init").returncode == 0
    assert (
        run(
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "--allow-empty",
            "-m",
            "base",
        ).returncode
        == 0
    )
    (tmp_path / "new").write_text("data")
    args = [
        sys.executable,
        str(helper),
        "check",
        "--scope",
        "new",
        "--",
        sys.executable,
        "-c",
    ]
    assert json.loads(run(*args, "print(123)").stdout)["files"] == ["new"]
    assert run(*args, "exit(1)").returncode == 1
    assert run(*args, "open('new','w').write('other')").returncode != 0


def test_integrated_proof_and_invalidation(engine):
    e = engine
    r = planned(e, TASK, dict(TASK, id="B", paths=["ui"], needs=["A"]))
    marks = {}
    for key, path in [("A", "src/view.py"), ("B", "ui/view.js")]:
        r = send(e, r, "claim", key)
        mark = {path: key.lower() * 64}
        marks.update(mark)
        proof = dict(PROOF, files=[path], fingerprints=mark)
        r = send(e, r, "submit", key, lease=r["tasks"][key]["lease"], evidence=proof)
        r = send(e, r, "review", key, decision="accept", revision=proof["revision"])
    proof = dict(
        PROOF, files=list(marks), fingerprints=marks, results=["service", "browser"]
    )
    with pytest.raises(ValueError, match="Recheck"):
        send(e, r, **dict(proof, fingerprints=dict.fromkeys(marks, "a" * 64)))
    r = send(e, r, **proof)
    r = send(e, r, "fail")
    r = send(e, r, "fail", "A")
    assert r["ready"] == ["A"]
    assert all("evidence" not in t for t in r["tasks"].values())


@pytest.mark.parametrize(
    "mode", ["audit", "review", "plan", "analyze", "discover", "verify"]
)
def test_readonly_modes(engine, mode):
    r = start(engine, mode)
    assert "execute" not in r["steps"]
    while r["state"] == "active":
        data = PROOF if r["step"] == "verify" else {}
        if "proof" in r:
            data = {"revision": r["proof"]["revision"]}
        r = send(engine, r, **data)
    assert r["state"] == "completed"


def test_guided_and_cancellation(engine):
    e = engine
    r = until(e, start(e, "guided"), "plan")
    r = send(e, r, tasks=[TASK, dict(TASK, id="B", paths=["ui"])], risk="low")
    with pytest.raises(ValueError, match="Owner"):
        send(e, r, "approve", actor="second")
    r = send(e, r, "approve")
    r = send(e, r, "claim", "A")
    with pytest.raises(ValueError, match="Review"):
        send(e, r, "claim", "B")
    lease = r["tasks"]["A"]["lease"]
    r = send(e, r, "cancel")
    assert "lease" not in r["tasks"]["A"]
    with pytest.raises(ValueError, match="Closed"):
        send(e, r, "submit", "A", lease=lease, evidence=PROOF)


def test_claim_visibility_and_handoff(engine):
    r = planned(engine, TASK, dict(TASK, id="B", paths=["src/view.py"]))
    r = send(engine, r, "claim", "A")
    token = r["tasks"]["A"]["lease"]
    assert not r["ready"]
    assert token not in json.dumps(engine.read("p", r["id"], True))
    r = send(engine, r, "release", "A", lease=token)
    assert r["ready"] == ["A", "B"]
    r = send(engine, r, "claim", "A", actor="new")
    assert r["tasks"]["A"]["lease"] != token
    with pytest.raises(ValueError):
        send(engine, r, "submit", "A", lease=token, evidence=PROOF)
    handed = send(
        engine, r, "release", "A", actor="new", lease=r["tasks"]["A"]["lease"]
    )
    assert handed["tasks"]["A"]["handoff"] == "checked"


def test_token_ledger(engine):
    from app.workflow.engine import packet_tokens

    req = {"title": "Đánh giá", "mode": "dev"}
    r = engine.apply("p", "u", "start", summary=req["title"], request=req, compact=True)
    assert engine.usage("p", r["id"])["total"] == packet_tokens(req) + packet_tokens(r)
    with pytest.raises(ValueError):
        engine.usage("other", r["id"])
    engine.read("p", r["id"], request={"run": r["id"]})
    rows = engine.usage("p", r["id"])["rows"]
    assert [row["phase"] for row in rows] == ["start", "context"]


def test_cli_skipped_not_passed(tmp_path):
    helper = Path(__file__).resolve().parents[1] / "skills/dev/devagent.py"
    subprocess.run(["git", "init"], cwd=tmp_path, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=dev",
            "-c",
            "user.email=dev@example.org",
            "commit",
            "--allow-empty",
            "-m",
            "base",
        ],
        cwd=tmp_path,
        check=True,
    )
    (tmp_path / "test_skip.py").write_text(
        "import pytest\ndef test_skip(): pytest.skip('no fixture')\n"
    )
    proc = subprocess.run(
        [
            sys.executable,
            str(helper),
            "check",
            "--",
            sys.executable,
            "-m",
            "pytest",
            "-q",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
    )
    assert proc.returncode != 0
    assert json.loads(proc.stdout)["outcome"] == "skipped"


def test_decision_override(engine):
    r = until(engine, start(engine, "dev"), "clarify")
    r = send(engine, r, "decision", question="Export", answer="CSV")
    with pytest.raises(ValueError, match="Conflicting"):
        send(engine, r, "decision", question="Export", answer="JSON")
    r = send(engine, r, "decision", question="Export", answer="JSON", replaces="CSV")
    assert r["superseded"][0]["answer"] == "CSV"
    r = send(engine, r, "revise")
    assert r["prior_specs"][0]["decisions"] == {"Export": "JSON"}


def test_real_worktree(tmp_path):
    repo = tmp_path / "checkout"
    repo.mkdir()
    subprocess.run(["git", "init"], cwd=repo, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=test",
            "-c",
            "user.email=a@example.org",
            "commit",
            "--allow-empty",
            "-m",
            "base",
        ],
        cwd=repo,
        check=True,
    )
    helper = Path(__file__).resolve().parents[1] / "skills/dev/devagent.py"
    import os

    env = {**os.environ, "TMPDIR": str(tmp_path)}
    worktree = json.loads(
        subprocess.check_output(
            [sys.executable, str(helper), "worktree"], cwd=repo, env=env
        )
    )
    other = Path(worktree["path"])
    (other / "draft").write_text("isolated")
    assert not (repo / "draft").exists()
    assert (
        subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=other, text=True
        ).strip()
        == worktree["base"]
    )


def test_paused_submission_keeps_scope(engine):
    e = engine
    active = send(e, planned(e), "claim", "A")
    submitted = send(
        e, active, "submit", "A", lease=active["tasks"]["A"]["lease"], evidence=PROOF
    )
    paused = send(e, submitted, "pause")
    second = planned(e)
    assert second["ready"] == []
    with pytest.raises(ValueError, match="Scope"):
        send(e, second, "claim", "A")
    send(e, paused, "cancel")
    assert e.read("p", second["id"])["ready"] == ["A"]


def test_stale_release_and_invalid_id(engine, monkeypatch):
    with pytest.raises(ValueError, match="Invalid task ID"):
        planned(engine, dict(TASK, id="-_"))
    r = send(engine, planned(engine), "claim", "A")
    t = r["tasks"]["A"]
    monkeypatch.setattr("app.workflow.engine.time.time", lambda: t["until"])
    with pytest.raises(ValueError, match="Invalid release"):
        send(engine, r, "release", "A", lease=t["lease"])
