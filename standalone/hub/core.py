"""Per-project policy and shared provider registry. No prompts or credentials in SQLite."""

import json
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.safety import clean
from app.workflow.engine import require

TYPESAFE = "https://api.typesafe.ai/v1"
# Official CLIs using their own existing sign-in. DevAgent never reads those credentials.
CLIS = {"cli:codex": "codex", "cli:antigravity": "antigravity", "cli:opencode": "opencode"}
ROLES = [
    "explorer",
    "analyst",
    "architect",
    "planner",
    "splitter",
    "test_writer",
    "developer",
    "backend",
    "frontend",
    "tester",
    "reviewer",
    "verifier",
    "documentation",
]
CODERS = {"developer", "backend", "frontend"}


class Schema(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class Model(Schema):
    name: str = Field(pattern=r"^[\w .()-]{1,48}$")
    base: str = Field(max_length=300)
    model: str = Field(pattern=r"^[a-zA-Z0-9_./:@+-]{1,160}$")
    env: str = Field(default="", pattern=r"^(DEVAGENT_[A-Z0-9_]+|TYPESAFE_API_KEY)?$")
    free: bool = False
    input: float = Field(default=0, ge=0, le=10000)
    output: float = Field(default=0, ge=0, le=10000)
    rpm: int = Field(default=5, ge=1, le=10000)
    limit: int = Field(default=2048, ge=64, le=32768)


class Policy(Schema):
    jev: str = ""
    enabled: bool = False
    daily: float = Field(default=0, ge=0, le=10000)
    routes: dict[str, list[str]] = Field(default_factory=dict)


def parse(schema, body):
    try:
        return schema.model_validate(body)
    except ValidationError:
        raise ValueError(
            "Invalid settings. Check names, numbers and DEVAGENT_ variable."
        ) from None


def validate(m):
    if m.base in CLIS:
        require(m.free and not m.env and not (m.input or m.output), "CLI sign-in needs no key and must be confirmed free")
        return
    u = urlsplit(m.base)
    require(
        u.hostname
        and not (u.username or u.password or u.query or u.fragment)
        and re.fullmatch(r"https?://[a-zA-Z0-9.:\[\]-]+(/[a-zA-Z0-9_.~-]+)*/?", m.base),
        "Invalid API base URL",
    )
    require(
        u.scheme == "https" or u.hostname in {"127.0.0.1", "localhost", "::1"},
        "HTTPS required except localhost",
    )
    require(
        (m.free and not (m.input or m.output))
        or (not m.free and m.input + m.output > 0),
        "Check pricing",
    )
    clean(m.base)
    require(
        m.env != "TYPESAFE_API_KEY" or m.base == TYPESAFE, "TypeSafe key only for Jev"
    )


def vault(mid, secret=None):
    try:
        import keyring

        backend = keyring.get_keyring()
        require(
            backend.__class__.__module__.startswith(
                (
                    "keyring.backends.SecretService",
                    "keyring.backends.macOS",
                    "keyring.backends.kwallet",
                )
            ),
            "OS vault unavailable",
        )
        if secret is None:
            return keyring.get_password("DevAgent", mid)
        if secret:
            keyring.set_password("DevAgent", mid, secret)
        elif keyring.get_password("DevAgent", mid):
            keyring.delete_password("DevAgent", mid)
    except Exception:
        raise ValueError(
            "OS keyring unavailable. Use a DEVAGENT_ environment variable."
        ) from None


def difficulty(state, task):
    t = state["tasks"][task]
    reasons = []
    if state.get("risk") != "low" or state.get("independent"):
        reasons.append("risk")
    if t["needs"] or any(task in x["needs"] for x in state["tasks"].values()):
        reasons.append("dependencies")
    if t["repairs"]:
        reasons.append("repair")
    if len(t["paths"]) > 1:
        reasons.append("multiple paths")
    if len(t["criteria"]) > 3:
        reasons.append("criteria")
    return reasons


class Hub:
    def __init__(self, root, project):
        self.path = root / "data" / "hub.db"
        self.project = project
        with self.db() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY, body TEXT, stored INTEGER, until INTEGER DEFAULT 0, probe TEXT);
            CREATE TABLE IF NOT EXISTS quota(mid TEXT PRIMARY KEY, measured INTEGER, requests INTEGER, tokens INTEGER);
            CREATE TABLE IF NOT EXISTS policies(project TEXT PRIMARY KEY, body TEXT);
            CREATE TABLE IF NOT EXISTS calls(project TEXT, run TEXT, task TEXT, role TEXT, mid TEXT, model TEXT, at INTEGER, status TEXT, sent INTEGER, received INTEGER, cost REAL, ms INTEGER);
            CREATE TABLE IF NOT EXISTS proposals(call_id INTEGER PRIMARY KEY, package TEXT,
                lease_hash TEXT, request_hash TEXT, response_hash TEXT, files_hash TEXT);
            CREATE INDEX IF NOT EXISTS by_time ON calls(at);
            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db
        finally:
            db.close()

    def state(self):
        with self.db() as db:
            models = {
                r["id"]: dict(
                    **json.loads(r["body"]),
                    stored=bool(r["stored"]),
                    until=r["until"],
                    probe=r["probe"],
                )
                for r in db.execute("SELECT * FROM models")
            }
            row = db.execute(
                "SELECT body FROM policies WHERE project=?", (self.project,)
            ).fetchone()
            policy = json.loads(row[0]) if row else Policy().model_dump()
            calls = [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM calls WHERE project=? ORDER BY rowid DESC LIMIT 100",
                    (self.project,),
                )
            ]
            for item in db.execute("SELECT * FROM quota"):
                if item["mid"] in models:
                    models[item["mid"]]["quota"] = dict(item)
            return dict(
                models=models,
                policy=policy,
                roles=ROLES,
                coders=sorted(CODERS),
                calls=calls,
                spent=self.spent(db),
            )

    def summary(self, run):
        with self.db() as db:
            return [
                dict(row)
                for row in db.execute(
                    """
                SELECT role, model, count(*) AS calls, sum(sent) AS input,
                sum(received) AS output, sum(cost) AS usd,
                sum(status NOT LIKE 'ok%') AS pending_or_failed, sum(sent IS NULL) AS missing_usage
                FROM calls WHERE project=? AND run=? GROUP BY role,model ORDER BY min(rowid)
            """,
                    (self.project, run),
                )
            ]

    def spent(self, db):
        return db.execute(
            "SELECT coalesce(sum(cost),0) FROM calls WHERE project=? AND at>=?",
            (self.project, int(time.time()) // 86400 * 86400),
        ).fetchone()[0]

    def change(self, op, data):
        with self.db() as db:
            if op == "policy":
                p = parse(Policy, data)
                registry = {
                    r["id"]: json.loads(r["body"])
                    for r in db.execute("SELECT * FROM models")
                }
                ids = {k for k, m in registry.items() if m["base"] != TYPESAFE}
                require(
                    not p.jev or p.jev in registry and p.jev not in ids,
                    "Invalid Jev model",
                )
                for role, pair in p.routes.items():
                    require(
                        role in CODERS or pair == pair[:1] + [""],
                        "Only code roles support a second model",
                    )
                    require(
                        role in ROLES and len(pair) == 2 and set(pair) <= ids | {""},
                        "Invalid route",
                    )
                db.execute(
                    "INSERT OR REPLACE INTO policies VALUES(?,?)",
                    (self.project, p.model_dump_json()),
                )
                return
            mid = data.get("id", "")
            old = db.execute("SELECT * FROM models WHERE id=?", (mid,)).fetchone()
            require(not mid or old, "Unknown model")
            db.execute("DELETE FROM quota WHERE mid=?", (mid,))
            if op == "delete":
                require(old, "Unknown model")
                require(
                    not any(
                        mid in r[0] for r in db.execute("SELECT body FROM policies")
                    ),
                    "Remove assignments from all projects before deletion",
                )
                if old["stored"]:
                    vault(mid, "")
                db.execute("DELETE FROM models WHERE id=?", (mid,))
                return
            require(op == "save", "Unknown action")
            m = parse(Model, data["model"])
            m.base = m.base.rstrip("/")
            validate(m)
            secret = data.get("secret", "")
            require(not secret or m.base not in CLIS, "CLI sign-in needs no key and must be confirmed free")
            require(
                isinstance(secret, str)
                and not (secret and m.env)
                and not re.search(r"[\s\x00]", secret),
                "Use one credential source",
            )
            mid = mid or uuid.uuid4().hex
            stored = bool(old and old["stored"])
            if old and json.loads(old["body"]) != m.model_dump():
                if (
                    stored
                    and json.loads(old["body"])["base"] != m.base
                    and not secret
                    and not m.env
                ):
                    raise ValueError("Re-enter key for new endpoint")
                # Changing destination, pricing or model revokes previous routing consent.
                for row in db.execute("SELECT * FROM policies").fetchall():
                    p = json.loads(row["body"])
                    if p.get("jev") == mid:
                        p["jev"] = ""
                    for pair in p["routes"].values():
                        for i, value in enumerate(pair):
                            if value == mid:
                                pair[i] = ""
                    db.execute(
                        "UPDATE policies SET body=? WHERE project=?",
                        (json.dumps(p), row["project"]),
                    )
            if secret:
                vault(mid, secret)
                stored = True
            elif stored and m.env:
                vault(mid, "")
                stored = False
            db.execute(
                "INSERT INTO models(id,body,stored) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body,stored=excluded.stored,probe=NULL",
                (mid, m.model_dump_json(), stored),
            )

    def route(self, role, hard=False, override="", free_only=False):
        state = self.state()
        p = state["policy"]
        if not p["enabled"]:
            return []
        easy, complex_id = p["routes"].get(role, ["", ""])
        if role not in CODERS:
            require(not override and not hard, "Fixed role cannot be routed")
            if not easy:
                return []
            require(
                easy in state["models"], "Fixed model was deleted. Reconfigure role"
            )
            require(
                state["models"][easy]["free"] or (p["daily"] and not free_only),
                "Fixed model blocked by budget or free-only",
            )
            return [(easy, state["models"][easy])]
        options = [complex_id] if hard else [easy, complex_id]
        if override:
            require(override in (easy, complex_id), "Model not allowed for role")
            options = [override]
        ids = [
            i
            for i in dict.fromkeys(options)
            if i in state["models"]
            and (state["models"][i]["free"] or (p["daily"] and not free_only))
        ]
        if not hard and not override:
            ids.sort(key=lambda i: not state["models"][i]["free"])
            if not easy:
                return []
        return [(i, state["models"][i]) for i in ids]
