import json
import secrets
import sqlite3
import tarfile

import pytest
from fastapi.testclient import TestClient

from app.cloud import prepare
from app.main import create_app
from app.team import remote_key

URL = "http://127.0.0.1:8765"
ORIGIN = {"Origin": URL}
MARKER = {"version": 1, "project": "ttd", "module": "api"}
NOTE = {
    "kind": "flow",
    "key": "api-note",
    "title": "Phiếu",
    "body": "Draft",
    "module": "api",
}


@pytest.fixture()
def site(tmp_path, monkeypatch):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  erp: {name: ERP, roots: [/legacy]}\n  other: {name: Other}"
    )
    monkeypatch.setenv(
        "DM_PROJECT_LABELS", json.dumps({"erp": {"name": "TTD", "id": "ttd"}})
    )
    monkeypatch.setenv("PROJECTS1", "erp")
    return tmp_path


def open_site(site):
    return TestClient(create_app(site), base_url=URL, follow_redirects=False)


def login(c, user, password):
    return c.post(
        "/login", headers=ORIGIN, data={"username": user, "password": password}
    ).status_code


def admin(c, env):
    assert login(c, env["ROOT_USER"], env["ROOT_PASSWORD"]) == 303


def change(c, action, status=200, **kw):
    r = c.post("/team/" + action, headers=ORIGIN, json=kw)
    assert r.status_code == status, (action, r.status_code)
    if status == 200:
        return r.json()


def rpc(c, token, name, error=False, **args):
    r = c.post(
        "/mcp",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "memory_" + name, "arguments": args},
        },
    )
    if error == 401:
        assert r.status_code == 401
        return
    result = r.json()["result"]
    assert result["isError"] == error, result.get("content", [])[:1]
    return result.get("structuredContent")


def test_alias_markers_and_conflicts(site, auth_env):
    with open_site(site) as c:
        admin(c, auth_env)
        assert "TTD" in c.get("/settings").text
        assert "http://127.0.0.1:8765/mcp" in c.get("/settings").text
        change(
            c,
            "remote",
            project="ttd",
            module="api",
            remote="git@github.com:Org/API.git",
        )
        change(
            c,
            "remote",
            409,
            project="other",
            module="app",
            remote="https://github.com/org/api",
        )
        token = auth_env["MCP_TOKEN1"]
        get = lambda **kw: rpc(c, token, "get_project", **kw)
        assert get(workspace="/legacy/sub")["project"] == "ttd"
        assert get(remote="https://github.com/org/api") == {
            "project": "ttd",
            "module": "api",
        }
        for path in (r"C:\dev\backend", "/Users/test/api", "/home/test/backend", ""):
            assert get(marker=MARKER, workspace=path) == {
                "project": "ttd",
                "module": "api",
            }
        assert get(marker={**MARKER, "module": "client"})["module"] == "client"
        get(error=True, marker={**MARKER, "project": "other"})
        get(error=True, marker={**MARKER, "version": 2}, workspace="/legacy")
        get(
            error=True,
            marker={**MARKER, "module": "client"},
            remote="github.com/org/api",
        )
        get(error=True, marker={**MARKER, "project": "unknown"}, workspace="/legacy")
        get(error=True, workspace="/unknown")
        rpc(c, token, "save", project="ttd", note=NOTE)
        assert (
            rpc(c, token, "get", project="erp", kind="flow", key="api-note")["module"]
            == "api"
        )
        assert (site / "vault/Projects/erp/Flows/api-note.md").exists()
        assert not (site / "vault/Projects/ttd").exists()
        change(c, "unlink", project="ttd", remote="github.com/org/api")
        get(error=True, remote="github.com/org/api")


def test_members_devices_and_restart(site, auth_env):
    pw = secrets.token_hex(16)
    with open_site(site) as c:
        assert c.get("/team").status_code == 401
        assert c.get("/settings").status_code == 303
        admin(c, auth_env)
        assert c.post("/team/project", json={"project": "test"}).status_code == 403
        change(c, "project", project="dev", label="Dev")
        change(c, "project", 409, project="ttd", label="Duplicate")
        change(c, "create", user="Lan", password=pw, project="ttd", role="developer")
        change(c, "role", user="lan", project="dev", role="viewer")
        assert login(c, "lan", pw) == 303
        assert "Other" not in c.get("/settings").text
        change(c, "role", 403, user="lan", project="dev", role="admin")
        change(c, "project", 403, project="b", label="B")
        change(c, "token", 403, label="pc", project="dev", access="write")
        change(c, "token", 403, label="pc", project="other")
        token = change(c, "token", label="pc", project="ttd", access="write")["token"]
        assert token not in c.get("/team").text and token not in c.get("/settings").text
        rpc(c, token, "save", project="ttd", note=NOTE)
        rpc(
            c,
            token,
            "save",
            error=True,
            project="ttd",
            note={**NOTE, "key": "new", "status": "verified", "evidence": "verified"},
        )
        rpc(c, token, "search", project="dev", query="", error=True)
        assert (
            c.post(
                "/notes", headers=ORIGIN, json={"project": "dev", "note": NOTE}
            ).status_code
            == 403
        )
        assert c.post("/search", json={"project": "dev"}).status_code == 200
    db = site / "data/team.db"
    assert pw.encode() not in db.read_bytes() and token.encode() not in db.read_bytes()
    with open_site(site) as c:
        rpc(c, token, "search", project="ttd", query="")
        admin(c, auth_env)
        change(c, "role", user="lan", project="ttd", role="viewer")
        rpc(c, token, "save", project="ttd", note={**NOTE, "key": "more"}, error=True)
        rpc(c, token, "search", project="ttd", query="")
        change(c, "role", user="lan", project="ttd", role="remove")
        rpc(c, token, "search", project="ttd", query="", error=401)
        change(c, "disable", user="lan")
        assert login(c, "lan", pw) == 401
        change(c, "enable", user="lan")
        new = secrets.token_hex(16)
        change(c, "reset", user="lan", password=new)
        assert login(c, "lan", pw) == 401 and login(c, "lan", new) == 303
        change(c, "password", password=pw, current=new)
        assert c.get("/settings").status_code == 303
        assert login(c, "lan", pw) == 303


