import time

import pytest
from fastapi.testclient import TestClient

from app.benchmark import measure, seed
from app.context import build_context, checkpoint, count
from app.main import create_app
from app.store import Note, Store

BASE = "http://127.0.0.1:8765"


def rpc(client, tool, project="demo", **args):
    response = client.post(
        "/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "memory_" + tool,
                "arguments": {"project": project, **args},
            },
        },
    )
    assert response.status_code == 200
    return response.json()["result"]


def text(client, tool="get_context", **args):
    result = rpc(client, tool, **args)
    assert not result["isError"]
    assert "structuredContent" not in result
    assert len(result["content"]) == 1
    return result["content"][0]["text"]


@pytest.fixture()
def site(tmp_path, auth_env):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  a: {name: Demo, roots: [], id: demo}\n  b: {name: Hidden, roots: []}\n  bench: {name: Bench, roots: []}"
    )
    store = Store(tmp_path)
    store.save(
        "a",
        Note(
            kind="architecture",
            key="shared-feature-taxonomy",
            title="Map",
            body="```yaml\nfeatures:\n - {code: RECEIVE, parent: WAREHOUSE, route: /receive, related: [ACCOUNTING, GONE]}\n```",
        ),
    )
    for k in ["a", "b"]:
        store.save(
            k,
            Note(
                kind="rule",
                module="api",
                key="quantity",
                title="Tồn kho",
                status="verified",
                body=("Chặn số âm. Áp dụng khi nhập kho." if k == "a" else "PRIVATE"),
                feature_codes=["RECEIVE"] if k == "a" else [],
                evidence="test",
                files=["api/Stock.php"],
            ),
        )
    store.save(
        "a",
        Note(
            kind="bug",
            module="client",
            key="replay",
            title="Tồn kho",
            status="fixed",
            body="Gửi hai lần.\n## Nguyên nhân\nDuplicate\n## Cách sửa\nUse request_uuid",
            evidence="Replay twice",
            files=["client/in.js"],
            revision="abc1234",
            feature_codes=["RECEIVE", "WAREHOUSE"],
        ),
    )
    store.save(
        "a",
        Note(
            kind="flow",
            key="legacy",
            title="Legacy",
            body="Tồn kho",
            files=["api/Stock.php"],
        ),
    )
    store.close()
    headers = {
        "Accept": "application/json, text/event-stream",
        "Authorization": "Bearer " + auth_env["MCP_TOKEN1"],
    }
    with TestClient(create_app(tmp_path), base_url=BASE, headers=headers) as client:
        yield client


def test_mcp_scope_and_regression(site):
    pack = text(
        site, task="tồn kho", feature="/receive", changed_files=["client/in.js"]
    )
    assert "Related: ACCOUNTING" in pack and "GONE" not in pack
    assert "RECHECK" in pack and "@abc1234" in pack
    assert "Chặn số âm" in pack and "Use request_uuid" in pack
    assert pack.count("bug/replay") == 1
    assert "legacy" not in pack and "PRIVATE" not in pack
    api = text(site, feature="WAREHOUSE", module="api")
    assert "rule/quantity" in api and "bug/" not in api
    assert "flow/legacy" in text(site, feature="unclassified")
    assert "No matches" in text(site, task="zqzz123")
    bugs = text(site, "check_regression", files=["client/in.js"])
    assert "Replay twice" in bugs and "rule/" not in bugs
    assert "No matches" in text(site, "check_regression", files=["api/Stock.php"])
    for method in ["get_context", "check_regression", "checkpoint"]:
        assert rpc(
            site,
            method,
            project="b",
            **({} if method == "checkpoint" else {"task": "tồn kho"}),
        )["isError"]
    for options in [
        {"feature": "INVALID"},
        {"task": "x", "max_tokens": 127},
        {"task": "x", "max_tokens": 8001},
        {"files": ["../bad"]},
        {},
    ]:
        assert rpc(site, "get_context", **options)["isError"]


