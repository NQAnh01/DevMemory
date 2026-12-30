"""Measured IDE token usage per task, read locally from Codex and Claude Code session files.
Keeps counters, times and run IDs only. Never stores or prints prompts, code or messages."""
from bisect import bisect_right
from contextlib import closing
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sqlite3
import time

HEX = re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])")
PHASES = ("Phân tích", "Viết code", "Kiểm thử")
STAGE = dict(approve=1, claim=1, submit=1, repair=1, release=1, qa=2, review=2, reconcile=2)
VERSION = 1


def register(commands):
    part = commands.add_parser("report")
    part.add_argument("run", nargs="?")
    part.add_argument("--days", type=int, default=30)
    part.add_argument("--json", action="store_true")


def when(row):
    try:
        return datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00")).timestamp()
    except (KeyError, ValueError, AttributeError):
        return 0.0


def number(data, key):
    value = data.get(key) or 0
    return value if type(value) is int and value >= 0 else 0


def codex_usage(data):
    cached = number(data, "cached_input_tokens")
    return [max(0, number(data, "input_tokens")-cached), cached, number(data, "output_tokens")]


def codex(lines):
    """Calls as [key, turn, time, folder, new input, cached input, output]. Works with and without per-response records."""
    exact, derived, mentions, limits = [], [], [], []
    thread = turn = folder = ""
    previous = None
    for line in lines:
        ids = sorted(set(HEX.findall(line)))[:40] if '"response_item"' in line else []
        if not ids and not any(k in line for k in ('"token_', '"session_meta"', '"turn_context"', '"task_started"')):
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        data, at = row.get("payload"), when(row)
        if not isinstance(data, dict):
            continue
        kind = row.get("type")
        if kind == "session_meta":
            thread, folder = data.get("id") or thread, data.get("cwd") or folder
        elif kind == "turn_context":
            turn, folder = data.get("root_turn_id") or data.get("turn_id") or turn, data.get("cwd") or folder
        elif kind == "response_item":
            mentions.append([turn, at, ids])
        elif kind == "token_usage_record":
            exact.append([data.get("response_id") or f"{thread}:{at}", data.get("root_turn_id") or turn, at, folder,
                          *codex_usage(data.get("usage") or {})])
        elif data.get("type") == "task_started":
            turn = data.get("root_turn_id") or data.get("turn_id") or f"{thread}:{at}"
        elif data.get("type") == "token_count":
            total = (data.get("info") or {}).get("total_token_usage")
            if total:
                now = codex_usage(total)
                # A counter that went down belongs to a reset session, so count it from zero.
                base = previous if previous and all(a >= b for a, b in zip(now, previous)) else [0, 0, 0]
                step = [a-b for a, b in zip(now, base)]
                previous = now
                if any(step):
                    derived.append([f"{thread}:{len(derived)}", turn or thread, at, folder, *step])
            rate = data.get("rate_limits") or {}
            point = [[w.get("used_percent"), w.get("window_minutes"), w.get("resets_at")]
                     for w in (rate.get("primary"), rate.get("secondary")) if isinstance(w, dict)]
            if point and (not limits or limits[-1][1] != point):
                limits.append([at, point])
    return dict(calls=exact or derived, mentions=mentions, limits=limits)


def claude(lines):
    calls, mentions, turn = {}, [], ""
    for line in lines:
        if '"type":"user"' not in line and '"type":"assistant"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        message, at = row.get("message"), when(row)
        if row.get("type") not in ("user", "assistant") or not isinstance(message, dict):
            continue
        content = message.get("content")
        result = isinstance(content, list) and any(isinstance(x, dict) and x.get("type") == "tool_result" for x in content)
        if row["type"] == "user" and not result and not row.get("isMeta"):
            turn = row.get("promptId") or row.get("uuid") or f"{row.get('sessionId')}:{at}"
        ids = sorted(set(HEX.findall(json.dumps(content))))[:40]
        if ids:
            mentions.append([turn, at, ids])
        usage = message.get("usage")
        if row["type"] == "assistant" and isinstance(usage, dict) and message.get("id"):
            # One response is written once per content block, with the same counters.
            calls[message["id"]] = [message["id"], turn, at, row.get("cwd") or "",
                                    number(usage, "input_tokens")+number(usage, "cache_creation_input_tokens"),
                                    number(usage, "cache_read_input_tokens"), number(usage, "output_tokens")]
    return dict(calls=[c for c in calls.values() if any(c[4:])], mentions=mentions, limits=[])


def sessions():
    home = Path.home()
    base = Path(os.getenv("CODEX_HOME") or home/".codex")
    yield "codex", codex, [base/"sessions", base/"archived_sessions"]
    yield "claude", claude, [Path(os.getenv("CLAUDE_CONFIG_DIR") or home/".claude")/"projects"]


