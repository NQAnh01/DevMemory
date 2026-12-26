"""Project-scoped workflow snapshots and append-only activity, committed together."""

import json
import sqlite3
import time
import uuid
from contextlib import closing
from graphlib import CycleError, TopologicalSorter
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from ..safety import clean
from ..tokens import count


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Settings(Model):
    workers: int = Field(ge=1, le=8)
    repairs: int = Field(ge=0, le=5)
    lease_seconds: int = Field(ge=60, le=86400)
    flows: dict[str, list[str]]


def settings():
    cfg = Settings.model_validate(
        yaml.safe_load(Path(__file__).with_name("flows.yaml").read_text())
    )
    allowed = [
        "context",
        "explore",
        "baseline",
        "reproduce",
        "analyze",
        "clarify",
        "impact",
        "plan",
        "execute",
        "review",
        "verify",
        "report",
    ]
    readonly = {"analyze", "discover", "plan", "audit", "review", "verify"}
    require(
        set(cfg.flows) == readonly | {"dev", "quick", "guided", "fix", "refactor"},
        "Unknown workflow",
    )
    for name, steps in cfg.flows.items():
        require(
            steps
            and steps[0] == "context"
            and steps[-1] == "report"
            and steps == [s for s in allowed if s in steps],
            "Invalid workflow order",
        )
        require(("execute" in steps) == (name not in readonly), "Unsafe execution mode")
        if "execute" in steps:
            require(
                steps[-4:] == ["plan", "execute", "verify", "report"], "Missing gates"
            )
    return cfg


Line = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
Code = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,40}$")]
Revision = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{40,64}$")]


class Task(Model):
    id: Code
    goal: Line
    paths: list[Line] = Field(min_length=1, max_length=40)
    criteria: list[Line] = Field(min_length=1, max_length=12)
    needs: list[Code] = Field(default_factory=list, max_length=32)


class Plan(Model):
    tasks: list[Task] = Field(min_length=1, max_length=32)
    risk: Literal[
        "low",
        "architecture",
        "migration",
        "permissions",
        "breaking",
        "destructive",
        "other",
    ]
    independent: bool = False


class Answer(Model):
    replaces: Line | None = None
    question: Line
    answer: Line | None = None


class Evidence(Model):
    fingerprints: dict[Line, Revision] = Field(default_factory=dict, max_length=200)
    revision: Revision
    command: Line
    outcome: Literal["passed", "failed", "skipped"]
    results: list[Line] = Field(min_length=1, max_length=100)
    files: list[Line] = Field(default_factory=list, max_length=200)


def safe_path(p):
    require(
        not set(p).intersection("\\:*?[]\n\r")
        and all(x not in ("", ".", "..", ".git") for x in p.casefold().split("/")),
        "Use relative paths, no glob",
    )


def covers(root, p):
    return p == root or p.startswith(root + "/")


def overlap(a, b):
    return any(
        covers(x, y) or covers(y, x)
        for x in map(str.casefold, a)
        for y in map(str.casefold, b)
    )


def validate_plan(plan):
    graph = {t.id: t.needs for t in plan.tasks}
    require(
        sum(len(t.criteria) for t in plan.tasks) <= 100
        and len(graph) == len(plan.tasks)
        and all(set(v) <= graph.keys() for v in graph.values()),
        "Duplicate or missing dependency",
    )
    try:
        tuple(TopologicalSorter(graph).static_order())
    except CycleError:
        raise ValueError("Dependency cycle") from None
    for t in plan.tasks:
        require(t.id.replace("-", "").replace("_", "").isalnum(), "Invalid task ID")
        for p in t.paths:
            safe_path(p)


