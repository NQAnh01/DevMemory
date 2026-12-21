from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.store import Note, Store


@pytest.fixture()
def memory(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  a: {name: One, roots: [/code/api, /code/ui]}\n  b: {name: Two, roots: [/code/api/sub]}"
    )
    store = Store(tmp_path)
    yield store
    store.close()


def bug(title="Đơn hàng bị trừ tồn kho hai lần"):
    return Note(
        kind="bug",
        key="duplicate",
        title=title,
        body="Hai worker cùng xử lý.",
        status="open",
    )


def test_scope(memory):
    assert memory.identify("/code/api/sub/test") == "b"
    assert memory.identify("/code/ui") == "a"
    with pytest.raises(ValueError):
        memory.identify("/code/api2")
    memory.save("a", bug())
    assert memory.search("a", "don hang")["items"][0]["key"] == "duplicate"
    assert not memory.search("b", "don hang")["items"]
    with pytest.raises(ValueError):
        memory.search("../a", "x")


def test_status_before_result_limit(memory):
    memory.save(
        "a",
        Note(
            kind="bug",
            key="resolved",
            title="Inventory",
            body="Checked",
            status="fixed",
            evidence="Tested",
        ),
    )
    for i in range(51):
        memory.save("a", bug("Inventory").model_copy(update={"key": f"open-{i}"}))

    for query in ("", "inventory"):
        result = memory.search(
            "a", query, "bug", semantic=False, limit=50, status="fixed"
        )
        assert [item["key"] for item in result["items"]] == ["resolved"]
        assert not memory.search("b", query, "bug", status="fixed")["items"]


@pytest.mark.parametrize("kind", ["bug", "flow", "architecture", "rule"])
def test_web_status_filter(memory, auth_env, kind):
    statuses = ("open", "fixed") if kind == "bug" else ("draft", "verified")
    for status in statuses:
        memory.save(
            "a",
            Note(
                kind=kind,
                key=status,
                title="Inventory",
                body="Checked",
                status=status,
                evidence="Tested",
            ),
        )

    origin = "http://127.0.0.1:8765"
    with TestClient(create_app(memory.root), base_url=origin) as client:
        client.post(
            "/login",
            data={"username": "reader", "password": auth_env["PASSWORD1"]},
            headers={"Origin": origin},
        )
        assert 'id="status-filter"' in client.get("/").text
        data = {"project": "a", "kind": kind, "semantic": False}
        assert len(client.post("/search", json=data).json()["items"]) == 2
        for status in statuses:
            for query in ("", "inventory"):
                params = {**data, "query": query, "status": status}
                result = client.post("/search", json=params).json()
                assert [item["status"] for item in result["items"]] == [status]
                assert result["counts"][kind] == 2
        invalid = "verified" if kind == "bug" else "open"
        for args in (
            {"status": invalid},
            {"status": "unknown"},
            {"kind": None, "status": statuses[0]},
        ):
            assert client.post("/search", json={**data, **args}).status_code == 422


def test_dashboard_relevance_and_paging(memory, auth_env):
    for i in range(83):
        memory.save(
            "a",
            bug("Đơn hàng QR 123").model_copy(update={"key": f"qr-{i}"}),
        )
    memory.save("a", bug("Đơn hàng 1234"))
    memory.save("b", bug("Đơn hàng QR 123"))
    origin = "http://127.0.0.1:8765"
    with TestClient(create_app(memory.root), base_url=origin) as client:
        client.post(
            "/login",
            data={"username": "reader", "password": auth_env["PASSWORD1"]},
            headers={"Origin": origin},
        )

        def search(query, page=1):
            data = {
                "project": "a",
                "kind": "bug",
                "status": "open",
                "query": query,
                "page": page,
            }
            return client.post("/search", json=data).json()

        for query, total in [("", 84), ("don hang QR", 83), ("đơn 123", 83)]:
            results = [search(query, page) for page in (1, 2, 3)]
            assert all(r["pages"] == 3 and r["total"] == total for r in results)
            assert [len(r["items"]) for r in results] == [40, 40, total - 80]
            assert len({n["key"] for r in results for n in r["items"]}) == total
            assert search(query, 999)["items"] == results[-1]["items"]
        for query in ("QR zzzzzz", "***", "1234 QR"):
            assert search(query)["total"] == 0
        assert search("Đơn hàN")["total"] == 84
        assert search("don", 2)["counts"] == {"bug": 84}
        assert (
            client.post("/search", json={"project": "a", "page": 0}).status_code == 422
        )


