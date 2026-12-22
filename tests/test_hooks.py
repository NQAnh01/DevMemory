import json
import os
import shlex
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest
from fastapi.testclient import TestClient

from app.auth import Account
from app.benchmark import SCENARIOS, seed
from app.context import count
from app.hooks import HookEvent, handle_hook, hook_summary
from app.main import create_app
from app.store import Note, Store
from integrations.devmemory_hooks import BUDGET, select

SCRIPT = Path(__file__).resolve().parents[1] / "integrations/devmemory_hooks.py"


@pytest.fixture
def site(tmp_path, auth_env):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  a: {name: Demo, roots: [], id: demo}\n  b: {name: Hidden, roots: []}"
    )
    s = Store(tmp_path)
    s.save(
        "a",
        Note(
            kind="architecture",
            key="shared-feature-taxonomy",
            title="Map",
            body="```yaml\nfeatures:\n - {code: RECEIVE, parent: WAREHOUSE, route: /receive}\n```",
        ),
    )
    s.save(
        "a",
        Note(
            kind="bug",
            module="client",
            key="duplicate",
            title="Tồn kho",
            status="fixed",
            body="Duplicate stock.\n## Fix\nUse request_uuid\n"
            + "More details.\n" * 80,
            evidence="Replay twice",
            files=["client/stock.js"],
            feature_codes=["RECEIVE"],
        ),
    )
    s.save(
        "a",
        Note(
            kind="rule",
            key="billing",
            title="Invoice",
            body="Invoice once",
            files=["client/pay.js"],
            feature_codes=["ACCOUNTING"],
        ),
    )
    s.close()
    with TestClient(create_app(tmp_path), base_url="http://127.0.0.1:8765") as client:
        yield client, {"Authorization": "Bearer " + auth_env["MCP_TOKEN1"]}


def test_hook_scope_and_expiry(site, auth_env, tmp_path):
    client, headers = site
    data = {"project": "demo", "agent": "codex", "event": "lookup"}
    assert client.post("/hooks", json=data).status_code == 401

    def send(**kw):
        return client.post("/hooks", headers=headers, json={**data, **kw})

    assert send(project="b").status_code == 403
    assert send(prompt="test").status_code == 422
    assert send(event="before", files=["client/stock.js"]).status_code == 400
    sid = "a" * 64
    for path in ["../escape", "/absolute", "client/.env", "client/../api"]:
        assert send(event="after", session=sid, files=[path]).status_code == 400
    assert send(event="after", session=sid, files=["client/stock.js"]).is_success
    assert not send(event="restore", session=sid).json()["context"]
    data.update(event="restore", session="b" * 64)
    other = client.post(
        "/hooks",
        headers={"Authorization": "Bearer " + auth_env["MCP_TOKEN"]},
        json=data,
    )
    assert not other.json()["context"]
    assert "stock.js" in send().json()["context"]
    s = Store(tmp_path)
    with s.db:
        s.db.execute("UPDATE hook_resume SET expires=1")
    s.close()
    assert not send().json()["context"]


def invoke(cmd, env, stdin=None, check=True):
    return subprocess.run(
        cmd,
        input=json.dumps(stdin),
        text=True,
        capture_output=True,
        env=env,
        check=check,
        timeout=10,
    )