def check_evidence(data, tasks, check_scope=False):
    proof = Evidence.model_validate(data)
    require(
        proof.outcome == "passed"
        and len(proof.results) == sum(len(t["criteria"]) for t in tasks),
        "Pass every criterion in order",
    )
    for path in proof.files:
        safe_path(path)
        require(
            any(covers(root, path) for t in tasks for root in t["paths"]),
            "File outside plan",
        )
    require(proof.files, "Report changed files")
    if proof.fingerprints:
        require(
            set(proof.files) == proof.fingerprints.keys(), "Missing file fingerprint"
        )
    if not check_scope:
        require(
            set(proof.files) == {f for t in tasks for f in t["evidence"]["files"]},
            "Integrated files differ from reviewed changes",
        )
        if len(tasks) == 1:
            require(
                proof.revision == next(iter(tasks))["evidence"]["revision"],
                "Unreviewed revision",
            )
        else:
            # Only the last reviewed writer of each path can supply its final bytes.
            expected = {}
            for t in sorted(tasks, key=lambda x: x["review_version"]):
                expected.update(t["evidence"]["fingerprints"])
            require(
                expected and proof.fingerprints == expected,
                "Recheck changed files before integration",
            )
    return proof


def live(t, now):
    return t["state"] == "working" and t["until"] > now


def ready(tasks, now):
    return [
        k
        for k, t in tasks.items()
        if (t["state"] == "ready" or (t["state"] == "working" and not live(t, now)))
        and all(tasks[n]["state"] == "verified" for n in t["needs"])
    ]


def step(r):
    return r["steps"][r["index"]] if r["index"] < len(r["steps"]) else "completed"


