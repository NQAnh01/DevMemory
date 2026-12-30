"""Counts come from IDE session files. Record shapes follow Codex 0.180 and Claude Code files."""
from datetime import datetime, timezone
import json
import sqlite3

import pytest

from standalone.hub import factory, metering, recovery

SECRET = "customer text that must never be stored"


def stamp(at):
    return datetime.fromtimestamp(at, timezone.utc).isoformat().replace("+00:00", "Z")


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        monkeypatch.delenv(name, raising=False)
    state, root = tmp_path/".devagent", tmp_path/"app"
    (state/"data").mkdir(parents=True)
    root.mkdir()
    engine = factory.Factory(state, root)
    project = recovery.identity(root)
    runs = [engine.apply(project, "x", "start", summary=t, data=dict(mode="guided"))["id"] for t in ("first", "second")]
    base = engine.read(project, runs[0])["created"]
    with sqlite3.connect(engine.path) as db:
        db.execute("INSERT INTO events VALUES(?,?,2,?,'h','approve','','')", (project, runs[0], base+100))
        db.execute("INSERT INTO events VALUES(?,?,3,?,'h','qa','','')", (project, runs[0], base+200))
    return tmp_path, engine, project, runs, base, root


class Codex:
    def __init__(self, path, folder, exact=True):
        self.path, self.exact, self.rows, self.total, self.turn, self.n = path, exact, [], [0, 0, 0], "", 0
        self.row(0, "session_meta", id=path.stem, cwd=str(folder))

    def row(self, at, kind, **payload):
        self.rows.append(dict(timestamp=stamp(at), type=kind, payload=payload))

    def start(self, at, turn):
        self.turn = turn
        self.row(at, "event_msg", type="task_started", turn_id=turn, root_turn_id=turn)
        self.row(at, "response_item", type="message", role="user", content=[dict(type="input_text", text=SECRET)])

    def tool(self, at, text):
        self.row(at, "response_item", type="function_call_output", output=text)

    def call(self, at, new, cached, out, used=None):
        self.n += 1
        step = dict(input_tokens=new+cached, cached_input_tokens=cached, output_tokens=out)
        self.total = [a+b for a, b in zip(self.total, (new+cached, cached, out))]
        if self.exact:
            self.row(at, "token_usage_record", response_id=f"{self.path.stem}-{self.n}", root_turn_id=self.turn, usage=step)
        total = dict(zip(("input_tokens", "cached_input_tokens", "output_tokens"), self.total))
        limits = dict(primary=dict(used_percent=used, window_minutes=300, resets_at=9)) if used is not None else None
        for _ in range(2):  # Codex repeats unchanged counters.
            self.row(at, "event_msg", type="token_count", info=dict(total_token_usage=total), rate_limits=limits)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text("".join(json.dumps(r, separators=(",", ":"))+"\n" for r in self.rows)+"{broken\n")


def session(job, name="a", exact=True):
    home, _, _, _, _, root = job
    return Codex(home/".codex/sessions/2026/12/30"/f"rollout-{name}.jsonl", root, exact)


@pytest.mark.parametrize("exact", [True, False])
def test_codex_turns_are_split_by_task_and_phase(job, exact):
    _, engine, project, (one, two), base, _ = job
    s = session(job, exact=exact)
    s.start(base+1, "t1")
    s.call(base+2, 1000, 0, 10, 10.0)              # Reads the guide before the ID is known.
    s.tool(base+3, json.dumps(dict(id=one)))
    s.call(base+4, 100, 1000, 20)
    s.start(base+110, "t2")
    s.tool(base+111, json.dumps([dict(id=one), dict(id=two)]))   # A list of tasks is not a choice.
    s.tool(base+112, f"brief {one}")
    s.call(base+113, 50, 2000, 30, 12.5)
    s.start(base+210, "t3")
    s.tool(base+211, f"status {two}")
    s.call(base+212, 7, 0, 1)
    s.start(base+220, "t4")
    s.call(base+221, 400, 0, 5)                    # Ordinary work in the same project.
    s.save()
    report = metering.collect(engine, project)
    tasks = {t["id"]: t for t in report["tasks"]}
    first = tasks[one]
    assert first["ide"]["codex"] == dict(new_input=1150, cached_input=3000, output=60, total=4210, calls=3)
    assert first["phases"]["Phân tích"]["total"] == 2130 and first["phases"]["Viết code"]["total"] == 2080
    assert first["turns"] == 2 and first["quota"] == [dict(window_minutes=300, before=10.0, after=12.5, reset=False)]
    assert tasks[two]["total"] == 8
    assert report["outside"]["total"] == 405 and report["outside"]["turns"] == 1


def test_claude_code_counts_each_response_once(job):
    home, engine, project, (one, _), base, root = job
    usage = dict(input_tokens=100, cache_creation_input_tokens=10, cache_read_input_tokens=500, output_tokens=7)

    def line(at, kind, **message):
        return dict(type=kind, timestamp=stamp(at), cwd=str(root), sessionId="s", promptId="p1", message=dict(role=kind, **message))

    rows = [line(base+1, "user", content=SECRET),
            line(base+2, "assistant", id="m1", usage=usage, content=[dict(type="text", text="x")]),
            line(base+2, "assistant", id="m1", usage=usage, content=[dict(type="tool_use", input=dict(command="brief "+one))]),
            line(base+3, "user", content=[dict(type="tool_result", content="ok")]),
            line(base+4, "assistant", id="m2", usage=usage, content=[])]
    path = home/".claude/projects/app/s.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(r, separators=(",", ":"))+"\n" for r in rows))
    task = next(t for t in metering.collect(engine, project)["tasks"] if t["id"] == one)
    assert task["ide"]["claude"] == dict(new_input=220, cached_input=1000, output=14, total=1234, calls=2)


def test_report_keeps_numbers_only_and_survives_deleted_sessions(job):
    home, engine, project, (one, two), base, _ = job
    s = session(job)
    s.start(base+1, "t1")
    s.tool(base+2, one)
    s.call(base+3, 1000, 0, 10)
    s.save()
    metering.write(engine, project, one)
    saved = engine.exports/project/one/"TOKENS.md"
    assert "Tổng 1.0k token" in saved.read_text()
    assert SECRET.encode() not in (home/".devagent/data/metering.db").read_bytes() and SECRET not in saved.read_text()
    s.path.unlink()
    task = next(t for t in metering.collect(engine, project)["tasks"] if t["id"] == one)
    assert task["total"] == 1010 and task["archived"]
    text = metering.markdown(metering.collect(engine, project))
    assert "phiên gốc không còn đủ" in text and "Chưa tìm thấy phiên" in text


def test_growing_session_is_read_again(job):
    _, engine, project, (one, _), base, _ = job
    s = session(job)
    s.start(base+1, "t1")
    s.tool(base+2, one)
    for n in (1, 2):
        s.call(base+2+n, 100, 0, 0)
        s.save()
        assert metering.collect(engine, project, only=one)["tasks"][0]["total"] == 100*n


def test_measuring_never_breaks_a_command(job, monkeypatch):
    _, engine, project, (one, _), _, _ = job
    assert metering.automatic(engine, project, one) is None
    assert metering.automatic(engine, project, "missing") is None

    def fail(*args):
        raise OSError("disk")
    monkeypatch.setattr(metering, "scan", fail)
    assert metering.automatic(engine, project, one) is None