def test_user_install_and_events(site, auth_env, tmp_path):
    client, _ = site
    sent = []

    class Bridge(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            sent.append(body)
            result = client.post(
                self.path,
                json=body,
                headers={"Authorization": self.headers["authorization"]},
            )
            self.send_response(result.status_code)
            self.end_headers()
            self.wfile.write(result.content)

    home = tmp_path / "user home"
    root = home / "work/client"
    (root / ".git").mkdir(parents=True)
    (root / ".git/config").write_text("unchanged")
    f = root / "stock.js"
    f.write_text("import pay from './pay'; // private source")
    (root / "link.js").symlink_to(home / "out.js")

    def snapshot():
        return {
            p.relative_to(root): p.read_bytes() if p.is_file() else None
            for p in root.rglob("*")
        }

    original = snapshot()
    env = {
        "HOME": str(home),
        "PATH": os.defpath,
        "DEVMEMORY_TOKEN": auth_env["MCP_TOKEN1"],
    }
    settings = {
        a: home / p
        for a, p in {
            "claude": ".claude/settings.json",
            "codex": ".codex/hooks.json",
        }.items()
    }
    prior = {
        "hooks": {
            "SessionStart": [{"hooks": [{"type": "command", "command": "echo other"}]}]
        }
    }
    for path in settings.values():
        path.parent.mkdir()
        path.write_text(json.dumps(prior))
    cmd = [sys.executable, "-I", "-B", str(SCRIPT)]

    def event(agent, name, **kwargs):
        config = json.loads(settings[agent].read_text())
        command = config["hooks"][name][-1]["hooks"][0]["command"]
        payload = {
            "hook_event_name": name,
            "session_id": "demo-1",
            "cwd": str(root),
            "model": "demo-model",
            **kwargs,
        }
        res = invoke(
            shlex.split(command), {"HOME": str(home), "PATH": os.defpath}, payload
        )
        assert not res.stderr
        output = json.loads(res.stdout)
        if not output:
            return ""
        assert output["hookSpecificOutput"]["hookEventName"] == name
        return output["hookSpecificOutput"]["additionalContext"]

    with ThreadingHTTPServer(("127.0.0.1", 0), Bridge) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        setup = [
            *cmd,
            "install",
            "--project",
            "demo",
            "--root",
            f"client={root}",
            "--port",
            str(server.server_port),
            "--scan-links",
            "--codex-usage",
        ]
        try:
            settings["codex"].write_text("invalid")
            assert invoke(setup, env, check=False).returncode
            assert json.loads(settings["claude"].read_text()) == prior
            settings["codex"].write_text(json.dumps(prior))
            assert invoke(
                setup, {**env, "CODEX_HOME": str(root / ".codex")}, check=False
            ).returncode
            for _ in range(2):
                invoke(setup, env)
            invoke([*cmd, "doctor"], env)
            helper = home / ".config/devmemory/hooks.py"
            helper.write_text("# older version")
            assert (
                "Run install again" in invoke([*cmd, "doctor"], env, check=False).stderr
            )
            invoke(setup, env)
            for path in settings.values():
                assert len(json.loads(path.read_text())["hooks"]["SessionStart"]) == 2
                assert env["DEVMEMORY_TOKEN"] not in path.read_text()
            assert (
                home / ".config/devmemory/config.json"
            ).stat().st_mode & 0o777 == 0o600
            n = len(sent)
            for bad in [".env", "../work.js", "link.js", ".git/config", "secret.key"]:
                assert not event(
                    "claude",
                    "PostToolUse",
                    tool_name="Write",
                    tool_input={"file_path": bad},
                )
            assert not event(
                "codex", "UserPromptSubmit", cwd=str(home), prompt="Tồn kho"
            )
            assert not event(
                "claude", "UserPromptSubmit", agent_id="child", prompt="Tồn kho"
            )
            assert len(sent) == n
            for a, prompt in [
                ("claude", "Tồn kho private prompt"),
                ("codex", "/receive private prompt"),
            ]:
                context = event(
                    a, "UserPromptSubmit", prompt=prompt, transcript_path="/never/read"
                )
                assert "request_uuid" in context and count(context) <= 600
            assert not event("claude", "UserPromptSubmit", prompt="unknownword")
            edit = {
                "tool_name": "Edit",
                "tool_input": {"file_path": str(f), "new_string": "private edit"},
            }
            assert "request_uuid" in event("claude", "PreToolUse", **edit)
            assert "RECHECK" in event("claude", "PostToolUse", **edit)
            assert "client/stock.js" in event("codex", "SessionStart")
            patch = {
                "tool_name": "apply_patch",
                "tool_input": {
                    "command": "*** Begin Patch\n*** Update File: stock.js\n+private patch\n*** End Patch"
                },
            }
            assert "request_uuid" in event("codex", "PreToolUse", **patch)
            assert not event(
                "codex", "PostToolUse", tool_response={"success": False}, **patch
            )
            assert "RECHECK" in event("codex", "PostToolUse", **patch)
            assert not event("codex", "PreToolUse", **patch)
            assert not event("codex", "PostToolUse", **patch)
            assert event("claude", "SessionStart")
            assert not event(
                "codex",
                "PostModelRequest",
                status="completed",
                token_usage={
                    "input_tokens": 88,
                    "output_tokens": 15,
                    "cached_input_tokens": 12,
                },
            )
            invoke([*cmd, "clear"], env)
            assert not event("claude", "SessionStart")
            s = Store(tmp_path)
            assert [
                tuple(row)
                for row in s.db.execute("SELECT source,target FROM hook_links")
            ] == [("RECEIVE", "ACCOUNTING")]
            stats = s.db.execute(
                "SELECT * FROM hook_metrics WHERE agent='codex'"
            ).fetchone()
            assert stats["deliveries"] == 3 and stats["injected"] < stats["baseline"]
            assert (
                stats["inputs"] == 88
                and stats["outputs"] == 15
                and stats["requests"] == 1
            )
            assert not s.db.execute("SELECT * FROM checkpoints").fetchall()
            s.close()
            assert not event("codex", "UserPromptSubmit", prompt="next")
            assert "request_uuid" in event("codex", "PreToolUse", **patch)
            assert "request_uuid" in event(
                "claude", "UserPromptSubmit", prompt="stock.js"
            )
            assert not any(
                word in json.dumps(sent)
                for word in ("private", "demo-1", "never/read", str(home))
            )
        finally:
            server.shutdown()
            worker.join()
    assert not event("codex", "SessionStart")
    invoke([*cmd, "uninstall"], env)
    assert not (home / ".config/devmemory/config.json").exists()
    assert all(json.loads(path.read_text()) == prior for path in settings.values())
    assert snapshot() == original


def test_hook_benchmark(tmp_path):
    """Compare retrieval text for identical selected notes on synthetic tasks."""
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  bench: {name: Demo, roots: []}"
    )
    s = Store(tmp_path)
    seed(s)
    account = Account("demo", False, frozenset({"bench"}))

    def call(event, **kwargs):
        data = HookEvent(
            agent="codex",
            project="bench",
            session="a" * 64,
            event=event,
            budget=BUDGET.get(event, 600),
            **kwargs,
        )
        return handle_hook(s, "bench", account, data)

    try:
        total = 0
        for _, action, symbol, rule, fix, _cause in SCENARIOS:
            for query in [action, symbol]:
                picked = select(query, call("lookup"))
                prompt = call("prompt", **picked)["context"]
                paths = [f"api/{symbol}.php"]
                before = call("before", files=paths)["context"]
                after = call("after", files=paths)["context"]
                assert rule in prompt and fix in prompt
                assert fix in before and "RECHECK" in after
                assert not call("after", files=paths)
                for kind, output in [
                    ("prompt", prompt),
                    ("before", before),
                    ("after", after),
                ]:
                    assert count(output) <= BUDGET[kind]
                    total += count(output)
        metrics = hook_summary(s.db, "bench")["hook_metrics"][0]
        assert metrics["deliveries"] == 6 * len(SCENARIOS)
        assert metrics["injected"] == total < metrics["baseline"]
        print(
            f"Hook text: {total} tokens. Same notes in JSON per delivery: {metrics['baseline']}."
        )
    finally:
        s.close()


