import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import guide, metering, ruleset
from .gateway import discover, invoke


def server(hub, folder, port, engine=None):
    token = secrets.token_urlsafe(32)

    class UI(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, body, code=200):
            html = isinstance(body, bytes)
            if not html:
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header(
                "Content-Type",
                ("text/html" if html else "application/json") + "; charset=utf-8",
            )
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/" or self.headers.get("Host") != host:
                return self.respond({}, 403)
            self.respond(Path(__file__).with_name("index.html").read_bytes())

        def do_POST(self):
            if (
                self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.headers.get("X-Hub") != token
            ):
                return self.respond({}, 403)
            try:
                n = int(self.headers["Content-Length"])
                if not 0 < n <= 64000:
                    return self.respond({}, 413)
                d = json.loads(self.rfile.read(n))
                op = self.path.strip("/")
                if op == "discover":
                    return self.respond(dict(ids=discover(hub, d["id"])))
                if op == "report":
                    if not engine:
                        return self.respond({}, 404)
                    return self.respond(metering.collect(engine, hub.project))
                if op == "probe":
                    mid = d["id"]
                    invoke(
                        hub,
                        mid,
                        hub.state()["models"][mid],
                        "probe",
                        'Return exactly {"ok":true}',
                    )
                elif op == "ruleset":
                    ruleset.change(folder, d["name"], d["on"] is True)
                elif op != "state":
                    hub.change(op, d)
                result = dict(**hub.state(), folder=folder.name)
                result["rulesets"] = ruleset.overview(folder)
                if engine:
                    result["guide"] = guide.tasks(engine, hub.project)
            except ValueError as exc:
                return self.respond(dict(error=str(exc)[:160]), 400)
            except Exception:
                return self.respond(
                    dict(error="Invalid request or unavailable service"), 400
                )
            self.respond(result)

    http = ThreadingHTTPServer(("127.0.0.1", port), UI)
    host = f"127.0.0.1:{http.server_port}"
    return http, f"http://{host}/#{token}"


def serve(hub, folder, port, engine=None):
    http, url = server(hub, folder, port, engine)
    with http:
        print("DevAgent: hướng dẫn, task và provider. Mở link này trong trình duyệt, Ctrl+C để đóng.\n" + url, flush=True)
        http.serve_forever()
