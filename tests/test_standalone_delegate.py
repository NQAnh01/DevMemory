"""Cheap models draft exact text before approval. Approved text is submitted without another call."""
from argparse import Namespace
import json
import os
from pathlib import Path
import stat
from urllib.error import HTTPError

import pytest

from app.workflow.engine import packet_tokens
from standalone.hub import delegate, factory, gateway, recovery, sandbox
from standalone.hub.core import Hub
from standalone.hub.snapshot import digest

SOURCE = "def add(x,y): return x-y\nlegacy = 42\n"
GOOD = "Sure.\n@@@ calc.py:1\ndef add(x,y):\n    if x is None: return y\n    return x+y\n@@@ end\n"


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(factory, "confirm", lambda *a: None)
    state, root = tmp_path/".devagent", tmp_path/"app"
    (state/"data").mkdir(parents=True)
    root.mkdir()
    (root/"calc.py").write_text(SOURCE)
    engine = factory.Factory(state, root)
    project = recovery.identity(root)
    hub = Hub(state, project)
    ids = {}
    for name in ("cheap", "strong"):
        hub.change("save", dict(model=dict(name=name, base="https://api.example.org/v1", model=name, free=True)))
        ids[name] = next(k for k, m in hub.state()["models"].items() if m["name"] == name)
    hub.change("policy", dict(enabled=True, daily=0.01, routes={"backend": [ids["cheap"], ids["strong"]]}))
    blocks = Path("skills/dev/references/isolation.md").read_text().split("~~~json\n")[1:]
    context, plan, _ = (json.loads(b.split("~~~")[0].replace("REPLACE_WITH_LOCAL_ID", "a"*64)) for b in blocks)
    plan.update(offload=True, dispatch={"A": "backend"},
                maintenance={"calc.py": {"values": "A missing first value counts as zero."}})
    plan["audit_na"].pop("OFFLOAD_VERIFY_STATUS")
    file = tmp_path/"plan.json"
    file.write_text(json.dumps(plan))
    run = engine.apply(project, "x", "start", summary="fix", data=dict(mode="guided"))["id"]
    engine.apply(project, "x", "context", run, 1, "context", data=context)
    asked, sent, answers = [], [], [GOOD]
    monkeypatch.setattr(delegate, "consent", lambda route, role, task, text: asked.append(text))

    def request(mid, m, path, payload):
        sent.append((m["model"], payload["messages"][1]["content"]))
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return {"choices": [{"message": {"content": answer}}], "usage": {"prompt_tokens": 900, "completion_tokens": 60}}

    monkeypatch.setattr(gateway, "request", request)

    def verify(r, files, baseline):
        rows = {tc["id"]: dict(tc, status="PASS", actual=tc["expected"], log="ok", log_hash=digest("ok")) for tc in r["cases"]}
        before = dict(verdict="PASS", candidate=r["baseline"], results=rows)
        return dict(verdict="PASS", baseline_evidence=before, candidate=r["candidate"], suite=r["suite"], results=rows, stdout="ok", audits={}, checks={},
                    stdout_hash=digest(b"ok"), container="c", image="i", nonce=r["attempt"], leftovers=0)

    monkeypatch.setattr(sandbox, "verify", verify)

    def execute(command):
        return delegate.execute(engine, state, project, Namespace(command=command, run=run, file=file))

    def approve():
        engine.apply(project, "human", "approve", run, engine.read(project, run)["version"], "approve")

    return Namespace(**locals())


def test_draft_approve_build(job):
    drafted = job.execute("draft")
    row = job.engine.read(job.project, job.run)
    assert drafted["state"] == "awaiting_approval" and drafted["drafted"][0]["model"] == "cheap"
    # The human sees the exact code in the package that is approved.
    assert "if x is None: return y" in (Path(row["reports"])/"PHASE.md").read_text()
    assert (job.root/"calc.py").read_text() == SOURCE
    with pytest.raises(ValueError, match="Approved plan"):
        job.execute("build")
    job.approve()
    built = job.execute("build")
    row = job.engine.read(job.project, job.run)
    assert built["verdict"] == "PASS" and row["qa"]["checks"]["OFFLOAD_VERIFY_STATUS"]["status"] == "PASS"
    assert row["changes"]["calc.py"] == "def add(x,y):\n    if x is None: return y\n    return x+y\nlegacy = 42\n"
    assert len(job.sent) == 1 and packet_tokens(drafted) + packet_tokens(built) < 500


def test_rejection_is_explained_once_then_falls_back(job):
    job.answers[:] = ["def add(x,y): return x+y", "@@@ calc.py:2\nlegacy = 1\n@@@ end", GOOD]
    result = job.execute("draft")
    assert [m for m, _ in job.sent] == ["cheap", "cheap", "strong"]
    assert "rejected: Answer with exactly these blocks: calc.py:1" in job.sent[1][1]
    assert job.sent[2][1] == job.asked[0] and len(job.asked) == 1
    assert result["drafted"][0]["retries"] == 2


def test_quota_falls_back_and_stays_auditable(job):
    job.answers[:] = [HTTPError("u", 429, "busy", {}, None), GOOD]
    job.execute("draft")
    job.approve()
    assert job.execute("build")["verdict"] == "PASS"


def test_draft_cannot_exceed_planned_permissions(job):
    job.file.write_text(json.dumps(dict(job.plan, maintenance={})))
    job.answers[:] = [GOOD]*4
    with pytest.raises(ValueError, match="permission required for calc.py: values"):
        job.execute("draft")