def test_filtered_markdown_export(memory, auth_env):
    for i in range(43):
        memory.save("a", bug("Đơn hàng QR").model_copy(update={"key": f"case-{i}"}))
    memory.save("a", bug("Unrelated"))
    memory.save("b", bug("Đơn hàng QR private"))
    body = "A" * 350 + "\n\n**Nội dung cuối**"
    memory.save(
        "a",
        Note(
            kind="bug",
            key="solved",
            title="Đơn hàng QR fixed",
            status="fixed",
            body=body,
            module="api",
            evidence="Đã kiểm thử",
            revision="123abcd",
            files=["src/Order.php"],
        ),
    )
    memory.save(
        "a", Note(kind="flow", key="other", title="Đơn hàng QR flow", body="Other")
    )
    origin = "http://127.0.0.1:8765"
    with TestClient(create_app(memory.root), base_url=origin) as client:
        data = {"project": "a", "query": "don hang qr", "kind": "bug", "status": "open"}
        assert client.post("/export", json=data).status_code == 401
        client.post(
            "/login",
            data={"username": "reader", "password": auth_env["PASSWORD1"]},
            headers={"Origin": origin},
        )
        assert client.post("/export", json={**data, "project": "b"}).status_code == 403
        assert (
            client.post("/export", json={**data, "status": "verified"}).status_code
            == 422
        )
        assert client.post("/export", json={**data, "query": "zzz"}).status_code == 204
        response = client.post("/export", json={**data, "page": 2})
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/markdown")
        assert (
            'attachment; filename="devmemory-a-bug-open-'
            in response.headers["content-disposition"]
        )
        assert response.headers["cache-control"] == "no-store"
        assert "43 notes" in response.text
        assert response.text.count("\n## ") == 43
        assert all(f"`case-{i}`" in response.text for i in range(43))
        assert not any(
            s in response.text for s in ["private", "Unrelated", "fixed", "flow"]
        )
        assert client.post("/export", json={"project": "a"}).text.count("\n## ") == 46
        client.cookies.set("dm_language", "vi")
        fixed = client.post("/export", json={**data, "status": "fixed"}).text
        assert fixed.count("\n## ") == 1
        for value in (
            "Đã sửa",
            "1 ghi chú",
            "`api`",
            body,
            "Đã kiểm thử",
            "src/Order.php",
            "123abcd",
        ):
            assert value in fixed


def test_export_snapshot(memory):
    first = memory.save("a", bug("Before"))
    memory.save("a", bug("Newest").model_copy(update={"key": "newest"}))
    total, rows = memory.export_rows("a", "", None, None, False)
    memory.save("a", bug("After"), first["hash"])
    assert total == 2
    assert [row["title"] for row in rows] == ["Newest", "Before"]


def test_dashboard_excerpt(memory):
    memory.save(
        "a",
        Note(
            kind="flow",
            key="export",
            title="Export",
            body="Intro. " * 100 + "Chuyển đơn hàng sang kho khác.",
            files=["app/ExportService.php"],
        ),
    )
    for query, expected in [
        ("chuyen", "Chuyển đơn"),
        ("exportservice", "ExportService.php"),
    ]:
        result = memory.search_page("a", query, "", False, page=1)
        assert expected in result["items"][0]["excerpt"]


def test_external_edits(memory):
    result = memory.save("a", bug())
    file = memory.vault / result["path"]
    file.write_text(file.read_text() + "\nObsidian edit")
    with pytest.raises(ValueError):
        memory.save("a", bug(), result["hash"])
    assert memory.search("a", "obsidian")["items"]
    memory.sync("a", True)
    assert len(memory.search("a", "obsidian")["items"]) == 1
    file.unlink()
    assert not memory.search("a", "obsidian")["items"]


