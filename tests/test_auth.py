import secrets

import pytest
from fastapi.testclient import TestClient

from app.auth import Auth, read_settings
from app.main import create_app

URL = "http://127.0.0.1:8765"
NOTE = {"kind": "flow", "title": "Tạo phiếu", "key": "create", "body": "Tạo bản nháp."}


@pytest.fixture()
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  a: {name: Accessible, roots: [/alpha]}\n  b: {name: HiddenProject, roots: [/beta]}"
    )
    return tmp_path


@pytest.fixture()
def client(root):
    with TestClient(create_app(root), base_url=URL, follow_redirects=False) as c:
        yield c


def login(client, env, suffix="1", origin=URL):
    return client.post(
        "/login",
        headers={"Origin": origin},
        data={
            "username": env["USER" + suffix if suffix else "ROOT_USER"],
            "password": env["PASSWORD" + suffix if suffix else "ROOT_PASSWORD"],
        },
    )


def tool(c, token, method, **arguments):
    response = c.post(
        "/mcp",
        headers={
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "memory_" + method, "arguments": arguments},
        },
    )
    assert response.status_code == 200
    return response.json()["result"]


def test_missing_config_and_bad_settings(auth_env):
    for changes in [
        {"ROOT_USER": ""},
        {"ROOT_PASSWORD": "short"},
        {"USER1": "OWNER"},
        {"PASSWORD12": ""},
        {"USER2": "incomplete"},
        {"PROJECTS1": "../a"},
        {"MCP_TOKEN1": auth_env["MCP_TOKEN"]},
        {"PUBLIC_ORIGIN": "http://private.example"},
    ]:
        with pytest.raises(ValueError):
            Auth({**auth_env, **changes})


def test_numbered_accounts(root):
    file = root / ".env"
    file.write_text(
        "user37=third\npassword37=" + secrets.token_hex(20) + "\nprojects37=a,b\n"
    )
    user = Auth(read_settings(root)).accounts["third"]
    assert user.allows("a") and user.allows("b") and not user.allows("extra")
    with file.open("a") as f:
        f.write("USER37=other\n")
    with pytest.raises(ValueError):
        read_settings(root)


def test_anonymous(client):
    assert client.get("/").headers["location"] == "/login"
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/login").status_code == 200
    assert client.get("/notes/a/flow/create").status_code == 401
    assert client.post("/search", json={"project": "a"}).status_code == 401
    assert (
        client.post(
            "/notes", headers={"Origin": URL}, json={"project": "a", "note": NOTE}
        ).status_code
        == 401
    )
    for path in ["/mcp", "/mcp/"]:
        assert client.post(path).status_code == 401
        assert (
            client.post(path, headers={"Authorization": "Bearer invalid"}).status_code
            == 401
        )


def test_login_logout(client, auth_env):
    assert (
        login(client, auth_env, origin="https://elsewhere.invalid").status_code == 403
    )
    assert client.post("/login", data={"username": "reader"}).status_code == 403
    response = login(client, auth_env)
    assert response.status_code == 303
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "samesite=strict" in response.headers["set-cookie"].lower()
    old = client.cookies["devmemory"]
    assert client.get("/").headers["cache-control"] == "no-store"
    assert client.post("/mcp").status_code == 401
    assert client.post("/logout").status_code == 403
    assert client.post("/logout", headers={"Origin": URL}).status_code == 303
    client.cookies.set("devmemory", old)
    assert client.get("/").status_code == 303


def test_expiry(client, auth_env):
    login(client, auth_env)
    auth = client.app.state.auth
    key = auth.digest(client.cookies["devmemory"])
    auth.sessions[key] = (auth.accounts["reader"], 0)
    assert client.get("/").status_code == 303


def test_throttle(client, auth_env):
    for _ in range(10):
        assert login(client, dict(auth_env, PASSWORD1="wrong")).status_code == 401
    assert login(client, auth_env).status_code == 429