def test_no_usable_draft_leaves_the_run_unchanged(job):
    before = job.engine.read(job.project, job.run)["version"]
    job.answers[:] = ["no"]*4
    with pytest.raises(ValueError, match="No usable draft"):
        job.execute("draft")
    row = job.engine.read(job.project, job.run)
    assert row["state"] == "active" and "plan" not in row and row["version"] <= before+1 and len(job.sent) == 4


def test_text_changed_after_drafting_loses_the_receipt(job):
    job.execute("draft")
    with job.hub.db() as db:
        db.execute("UPDATE drafts SET edits='other'")
    job.approve()
    result = job.execute("build")
    assert result["verdict"] == "BLOCKED" and "OFFLOAD" in result["reason"]


@pytest.mark.parametrize("problem", ["paid", "budget", "drift", "unassigned", "denied", "bad plan"])
def test_nothing_is_sent_when_not_allowed(job, problem, monkeypatch):
    policy = job.hub.state()["policy"]
    if problem == "paid":
        for name, mid in job.ids.items():
            job.hub.change("save", dict(id=mid, model=dict(name=name, base="https://api.example.org/v1", model=name, input=1.0, output=1.0)))
        job.hub.change("policy", policy)
    if problem == "budget":
        job.hub.change("policy", dict(policy, daily=0))
    if problem == "unassigned":
        job.hub.change("policy", dict(policy, routes={}))
    if problem == "drift":
        (job.root/"calc.py").write_text("changed\n")
    if problem == "bad plan":
        job.file.write_text(json.dumps(dict(job.plan, regression_files=["missing.py"])))
    if problem == "denied":
        def deny(*args):
            raise ValueError("Cancelled")
        monkeypatch.setattr(delegate, "consent", deny)
    with pytest.raises(ValueError):
        job.execute("draft")
    assert not job.sent


def test_prompt_sends_nearby_lines_only():
    lines = [f"line {i}" for i in range(1, 3001)]
    task = dict(regions={"big.php": [1500, 1510], "new.php": [1, 0]})
    text = delegate.source(task, {}, {"big.php": ("\n".join(lines).encode(), 420)})
    assert "line 1440" in text and "line 1570" in text and "line 30\n" in text
    assert "line 1439" not in text and "line 1571" not in text and "NEW FILE new.php" in text
    assert packet_tokens(text) < 1500


def test_parse_tolerates_reasoning_fences_and_crlf():
    task = dict(regions={"a.php": [[1, 1], [3, 3]]})
    answer = "<think>@@@ a.php:9\nx\n@@@ end</think>\n@@@ a.php:1\n```php\n$x = 1;\n```\n@@@ end\n@@@ a.php:3\n    $y;\n@@@ end"
    assert delegate.parse(answer, task, {"a.php": (b"a\nb\nc\n", 420)}) == {"a.php": {"1": "$x = 1;\n", "3": "    $y;\n"}}
    assert delegate.parse(answer, task, {"a.php": (b"a\r\nb\r\nc\r\n", 420)})["a.php"]["3"] == "    $y;\r\n"


FAKE = """#!/bin/sh
echo "$PWD|$OPENCODE_CONFIG_CONTENT|$SECRET_TOKEN" > "$HOME/env"
printf '%s\\n' "$@" > "$HOME/args"
cat > "$HOME/stdin"
{body}
"""


@pytest.mark.parametrize("client,exe,body,args", [
    ("codex", "codex", "echo answer", ["read-only", "--ephemeral"]),
    ("opencode", "opencode", """echo '{"type":"step_start"}'; echo '{"type":"text","part":{"text":"answer"}}'""", ["--pure"]),
    ("antigravity", "agy", """echo '{"status":"SUCCESS","response":"answer"}'""", ["--sandbox"]),
])
def test_signed_in_cli(tmp_path, monkeypatch, client, exe, body, args):
    bin = tmp_path/"bin"
    bin.mkdir()
    file = bin/exe
    file.write_text(FAKE.replace("{body}", body))
    file.chmod(stat.S_IRWXU)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", f"{bin}:{os.environ['PATH']}")
    monkeypatch.setenv("SECRET_TOKEN", "hidden")
    (tmp_path/"data").mkdir()
    hub = Hub(tmp_path, "p")
    hub.change("save", dict(model=dict(name=client, base="cli:"+client, model="m/free", free=True)))
    mid, model = next(iter(hub.state()["models"].items()))
    with pytest.raises(ValueError, match="Zero budget"):
        gateway.invoke(hub, mid, model, "probe", "hi")
    hub.change("policy", dict(enabled=True, daily=0.01, routes={}))
    gateway.invoke(hub, mid, model, "probe", "hi there")
    seen = (tmp_path/"args").read_text() + (tmp_path/"stdin").read_text()
    assert "hi there" in seen and all(a in seen for a in args) and "dangerously" not in seen
    folder, config, secret = (tmp_path/"env").read_text().strip().split("|")
    assert not Path(folder).exists() and secret == "" and (client != "opencode" or '"*":"deny"' in config)
    file.write_text(FAKE.replace("{body}", "echo 'usage limit reached' >&2; exit 1"))
    with pytest.raises(ValueError, match="HTTP 429"):
        gateway.invoke(hub, mid, model, "probe", "hi")
    file.unlink()
    with pytest.raises(ValueError, match="not installed"):
        gateway.invoke(hub, mid, model, "probe", "hi")
    for bad in (dict(free=False, input=1.0), dict(free=True, env="DEVAGENT_X")):
        with pytest.raises(ValueError):
            hub.change("save", dict(model=dict(dict(name="x", base="cli:"+client, model="m"), **bad)))