def packet_tokens(payload):
    """Measure compact UTF-8 JSON, excluding the RPC envelope and tokenizer metadata."""
    return count(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def view(r, db, project, workers, claim="", compact=False):
    # Leases are capabilities. Return only a newly granted one, never siblings.
    tasks = r["tasks"]
    now = int(time.time())
    eligible = []
    if r["state"] == "active" and step(r) == "execute":
        candidates = ready(tasks, now)
        occupied = sum(live(t, now) for t in tasks.values())
        if (
            occupied < workers
            and candidates
            and not (
                r["mode"] == "guided"
                and (occupied or any(t["state"] == "submitted" for t in tasks.values()))
            )
        ):
            scopes = [
                t["paths"]
                for (body,) in db.execute(
                    "SELECT body FROM runs WHERE project=? AND json_extract(body,'$.state') IN ('active','paused')",
                    (project,),
                )
                for t in json.loads(body)["tasks"].values()
                if live(t, now) or t["state"] == "submitted"
            ]
            eligible = [
                k
                for k in candidates
                if not any(overlap(tasks[k]["paths"], p) for p in scopes)
            ]
    result = (
        {k: r[k] for k in ("id", "version", "state", "mode")} if compact else dict(r)
    )
    result.update(step=step(r), ready=eligible)
    result["tasks"] = {
        key: {k: v for k, v in task.items() if k != "lease" or key == claim}
        for key, task in tasks.items()
        if not compact or key == claim
    }
    return result


class Engine:
    def __init__(self, root):
        self.cfg = settings()
        self.path = root / "data" / "workflow.db"
        with closing(self.connect()) as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS workflow_usage(
              project TEXT, id TEXT, version INTEGER, phase TEXT, operation TEXT,
              request_tokens INTEGER, response_tokens INTEGER, measured_at INTEGER);
            CREATE INDEX IF NOT EXISTS usage_by_run ON workflow_usage(project,id,version);
            CREATE TABLE IF NOT EXISTS runs(
              project TEXT, id TEXT, updated INTEGER, body TEXT NOT NULL, PRIMARY KEY(project,id));
            CREATE TABLE IF NOT EXISTS events(
              project TEXT, id TEXT, version INTEGER, at INTEGER, actor TEXT,
              action TEXT, task TEXT, summary TEXT, PRIMARY KEY(project,id,version));
            """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def usage(self, project, run):
        with closing(self.connect()) as db:
            self.get(db, project, run)
            db.row_factory = sqlite3.Row
            rows = [
                dict(row)
                for row in db.execute(
                    """
              SELECT phase,operation,count(*) AS calls,sum(request_tokens) AS sent,
              sum(response_tokens) AS received FROM workflow_usage
              WHERE project=? AND id=? GROUP BY phase,operation ORDER BY min(rowid)
              """,
                    (project, run),
                )
            ]
        return {
            "encoding": "cl100k_base",
            "unit": "workflow JSON payload, not model usage",
            "rows": rows,
            "total": sum(r["sent"] + r["received"] for r in rows),
        }

    @staticmethod
    def record(db, project, phase, action, request, result):
        if request is not None:
            db.execute(
                "INSERT INTO workflow_usage VALUES(?,?,?,?,?,?,?,?)",
                (
                    project,
                    result["id"],
                    result["version"],
                    phase,
                    action,
                    packet_tokens(request),
                    packet_tokens(result),
                    int(time.time()),
                ),
            )

    def read(self, project, run="", history=False, request=None, compact=False):
        with closing(self.connect()) as db, db:
            if not run:
                return {
                    "runs": [
                        {
                            "id": i,
                            "updated": u,
                            "title": t,
                            "state": s,
                            "version": v,
                            "owner": o,
                        }
                        for i, u, t, s, v, o in db.execute(
                            """SELECT id,updated,json_extract(body,'$.title'),json_extract(body,'$.state'),
                    json_extract(body,'$.version'),json_extract(body,'$.owner')
                    FROM runs WHERE project=? ORDER BY updated DESC,rowid DESC LIMIT 100""",
                            (project,),
                        )
                    ]
                }
            r = view(
                self.get(db, project, run),
                db,
                project,
                self.cfg.workers,
                compact=compact,
            )
            if history:
                r["events"] = db.execute(
                    "SELECT version,at,actor,action,task,summary FROM events WHERE project=? AND id=? ORDER BY version DESC LIMIT 100",
                    (project, run),
                ).fetchall()
            self.record(db, project, r["step"], "status", request, r)
            return r

    @staticmethod
    def get(db, project, run):
        row = db.execute(
            "SELECT body FROM runs WHERE project=? AND id=?", (project, run)
        ).fetchone()
        require(row, "Unknown run")
        return json.loads(row[0])

    def apply(
        self,
        project,
        actor,
        action,
        run="",
        version=0,
        summary="",
        task="",
        data=None,
        *,
        request=None,
        compact=False,
    ):
        data = {} if data is None else data
        require(
            isinstance(data, dict) and len(json.dumps(data)) <= 64000, "Invalid payload"
        )
        require(
            len(task) <= 40
            and (not task or task.replace("-", "").replace("_", "").isalnum()),
            "Invalid task",
        )
        summary = clean(summary.strip())
        require(len(summary) <= 2000, "Short summaries only")
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            phase = "start"
            if action == "start":
                mode = data.get("mode", "dev")
                require(
                    isinstance(mode, str)
                    and mode in self.cfg.flows
                    and summary
                    and len(summary) <= 200,
                    "Invalid mode or title",
                )
                run = uuid.uuid4().hex
                r = {
                    "id": run,
                    "owner": actor,
                    "mode": mode,
                    "title": summary,
                    "created": now,
                    "steps": self.cfg.flows[mode],
                    "index": 0,
                    "version": 0,
                    "state": "active",
                    "notes": {},
                    "decisions": {},
                    "tasks": {},
                    "repairs": 0,
                }
            else:
                r = self.get(db, project, run)
                phase = step(r)
                require(
                    version == r["version"], "Stale version, refresh workflow_status"
                )
                require(r["state"] not in ("completed", "cancelled"), "Closed run")
                try:
                    self.transition(
                        db, project, r, actor, action, task, summary, data, now
                    )
                except ValidationError:
                    raise ValueError(
                        "Invalid step payload, check dev skill reference"
                    ) from None
            r["version"] += 1
            r["updated"] = now
            if action in ("advance", "submit"):
                for proof in [
                    r.get("proof"),
                    *(t.get("evidence") for t in r["tasks"].values()),
                ]:
                    if proof:
                        for value in [
                            proof["command"],
                            *proof["results"],
                            *proof["files"],
                        ]:
                            clean(value)
            body = json.dumps(r, ensure_ascii=False)
            require(len(body) < 256000 or action == "cancel", "Run too large")
            db.execute(
                "INSERT OR REPLACE INTO runs VALUES(?,?,?,?)", (project, run, now, body)
            )
            db.execute(
                "INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                (project, run, r["version"], now, actor, action, task, summary),
            )
            result = view(
                r,
                db,
                project,
                self.cfg.workers,
                task if action == "claim" else "",
                compact,
            )
            self.record(db, project, phase, action, request, result)
            return result

    def transition(self, db, project, r, actor, action, key, note, d, now):
        tasks = r["tasks"]
        phase = step(r)
        if phase != "execute" or action not in (
            "claim",
            "renew",
            "release",
            "submit",
            "review",
            "fail",
        ):
            require(actor == r["owner"], "Owner required")
        if action == "cancel":
            r["state"] = "cancelled"
            return
        if action == "pause":
            require(r["state"] == "active", "Not active")
            r["state"] = "paused"
            for t in tasks.values():
                if t["state"] == "working":
                    t["state"] = "ready"
            return
        if action == "resume":
            require(r["state"] == "paused" and note, "Recheck workspace first")
            r["state"] = "active"
            return
        if action == "revise":
            require(
                note
                and "clarify" in r["steps"]
                and r["index"] >= r["steps"].index("clarify"),
                "Restart discovery for a new scope",
            )
            r.setdefault("prior_specs", []).append(
                {
                    "version": r["version"],
                    "decisions": r["decisions"],
                    "plan": r["notes"].get("plan"),
                    "reason": note,
                }
            )
            r.update(
                index=r["steps"].index("clarify"),
                tasks={},
                state="active",
                decisions={},
                repairs=0,
            )
            for field in ("approval", "proof", "risk", "independent"):
                r.pop(field, None)
            r["notes"] = {s: r["notes"][s] for s in r["steps"][: r["index"]]}
            return
        if action == "approve":
            require(r["state"] == "awaiting_approval", "No pending approval")
            r.update(state="active", approval=r["version"])
            return
        require(r["state"] == "active", "Run not active")
        if phase == "report" and action == "fail" and "proof" in r:
            r.pop("proof")
            r["index"] -= 1
            return
        if phase == "execute":
            self.work(db, project, r, actor, action, key, note, d, now)
            return
        if phase == "clarify" and action == "decision":
            a = Answer.model_validate(d)
            clean(a.question)
            if a.answer:
                clean(a.answer)
            require(
                a.question in r["decisions"] or len(r["decisions"]) < 64,
                "Decision limit",
            )
            previous = r["decisions"].get(a.question)
            if previous and previous != a.answer:
                require(
                    d.get("replaces") == previous,
                    "Conflicting answer, explicitly replace the previous decision",
                )
                r.setdefault("superseded", []).append(
                    {
                        "question": a.question,
                        "answer": previous,
                        "version": r["version"],
                    }
                )
            r["decisions"][a.question] = a.answer
            return
        if phase == "verify" and action == "fail" and tasks:
            require(key in tasks and note, "Identify failing task")
            self.repair(r, key, note)
            return
        require(action == "advance" and note, "Submit a step summary")
        if phase == "clarify":
            require(all(r["decisions"].values()), "Unanswered questions")
        if phase == "plan" and "execute" in r["steps"]:
            plan = Plan.model_validate(d)
            validate_plan(plan)
            for t in plan.tasks:
                for value in [t.goal, *t.criteria, *t.paths]:
                    clean(value)
            r.update(
                tasks={
                    t.id: dict(t.model_dump(), state="ready", repairs=0)
                    for t in plan.tasks
                },
                risk=plan.risk,
                independent=plan.independent or plan.risk != "low",
            )
            if plan.risk != "low" or r["mode"] == "guided":
                r["state"] = "awaiting_approval"
        if phase == "verify":
            proof = (
                check_evidence(d, tasks.values())
                if tasks
                else Evidence.model_validate(d)
            )
            require(proof.outcome == "passed", "Verification missing")
            r["proof"] = proof.model_dump()
        if phase == "report" and "proof" in r:
            require(
                d.get("revision") == r["proof"]["revision"],
                "Revision changed, reverify",
            )
        r["notes"][phase] = note
        r["index"] += 1
        if step(r) == "completed":
            r["state"] = "completed"

    def repair(self, r, key, note):
        r["repairs"] += 1
        tasks = r["tasks"]
        t = tasks[key]
        t["repairs"] += 1
        t["failure"] = note
        t.setdefault("failures", []).append(note)
        t["state"] = "ready"
        if t["repairs"] > self.cfg.repairs:
            r["state"] = "blocked"
        r["index"] = r["steps"].index("execute")
        affected = {key}
        while (
            more := {i for i, v in tasks.items() if affected.intersection(v["needs"])}
            - affected
        ):
            affected.update(more)
        for i in affected:
            tasks[i]["state"] = "ready"
            for field in (
                "evidence",
                "review",
                "reviewer",
                "result",
                "lease",
                "until",
                "review_version",
                "worker",
            ):
                tasks[i].pop(field, None)

    def work(self, db, project, r, actor, action, key, note, d, now):
        tasks = r["tasks"]
        require(key in tasks, "Unknown task")
        t = tasks[key]
        if action == "claim":
            require(key in ready(tasks, now), "Not ready")
            active = [v for v in tasks.values() if live(v, now)]
            require(len(active) < self.cfg.workers, "Worker limit")
            if r["mode"] == "guided":
                require(
                    not active
                    and not any(v["state"] == "submitted" for v in tasks.values()),
                    "Review current task first",
                )
            for (body,) in db.execute(
                "SELECT body FROM runs WHERE project=? AND json_extract(body,'$.state') IN ('active','paused')",
                (project,),
            ):
                for other in json.loads(body)["tasks"].values():
                    require(
                        not (
                            (live(other, now) or other["state"] == "submitted")
                            and overlap(t["paths"], other["paths"])
                        ),
                        "Scope conflict",
                    )
            t.update(
                state="working",
                worker=actor,
                lease=uuid.uuid4().hex,
                until=now + self.cfg.lease_seconds,
            )
            return
        if action == "release":
            require(
                live(t, now)
                and actor == t["worker"]
                and d.get("lease") == t["lease"]
                and note,
                "Invalid release",
            )
            t["handoff"] = note
            t["state"] = "ready"
            for field in ("lease", "until", "worker"):
                t.pop(field, None)
            return
        if action == "review":
            require(t["state"] == "submitted" and note, "Review submitted work")
            require(
                not r["independent"] or actor != t["worker"],
                "Different reviewer account required",
            )
            require(d.get("revision") == t["evidence"]["revision"], "Wrong revision")
            if d.get("decision") == "reject":
                self.repair(r, key, note)
                return
            require(d.get("decision") == "accept", "Accept or reject")
            t.update(
                state="verified",
                review=note,
                reviewer=actor,
                review_version=r["version"],
            )
            if all(v["state"] == "verified" for v in tasks.values()):
                r["index"] += 1
            elif r["mode"] == "guided":
                r["state"] = "awaiting_approval"
            return
        require(
            live(t, now) and actor == t["worker"] and d.get("lease") == t["lease"],
            "Invalid lease",
        )
        if action == "renew":
            t["until"] = now + self.cfg.lease_seconds
        elif action == "fail" and note:
            self.repair(r, key, note)
        else:
            require(action == "submit" and note, "Missing evidence")
            proof = check_evidence(d.get("evidence"), [t], True)
            require(
                len(tasks) == 1 or proof.fingerprints,
                "Multi-task work requires file fingerprints",
            )
            t.update(state="submitted", evidence=proof.model_dump(), result=note)