def scan(root, since):
    """Parse only files changed since the period started. Unchanged files come from the local cache."""
    result = {}
    with closing(sqlite3.connect(root/"data"/"metering.db", timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, stamp TEXT, body TEXT)")
        for name, parse, folders in sessions():
            merged = result.setdefault(name, dict(calls={}, mentions=[], limits=[], files=0))
            for path in sorted(p for f in folders if f.is_dir() for p in f.rglob("*.jsonl")):
                try:
                    info = path.stat()
                    if path.is_symlink() or info.st_mtime < since:
                        continue
                    stamp = f"{VERSION}:{info.st_size}:{info.st_mtime_ns}"
                    row = db.execute("SELECT stamp,body FROM files WHERE path=?", (str(path),)).fetchone()
                    if row and row[0] == stamp:
                        body = json.loads(row[1])
                    else:
                        with path.open(encoding="utf8", errors="replace") as stream:
                            body = parse(stream)
                        db.execute("INSERT OR REPLACE INTO files VALUES(?,?,?)", (str(path), stamp, json.dumps(body)))
                except OSError:
                    continue
                merged["files"] += 1
                merged["calls"].update({c[0]: c for c in body["calls"]})
                merged["mentions"].extend(body["mentions"])
                merged["limits"].extend(body["limits"])
    return result


def owners(mentions, known):
    """Which task each turn worked on. A list of many tasks, such as devagent tasks, says nothing."""
    turns = {}
    for turn, at, ids in mentions:
        found = [i for i in ids if i in known]
        if len(found) == 1:
            turns.setdefault(turn, []).append((at, found[0]))
    return {turn: sorted(rows) for turn, rows in turns.items()}


def owner(turns, turn, at):
    rows = turns.get(turn)
    if not rows:
        return None
    # Work before the first mention in a turn, such as reading the guide, belongs to that first task.
    return rows[max(0, bisect_right(rows, (at, "g"))-1)][1]


def bucket():
    return dict(new_input=0, cached_input=0, output=0, total=0, calls=0)


def add(target, call):
    for key, value in zip(("new_input", "cached_input", "output"), call[4:]):
        target[key] += value
        target["total"] += value
    target["calls"] += 1


def quota(points, start, end):
    """Account-wide percentages at the first and last call of a task. Other work in between is included."""
    inside = [p for at, p in sorted(points) if start <= at <= end+5]
    result = []
    for first, last in zip(inside[0], inside[-1]) if inside else ():
        if all(type(x[0]) in (int, float) for x in (first, last)):
            result.append(dict(window_minutes=last[1], before=first[0], after=last[0], reset=first[2] != last[2]))
    return result


def collect(engine, project, days=30, only=None):
    root, folder = engine.path.parent.parent, str(engine.folder)
    now = time.time()
    since = now-max(1, min(days, 365))*86400
    with closing(engine.connect()) as db:
        every = {i for i, in db.execute("SELECT id FROM runs")}
        rows = [json.loads(b) for b, in db.execute(
            "SELECT body FROM runs WHERE project=? AND (updated>=? OR id=?) ORDER BY updated DESC LIMIT 60", (project, since, only or ""))]
        events = {}
        for run, at, action in db.execute("SELECT id,at,action FROM events WHERE project=? ORDER BY version", (project,)):
            events.setdefault(run, []).append((at, STAGE.get(action, 0)))
    if only:
        rows = [r for r in rows if r["id"] == only]
    # A task that is older than the period still needs its first sessions.
    data = scan(root, min([since, *(r.get("created", now) for r in rows)]))
    tasks = {r["id"]: dict(id=r["id"], title=r["title"], state=r["state"], updated=r.get("updated", 0), ide={}, phases={},
                           spans={}, turns=set()) for r in rows}
    outside = dict(bucket(), turns=set())
    for client, found in data.items():
        turns = owners(found["mentions"], every)
        for call in found["calls"].values():
            _, turn, at, cwd = call[:4]
            run = owner(turns, turn, at)
            if run in tasks:
                task = tasks[run]
                add(task["ide"].setdefault(client, bucket()), call)
                steps = events.get(run, [])
                # Recorded in whole seconds, so a step counts from the end of its second.
                stage = next((s for t, s in reversed(steps) if t+1 <= at), 0)
                add(task["phases"].setdefault(PHASES[stage], bucket()), call)
                task["turns"].add(turn)
                low, high = task["spans"].get(client, (at, at))
                task["spans"][client] = min(low, at), max(high, at)
            elif run is None and at >= since and (cwd == folder or cwd.startswith(folder+"/")):
                add(outside, call)
                outside["turns"].add(turn)
    from .brief import tokens
    from .core import Hub
    hub = Hub(root, project)
    for run, task in tasks.items():
        span = task.pop("spans").get("codex")
        task["quota"] = quota(data["codex"]["limits"], *span) if span else []
        task["turns"] = len(task["turns"])
        task["total"] = sum(b["total"] for b in task["ide"].values())
        task["models"] = [dict(role=m["role"], model=m["model"], calls=m["calls"], input=m["input"] or 0, output=m["output"] or 0,
                               usd=m["usd"] or 0, unreported=m["missing_usage"]) for m in hub.summary(run)]
        task["brief_saved"] = sum(p["saved"] for p in tokens(engine, project, run)["phases"].values())
    outside["turns"] = len(outside["turns"])
    kept = remember(root, project, tasks, outside)
    return dict(measured_at=int(now), days=days, tasks=kept, outside=outside,
                sources={k: v["files"] for k, v in data.items()},
                note="Token thật do Codex và Claude Code ghi trên máy này. Chưa hỗ trợ đo Antigravity.")


def remember(root, project, tasks, outside):
    """IDEs may delete old sessions. Keep the last complete figure for a task instead of dropping to zero."""
    with closing(sqlite3.connect(root/"data"/"metering.db", timeout=10)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS totals(project TEXT, run TEXT, body TEXT, PRIMARY KEY(project,run))")
        for run, task in list(tasks.items()):
            row = db.execute("SELECT body FROM totals WHERE project=? AND run=?", (project, run)).fetchone()
            old = json.loads(row[0]) if row else None
            if old and old["total"] > task["total"]:
                tasks[run] = dict(old, title=task["title"], state=task["state"], archived=True)
            elif task["total"]:
                db.execute("INSERT OR REPLACE INTO totals VALUES(?,?,?)", (project, run, json.dumps(task)))
    return list(tasks.values())


def short(n):
    return f"{n/1e6:.2f}M" if n >= 1e6 else f"{n/1e3:.1f}k" if n >= 1e3 else str(n)


def markdown(report):
    lines = ["# Báo cáo token DevAgent", "", datetime.fromtimestamp(report["measured_at"]).strftime("%d/%m/%Y %H:%M"), "", report["note"]]
    for t in report["tasks"]:
        title = "".join(c if c.isprintable() else "?" for c in t["title"])
        lines += ["", f"## {title}", "", f"`{t['id']}` · {t['state']}"]
        if not t["total"]:
            lines.append("Chưa tìm thấy phiên Codex hoặc Claude Code nào làm task này.")
        else:
            lines += [f"Tổng {short(t['total'])} token trong {t['turns']} lượt chat"
                      + (" (số đã lưu, phiên gốc không còn đủ)" if t.get("archived") else ""), "",
                      "| Giai đoạn | Input mới | Input cache | Output | Lần gọi |", "| --- | --- | --- | --- | --- |"]
            lines += [f"| {p} | {short(b['new_input'])} | {short(b['cached_input'])} | {short(b['output'])} | {b['calls']} |"
                      for p in PHASES if (b := t["phases"].get(p))]
        for q in t["quota"]:
            window = "tuần" if q["window_minutes"] == 10080 else f"{(q['window_minutes'] or 0)/60:g} giờ"
            lines.append(f"\nQuota Codex {window}: {q['before']:g}% → {q['after']:g}%" + (" (đã reset giữa chừng)" if q["reset"] else ""))
        for m in t["models"]:
            lines.append(f"\nModel được giao việc: {m['model']} · {m['calls']} lần gọi · {short(m['input'])} vào · {short(m['output'])} ra · ${m['usd']:.4f}"
                         + (f" · {m['unreported']} lần không báo số liệu" if m["unreported"] else ""))
    o = report["outside"]
    if o["turns"]:
        lines += ["", "## Không qua /dev trong cùng dự án", "",
                  f"{o['turns']} lượt chat · {short(o['total'])} token · trung bình {short(o['total']//o['turns'])} mỗi lượt trong {report['days']} ngày"]
    return "\n".join(lines) + "\n"


def write(engine, project, run):
    """Refresh TOKENS.md beside the task reports. It is outside the hashed evidence folders."""
    report = collect(engine, project, only=run)
    out = engine.exports/project/run
    if report["tasks"] and out.is_dir() and out.resolve() == out:
        temporary = out/f".tokens-{os.getpid()}"
        temporary.write_text(markdown(report), encoding="utf8")
        temporary.replace(out/"TOKENS.md")
    return report


def automatic(engine, project, run):
    """Never let measuring break or delay the result of a workflow command."""
    try:
        report = write(engine, project, run)
        task = report["tasks"][0]
        return f"Token đã đo: {short(task['total'])} · chi tiết: devagent report {run}" if task["total"] else None
    except (OSError, ValueError, KeyError, IndexError, TypeError, AttributeError, sqlite3.Error):
        return None


def execute(engine, project, args):
    report = write(engine, project, args.run) if args.run else collect(engine, project, args.days)
    if args.run and not report["tasks"]:
        raise ValueError("Unknown run")
    return json.dumps(report, ensure_ascii=False) if args.json else markdown(report)