def test_prompt_focus_and_regression_links(site, tmp_path):
    """IDE attachments and response formatting must not outrank the task."""
    client, headers = site
    s = Store(tmp_path)
    try:
        for kind, key, title, body in [
            ("flow", "scan", "Nhập kho bằng QR cho ABC", "Quét tem của kiện hàng."),
            ("bug", "wrong-total", "ABC tính sai số lượng nhập", "Không cộng hai lần."),
            ("rule", "labels", "Tem QR", "In tem khi nhập kho."),
            ("rule", "coupon", "QR coupon", "Redeem code."),
            ("rule", "other", "Nhập kho bằng Excel", "Xác nhận tên cột."),
            ("bug", "unrelated", "Nhập đơn hàng", "Tổng giá trị."),
            (
                "architecture",
                "tools",
                "Terminal và tích hợp tool MCP",
                "Context cho hook.",
            ),
            ("bug", "format", "Liệt kê chính xác mã", "Hiển thị mã."),
            ("rule", "prefix", "Nhập khoản thu", "Không có phiếu."),
        ]:
            s.save(
                "a",
                Note(
                    kind=kind,
                    key=key,
                    title=title,
                    body=body,
                    evidence="test",
                    status="fixed" if kind == "bug" else "verified",
                ),
            )
    finally:
        s.close()

    def call(event, **kwargs):
        result = client.post(
            "/hooks",
            headers=headers,
            json={
                "project": "demo",
                "agent": "claude",
                "event": event,
                "session": "f" * 64,
                "budget": 600,
                **kwargs,
            },
        )
        result.raise_for_status()
        return result.json()

    index = call("lookup")
    question = "Kiểm tra lỗi nhập kho bằng QR."
    instructions = "\n\nKiểm tra tích hợp MCP. Không gọi tool hoặc terminal.\nLiệt kê chính xác các key trong context."
    expected = select(question, index)
    assert "QR" in expected["terms"] and not expected["files"]
    for prefix in [
        "",
        "<ide_opened_file>The user opened stock.js in the IDE</ide_opened_file>\n",
        "<ide_selection>Invoice /receive client/pay.js</ide_selection>\n",
        "# Context from my IDE:\n## Active file: stock.js\n## My request for Codex:\n",
    ]:
        assert select(prefix + question + instructions, index) == expected
    ctx = call("prompt", **expected)["context"]
    assert count(ctx) <= 600
    assert "flow/scan" in ctx and "bug/wrong-total" in ctx and "rule/labels" in ctx
    for wrong in [
        "rule/coupon",
        "rule/other",
        "bug/unrelated",
        "architecture/tools",
        "bug/format",
        "rule/prefix",
        "bug/duplicate",
    ]:
        assert wrong not in ctx
    # An intentional file reference must remain actionable.
    explicit = select("Kiểm tra stock.js.", index)
    assert explicit["files"] == ["client/stock.js"]
    assert "bug/duplicate" in call("prompt", **explicit)["context"]
    assert "rule/prefix" not in call("prompt", terms=["nhap", "kho"])["context"]
