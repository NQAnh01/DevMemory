import io
import json
import sys
import threading
from argparse import Namespace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from app.workflow.engine import Engine
from integrations.standalone.hub import gateway, web, worker
from integrations.standalone.hub.core import CODERS, ROLES, TYPESAFE, Hub, difficulty


@pytest.fixture
def hub(tmp_path):
    (tmp_path / "data").mkdir()
    return Hub(tmp_path, "p")


def save(hub, name, base="https://example.org/v1", free=True, **extra):
    hub.change(
        "save",
        dict(
            model=dict(
                name=name,
                base=base,
                model=name,
                free=free,
                input=0 if free else 1,
                output=0 if free else 3,
                **extra,
            )
        ),
    )
    return next(k for k, v in hub.state()["models"].items() if v["name"] == name)


def setup(hub):
    free = save(hub, "basic")
    paid = save(hub, "pro", free=False)
    jev = save(hub, "jev-latest", TYPESAFE)
    hub.change(
        "policy",
        dict(
            enabled=True,
            jev=jev,
            daily=1,
            routes={r: [free, paid if r in CODERS else ""] for r in ROLES},
        ),
    )
    return free, paid, jev


def test_policy(hub, tmp_path):
    free, paid, jev = setup(hub)
    assert not Hub(tmp_path, "another").route("developer")
    assert hub.route("developer")[0][0] == free
    assert hub.route("developer", True)[0][0] == paid
    assert not hub.route("developer", True, free_only=True)
    for r in set(ROLES) - CODERS:
        assert len(hub.route(r)) == 1
        with pytest.raises(ValueError):
            hub.route(r, override=paid)
        with pytest.raises(ValueError):
            hub.change("policy", dict(routes={r: [free, paid]}))
    with pytest.raises(ValueError):
        hub.change("policy", dict(routes={"developer": [jev, paid]}))
    with pytest.raises(ValueError):
        save(hub, "unsafe", base="http://example.org")
    with pytest.raises(ValueError):
        save(hub, "wrong", env="TYPESAFE_API_KEY")
    with pytest.raises(ValueError):
        hub.change("delete", dict(id=free))
    hub.change("policy", dict(enabled=True, routes={"planner": [paid, ""]}))
    with pytest.raises(ValueError):
        hub.route("planner")
    hub.change("delete", dict(id=free))
    assert free not in hub.state()["models"]