def test_stats_and_privacy(site, auth_env, tmp_path):
    out = text(site, task="invisible-query-3041", files=["client/in.js"])
    assert "invisible-query" not in out
    assert site.get("/features/demo").status_code == 401
    site.post(
        "/login",
        headers={"origin": BASE},
        data={"username": "reader", "password": auth_env["PASSWORD1"]},
    )
    metrics = site.get("/features/demo").json()["context_stats"]
    assert metrics["calls"] == metrics["hits"] == metrics["bugs"] == 1
    assert metrics["tokens"] == count(out)
    assert site.get("/features/b").status_code == 403
    for path in (tmp_path / "data").glob("memory.db*"):
        assert b"invisible-query-3041" not in path.read_bytes()


def test_checkpoint_isolation(site, auth_env):
    assert rpc(
        site, "checkpoint", action="save", done="password=unsafe", next_step="try"
    )["isError"]
    text(site, "checkpoint", action="save", done="trace", next_step="verify")
    assert "verify" in text(site, "checkpoint")
    site.headers["authorization"] = "Bearer " + auth_env["MCP_TOKEN"]
    assert "No checkpoint" in text(site, "checkpoint")
    site.headers["authorization"] = "Bearer " + auth_env["MCP_TOKEN1"]
    text(site, "checkpoint", action="clear")
    assert "No checkpoint" in text(site, "checkpoint")


def test_checkpoint_expiry(tmp_path):
    store = Store(tmp_path)
    checkpoint(store, "demo", "a", "save", "old", "next")
    with store.db:
        store.db.execute("UPDATE checkpoints SET expires=?", (int(time.time()) - 1,))
    assert checkpoint(store, "demo", "a", "get") == "No checkpoint."
    store.close()


@pytest.mark.parametrize("budget", [128, 160, 320, 1200, 8000])
def test_text_budget_and_fidelity(site, budget):
    for i in range(6):
        note = {
            "key": f"case-{i}",
            "title": "Kiểm thử 🇻🇳",
            "kind": "rule",
            "body": "Đa ngôn ngữ 🚀 日本語 <|endoftext|> " * 180,
        }
        assert not rpc(site, "save", note=note)["isError"]
    output = text(site, task="kiểm thử", max_tokens=budget)
    assert "rule/" in output and "�" not in output
    assert count(output) <= budget


def test_benchmark_preserves_answers(site, auth_env, tmp_path):
    store = Store(tmp_path)
    cases = seed(store)
    store.close()
    site.headers["authorization"] = "Bearer " + auth_env["MCP_TOKEN"]
    totals = measure(site, cases, 1200, False)["totals"]
    assert totals["context"]["facts"] == totals["context"]["expected"] == 17
    assert totals["context"]["text"] < totals["search+1"]["text"]


def test_confirmed_rules_and_exact_files(tmp_path):
    store = Store(tmp_path)
    store.save(
        "demo",
        Note(
            kind="rule",
            key="first",
            title="Stock",
            body="Keep quantity. Only for receipt stock.",
            files=["api/items.php"],
        ),
    )
    store.save("demo", Note(kind="rule", key="other", title="Stock", body="Irrelevant"))
    assert "Keep quantity" in build_context(store, "demo", task="receipt stock")
    assert "other" not in build_context(store, "demo", task="receipt stock")
    assert "first" in build_context(store, "demo", files=["api/items.php"])
    store.close()


def test_cover_distinct_keywords(tmp_path):
    store = Store(tmp_path)
    store.save(
        "demo",
        Note(
            kind="architecture",
            key="routing",
            title="System",
            body="Dispatch from gateway.\nDispatch to workers.\nTimeout after 15 seconds.",
        ),
    )
    output = build_context(store, "demo", task="dispatch timeout")
    assert "Dispatch" in output and "15 seconds" in output
    store.close()