def test_project_admin_and_revoke(site, auth_env):
    pw = secrets.token_hex(16)
    with open_site(site) as c:
        admin(c, auth_env)
        for name, role in (("lead", "admin"), ("dev", "viewer")):
            change(c, "create", user=name, project="ttd", role=role, password=pw)
        assert login(c, "lead", pw) == 303
        assert "Permissions" in c.get("/settings").text
        change(c, "role", 403, user="lead", project="ttd", role="remove")
        change(c, "role", 403, user="dev", project="other", role="developer")
        change(c, "role", 403, user="dev", project="ttd", role="admin")
        change(c, "role", user="dev", project="ttd", role="developer")
        t = change(c, "token", project="ttd", label="laptop", access="read")["token"]
        rpc(c, t, "save", project="ttd", note=NOTE, error=True)
        device = c.get("/team").json()["devices"][0]["id"]
        assert login(c, "dev", pw) == 303
        change(c, "revoke", 403, device=device)
        assert login(c, "lead", pw) == 303
        change(c, "revoke", device=device)
        rpc(c, t, "search", project="ttd", query="", error=401)
        t = change(c, "token", project="ttd", label="pc", access="write")["token"]
        with sqlite3.connect(site / "data/team.db") as db:
            db.execute("UPDATE devices SET expires=1")
        rpc(c, t, "search", project="ttd", query="", error=401)


def test_upgrade_snapshot(site):
    env = {
        "RAILWAY_VOLUME_MOUNT_PATH": str(site),
        "RAILWAY_PUBLIC_DOMAIN": "example.org",
    }
    (site / "vault").mkdir()
    (site / "vault/demo.md").write_text("before")
    prepare(env)
    (site / "vault/demo.md").write_text("after")
    prepare(env)
    with tarfile.open(site / "backups/before-team-v1.tar.gz") as f:
        assert f.extractfile("vault/demo.md").read() == b"before"
        assert "config/projects.yaml" in f.getnames()


@pytest.mark.parametrize(
    "raw",
    [
        "https://x:secret@example.org/a/b",
        "https://example.org/a/b?private",
        "file:///tmp/repo",
        "github.com/../repo",
    ],
)
def test_unsafe_remote(raw):
    with pytest.raises(ValueError):
        remote_key(raw)


def test_zip_and_approval(site, auth_env):
    import io
    from zipfile import ZipFile

    with open_site(site) as c:
        assert c.get("/bundle/ttd").status_code == 401
        admin(c, auth_env)
        approved = {**NOTE, "status": "verified", "evidence": "Tested"}
        result = rpc(c, auth_env["MCP_TOKEN"], "save", project="ttd", note=approved)
        assert login(c, auth_env["USER1"], auth_env["PASSWORD1"]) == 303
        assert c.get("/bundle/other").status_code == 403
        assert c.get("/bundle/ttd?modules=../bad").status_code == 400
        with ZipFile(io.BytesIO(c.get("/bundle/ttd").content)) as z:
            assert z.namelist() == ["api/.devmemory.json", "client/.devmemory.json"]
            assert json.loads(z.read(z.namelist()[0])) == MARKER
        assert (
            c.post(
                "/notes",
                headers=ORIGIN,
                json={"project": "ttd", "note": NOTE, "expected_hash": result["hash"]},
            ).status_code
            == 403
        )
        rpc(
            c,
            auth_env["MCP_TOKEN1"],
            "save",
            error=True,
            project="ttd",
            note=NOTE,
            expected_hash=result["hash"],
        )
        assert c.get("/notes/ttd/flow/api-note").json()["status"] == "verified"


def test_team_ui_is_scoped_to_browser_role(site, auth_env):
    with open_site(site) as c:
        assert c.get("/static/mark.svg").status_code == 200
        assert c.get("/static/settings.js").status_code == 401
        admin(c, auth_env)
        html = c.get("/settings").text
        assert 'data-pane="members"' in html and 'data-action="create"' in html
        assert 'id="member-q"' in html and 'data-action="role"' in html
        assert 'data-pane="projects"' in html
        assert login(c, auth_env["USER1"], auth_env["PASSWORD1"]) == 303
        html = c.get("/settings").text
        assert 'data-pane="members"' not in html
        assert 'data-action="create"' not in html and 'data-action="role"' not in html
        assert 'data-pane="projects"' not in html
        assert 'data-pane="connect"' in html and 'data-pane="repositories"' in html
        assert "Other" not in html