def test_code_jev_and_fixed_roles(hub, tmp_path, monkeypatch):
    free, paid, jev = setup(hub)
    engine = Engine(tmp_path)
    r = engine.apply("p", "local-agent", "start", summary="task", data={"mode": "dev"})

    def submit(action="advance", task="", **data):
        nonlocal r
        r = engine.apply(
            "p", "local-agent", action, r["id"], r["version"], "ok", task, data
        )

    requests = []
    confidence = 0.89

    def send(mid, m, path, payload):
        requests.append((mid, path, payload))
        if mid == jev:
            assert path == "/systemone" and "private snippet" not in json.dumps(payload)
            return {
                "answers": {"routing": {"choice": "hard", "confidence": confidence}},
                "usage": {"input_tokens": 50, "output_tokens": 2},
            }
        return {
            "choices": [{"message": {"content": "proposal"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 4},
        }

    monkeypatch.setattr(gateway, "request", send)

    def run(role, lease="", brief="private snippet", **kw):
        monkeypatch.setattr(
            sys, "stdin", io.StringIO(json.dumps(dict(brief=brief, lease=lease)))
        )
        opts = dict(
            action="work",
            run=r["id"],
            task="A" if role in CODERS else "",
            role=role,
            model="",
            difficulty="auto",
            free_only=False,
        )
        return worker(hub, engine, Namespace(**(opts | kw)))

    run("analyst")
    assert [x[0] for x in requests] == [free]
    with pytest.raises(ValueError):
        run("test_writer", difficulty="hard")
    with pytest.raises(ValueError):
        run("tester", brief="password=bad")
    for _ in range(5):
        submit()
    submit(
        tasks=[dict(id="A", goal="edit", criteria=["ok"], paths=["a.py"])], risk="low"
    )
    submit("claim", "A")
    lease = r["tasks"]["A"]["lease"]
    with pytest.raises(ValueError):
        run("developer", "bad")
    assert run("developer", lease)["model"] == "pro"
    assert [x[0] for x in requests] == [free, jev, paid]
    assert lease not in str(requests)
    assert run("developer", lease, free_only=True)["model"] == "basic"
    assert run("developer", lease, model=free)["model"] == "basic"
    assert [x[0] for x in requests[-2:]] == [free, free]
    confidence = 0.4
    low = run("developer", lease)
    assert low["model"] == "basic" and low["jev"]["confidence"] == 0.4
    assert [x[0] for x in requests[-2:]] == [jev, free]
    assert hub.state()["spent"] > 0
    assert "private snippet" not in str(hub.state())
    assert not difficulty(r, "A")
    r["tasks"]["A"]["needs"] = ["B"]
    assert "dependencies" in difficulty(r, "A")


def test_local_provider_and_web(hub, tmp_path, monkeypatch):
    class Provider(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data":[{"id":"free"}]}')

        def do_POST(self):
            assert self.headers["Authorization"] == "Bearer testkey"
            self.send_response(200)
            self.send_header("x-ratelimit-remaining-tokens", "125")
            self.end_headers()
            self.wfile.write(
                json.dumps(
                    dict(data={"choices": [{"message": {"content": '{"ok":true}'}}]})
                ).encode()
            )

    monkeypatch.setenv("DEVAGENT_KEY", "testkey")
    with ThreadingHTTPServer(("127.0.0.1", 0), Provider) as fake:
        threading.Thread(target=fake.serve_forever, daemon=True).start()
        mid = save(
            hub,
            "demo",
            f"http://127.0.0.1:{fake.server_port}/v1",
            env="DEVAGENT_KEY",
            rpm=1,
        )
        assert gateway.discover(hub, mid) == ["free"]
        m = hub.state()["models"][mid]
        assert gateway.invoke(hub, mid, m, "probe", "ping")["answer"] == "Chat + JSON"
        assert hub.state()["models"][mid]["quota"]["tokens"] == 125
        with pytest.raises(ValueError, match="RPM"):
            gateway.invoke(hub, mid, m, "probe", "ping")
        fake.shutdown()
    http, url = web.server(hub, tmp_path, 0)
    origin, token = url.split("/#")
    with http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        with pytest.raises(HTTPError):
            urlopen(Request(origin + "/state", data=b"{}"))
        req = Request(
            origin + "/state", data=b"{}", headers={"Origin": origin, "X-Hub": token}
        )
        assert b"testkey" not in urlopen(req).read()
        http.shutdown()


def test_quota_and_budget(hub, monkeypatch):
    free, paid, _ = setup(hub)

    def busy(*args):
        raise HTTPError("url", 429, "busy", {"Retry-After": "70"}, None)

    monkeypatch.setattr(gateway, "request", busy)
    models = hub.state()["models"]
    with pytest.raises(ValueError, match="429"):
        gateway.invoke(hub, free, models[free], "tester", "test")
    with pytest.raises(ValueError, match="cooling"):
        gateway.invoke(hub, free, models[free], "tester", "test")
    hub.change(
        "policy", dict(enabled=True, daily=0.000001, routes={"planner": [paid, ""]})
    )
    with pytest.raises(ValueError, match="budget"):
        gateway.invoke(hub, paid, models[paid], "planner", "plan")


def test_terminal_without_web(hub, tmp_path, monkeypatch):
    from integrations.standalone.hub.terminal import settings

    def submit(*keys):
        answers = iter((*keys, "0"))
        monkeypatch.setattr("builtins.input", lambda _: next(answers))
        settings(tmp_path, "p", tmp_path)

    submit(
        "4",
        "https://example.org/v1",
        "test-model",
        "Example",
        "y",
        "",
        "n",
        "2",
        "1",
        "y",
    )
    assert hub.state()["policy"]["enabled"]
    assert hub.route("developer")[0][1]["model"] == "test-model"
    assert hub.route("developer", True) == [] and hub.route("planner") == []
    free, paid, jev = setup(hub)
    before = hub.state()["policy"]
    submit("5", "1", "y")
    after = hub.state()["policy"]
    assert hub.route("planner") and hub.route("developer", True)
    assert before["jev"] == after["jev"] == jev
    for role in set(ROLES) - CODERS:
        assert before["routes"][role] == after["routes"][role]
    submit("1", "y")
    assert not hub.route("developer")