def test_permissions(client, auth_env):
    login(client, auth_env)
    home = client.get("/").text
    assert "Accessible" in home and "HiddenProject" not in home

    def save(project, token=""):
        return client.post(
            "/notes",
            headers={"Origin": URL},
            json={"project": project, "note": NOTE, "expected_hash": token},
        )

    assert save("b").status_code == 403
    assert client.post("/search", json={"project": "b"}).status_code == 403
    assert client.get("/notes/b/flow/create").status_code == 403
    assert (
        client.post(
            "/notes",
            headers={"Origin": "http://other.example"},
            json={"project": "a", "note": NOTE},
        ).status_code
        == 403
    )
    saved = save("a").json()
    assert save("a").status_code == 409
    assert save("a", saved["hash"]).status_code == 200
    assert client.get("/notes/a/flow/create").json()["title"] == NOTE["title"]
    login(client, auth_env, "12")
    assert "Accessible" not in client.get("/").text
    assert save("a").status_code == 403
    login(client, auth_env, "")
    assert "HiddenProject" in client.get("/").text and save("b").status_code == 200


def test_mcp_isolation(client, auth_env):
    token = auth_env["MCP_TOKEN1"]
    assert not tool(client, token, "save", project="a", note=NOTE)["isError"]
    assert not tool(client, token, "get_project", workspace="/alpha")["isError"]
    assert tool(client, token, "get_project", workspace="/beta")["isError"]
    assert tool(client, token, "reindex", project="a")["isError"]
    for name, params in {
        "save": {"note": NOTE},
        "get": {"kind": "flow", "key": "create"},
        "search": {"query": "anything"},
        "check_stale": {"changed_files": []},
        "resolve_bug": {
            "key": "demo",
            "expected_hash": "",
            "cause": "test",
            "fix": "tested",
            "tests": "ok",
        },
        "reindex": {},
    }.items():
        result = tool(client, token, name, project="b", **params)
        assert result["isError"] and "quyền" in result["content"][0]["text"]
    assert not tool(client, auth_env["MCP_TOKEN"], "save", project="b", note=NOTE)[
        "isError"
    ]
    assert tool(client, token, "get", project="b", key="create", kind="flow")["isError"]


def test_https_origin(root, monkeypatch, auth_env):
    origin = "https://memory.example.org"
    monkeypatch.setenv("PUBLIC_ORIGIN", origin)
    with TestClient(create_app(root), base_url=origin, follow_redirects=False) as c:
        response = login(c, auth_env, origin=origin)
        assert "__Host-devmemory=" in response.headers["set-cookie"]
        assert "Secure" in response.headers["set-cookie"]
        assert c.get("/").status_code == 200
        assert not tool(c, auth_env["MCP_TOKEN1"], "get_project", workspace="/alpha")[
            "isError"
        ]
        assert c.get("http://memory.example.org/login").status_code == 403
        assert (
            c.get(
                "http://memory.example.org/login",
                headers={"X-Forwarded-Proto": "https"},
            ).status_code
            == 200
        )
        assert c.get(URL + "/health").status_code == 200
        assert c.get(URL + "/login").status_code == 403


@pytest.mark.parametrize(
    "cookie,lang,title,error,kind,roles",
    [
        (
            None,
            "en",
            "Sign in",
            "Incorrect username or password.",
            "All types",
            "Permissions",
        ),
        (
            "vi",
            "vi",
            "Đăng nhập",
            "Tên đăng nhập hoặc mật khẩu không đúng.",
            "Tất cả loại",
            "Phân quyền",
        ),
        (
            "unknown",
            "en",
            "Sign in",
            "Incorrect username or password.",
            "All types",
            "Permissions",
        ),
    ],
)
def test_language_preference(client, auth_env, cookie, lang, title, error, kind, roles):
    client.headers["Accept-Language"] = "vi-VN,vi"
    if cookie:
        client.cookies.set("dm_language", cookie)
    page = client.get("/login").text
    assert f'<html lang="{lang}">' in page
    assert f"<h1>{title}</h1>" in page
    assert "data-lang=" in page
    assert client.get("/static/language.js").status_code == 200
    assert client.get("/static/controls.css").status_code == 200
    failed = login(client, {**auth_env, "PASSWORD1": "wrong"})
    assert failed.status_code == 401 and error in failed.text
    assert login(client, auth_env, "").status_code == 303
    dashboard = client.get("/").text
    assert kind in dashboard and "Accessible" in dashboard
    assert roles in client.get("/settings").text