def test_duplicate_and_update(memory):
    first = memory.save("a", bug())
    with pytest.raises(ValueError):
        memory.save("a", bug())
    new = memory.save("a", bug("New title"), first["hash"])
    assert new["hash"] != first["hash"]
    assert not memory.search("a", "kho")["items"]


def test_invalid(memory):
    with pytest.raises(ValueError):
        bug("api_key=placeholder")
    with pytest.raises(ValueError):
        Note(kind="bug", key="b", title="Bug", status="fixed", body="Untested")
    with pytest.raises(ValueError):
        Note(kind="prompt", key="b", title="No", body="No")
    folder = memory.folder("a", "bug")
    folder.mkdir(parents=True)
    (folder / "x.md").symlink_to(memory.root / "config/projects.yaml")
    assert len(memory.sync("a")) == 1


def test_web(memory, auth_env):
    with TestClient(create_app(memory.root), base_url="http://127.0.0.1:8765") as c:
        login = c.post(
            "/login",
            data={"username": "owner", "password": auth_env["ROOT_PASSWORD"]},
            headers={"origin": "http://127.0.0.1:8765"},
        )
        assert login.status_code == 200 and "Knowledge base" in c.get("/").text
        assert c.get("/health", headers={"Host": "evil.example"}).status_code == 403
        assert (
            c.post(
                "/search",
                headers={"Origin": "https://evil.example"},
                json={"project": "a"},
            ).status_code
            == 403
        )
        memory.save("b", bug())
        assert c.post("/search", json={"project": "b"}).json()["open"] == 1
        assert c.get("/notes/b/bug/duplicate").json()["title"] == bug().title


@pytest.mark.skipif(
    not Path("models/model_quantized.onnx").exists(),
    reason="Download E5 for integration test",
)
def test_semantic_and_idle(memory):
    memory.encoder.folder = Path("models")
    memory.encoder.idle = 2
    memory.save("a", bug())
    memory.save(
        "a",
        Note(
            kind="bug",
            key="other",
            title="Other",
            body="Fixed",
            status="fixed",
            evidence="Tested",
        ),
    )
    memory.save("b", bug("Chỉ dành cho B"))
    result = memory.search("a", "lượng hàng hóa giảm bất thường", "bug", status="open")
    assert result["mode"] == "hybrid" and result["pending"] == 0
    assert [n["title"] for n in result["items"]] == [bug().title]
    memory.save("a", bug("Trừ kho").model_copy(update={"key": "second"}))
    page = memory.search_page("a", "tru kho", "bug", True, page=1)
    assert page["mode"] == "hybrid"
    total, rows = memory.export_rows("a", "tru kho", "bug", None, True)
    assert total == 2
    assert [row["key"] for row in rows] == [n["key"] for n in page["items"]]
    assert {n["key"] for n in page["items"]} == {"duplicate", "second"}
    assert memory.search_page("a", "xyznotfound", "", True, page=1)["total"] == 0
    memory.encoder.proc.join(timeout=20)
    assert memory.encoder.state == "sleeping"


def test_mcp(memory, auth_env):
    with TestClient(
        create_app(memory.root), base_url="http://127.0.0.1:8765"
    ) as client:
        client.headers["Authorization"] = "Bearer " + auth_env["MCP_TOKEN"]

        def rpc(name, args):
            response = client.post(
                "/mcp",
                headers={"Accept": "application/json, text/event-stream"},
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": "memory_" + name, "arguments": args},
                },
            )
            assert response.status_code == 200
            result = response.json()["result"]
            assert not result["isError"], result
            return result["structuredContent"]

        assert rpc("get_project", {"workspace": "/code/api"})["project"] == "a"
        saved = rpc("save", {"project": "a", "note": bug().model_dump()})
        rpc(
            "resolve_bug",
            {
                "project": "a",
                "key": "duplicate",
                "expected_hash": saved["hash"],
                "cause": "Race",
                "fix": "Lock",
                "tests": "Passed",
            },
        )
        assert (
            rpc("get", {"project": "a", "kind": "bug", "key": "duplicate"})["status"]
            == "fixed"
        )
        assert rpc("search", {"project": "b", "query": "kho"})["items"] == []
        assert rpc("reindex", {"project": "a"})["pending"] == 1
        assert rpc("check_stale", {"project": "a", "changed_files": []})["review"] == []
