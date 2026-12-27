"""Local, single-user transport for the shared workflow state machine."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.workflow.engine import Engine, live, require  # noqa: E402


def project_root():
    root = Path.cwd()
    if shutil.which("git"):
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True
        )
        if not result.returncode:
            root = Path(result.stdout.rstrip("\n")).resolve()
    return root


def git_label():
    if not shutil.which("git"):
        return "—"
    for args in (["branch", "--show-current"], ["rev-parse", "--short", "HEAD"]):
        result = subprocess.run(["git", *args], capture_output=True, text=True)
        if not result.returncode and result.stdout.strip():
            return result.stdout.strip()
    return "—"


def render(engine, root, run):
    name = "".join(c if c.isprintable() else "?" for c in root.name)
    bar = "━" * 32
    lines = [
        "🚀 DevAgent | Standalone",
        bar,
        f"📂 Project    {name}",
        f"🌿 Branch     {git_label()}",
    ]
    if not run:
        return "\n".join([*lines, "⚪ No runs in this project"])
    state = run["state"]
    status, marker = {
        "active": ("🟢 Running", "🔄"),
        "completed": ("✅ Completed", "✅"),
        "cancelled": ("🛑 Cancelled", "🛑"),
        "paused": ("⏸️ Paused", "⏸️"),
        "blocked": ("🔴 Blocked", "🔴"),
        "awaiting_approval": ("🟡 Awaiting approval", "🟡"),
    }[state]
    done = run["index"]
    total = len(run["steps"])
    workers = (
        sum(live(t, time.time()) for t in run["tasks"].values())
        if state == "active"
        else 0
    )
    limit = 1 if run["mode"] == "guided" else engine.cfg.workers
    lines.extend(
        [
            f"🆔 Run        {run['id']}",
            f"⚙️ Mode       {run['mode'].capitalize()}",
            f"{status.split()[0]} Status     {status.split(' ', 1)[1]}",
            bar,
        ]
    )
    for i, step in enumerate(run["steps"]):
        icon = "✅" if i < done else marker if i == done else "⬜"
        lines.append(f"{icon} [{i + 1}/{total}] {step.capitalize()}")
    lines.extend(
        ["", f"🤖 Workers    {workers}/{limit}", f"📊 Progress   {done / total:.0%}"]
    )
    return "\n".join(lines)


def dashboard(engine, project, root, args):
    previous = None
    from hub.core import Hub

    hub = Hub(engine.path.parent.parent, project)
    while True:
        rid = args.run
        if not rid:
            with closing(engine.connect()) as db:
                latest = db.execute(
                    "SELECT id FROM events WHERE project=? ORDER BY rowid DESC LIMIT 1",
                    (project,),
                ).fetchone()
            rid = latest[0] if latest else ""
        run = engine.read(project, rid) if rid else None
        frame = render(engine, root, run)
        if rid:
            for row in hub.summary(rid):
                tokens = (row["input"] or 0) + (row["output"] or 0)
                suffix = " + ?" if row["missing_usage"] else ""
                frame += f"\n  {row['role']} · {row['model']} · {tokens}{suffix} tokens · ${row['usd']:.6f}"
        if previous != frame:
            clear = "\033[2J\033[H" if args.watch and sys.stdout.isatty() else ""
            print(clear + frame, flush=True)
            previous = frame
        if not args.watch:
            return
        time.sleep(1)


def execute(engine, project, args):
    command, run = args.command, getattr(args, "run", "")
    if command in ("status", "history"):
        return engine.read(project, run, command == "history", request=vars(args))
    if command == "usage":
        from hub.core import Hub
        from hub.exchange import usage

        return dict(
            **engine.usage(project, run),
            host_imported=usage(engine, project, run),
            model_api=Hub(engine.path.parent.parent, project).summary(run),
        )
    actor = "local-agent"
    if command == "start":
        payload = dict(action="start", summary=args.title, data={"mode": args.mode})
    elif command == "submit":
        body = json.loads(sys.stdin.read(65537))
        require(
            isinstance(body, dict)
            and set(body) <= {"version", "action", "task", "summary", "data"},
            "Invalid fields",
        )
        require(
            type(body.get("version")) is int
            and isinstance(body.get("summary"), str)
            and body["summary"].strip()
            and isinstance(body.get("task", ""), str),
            "Version and summary required",
        )
        require(
            body.get("action")
            in (
                "advance",
                "decision",
                "claim",
                "renew",
                "release",
                "submit",
                "review",
                "fail",
                "pause",
                "cancel",
                "resume",
                "revise",
            ),
            "Invalid action",
        )
        payload = dict(run=run, **body)
    else:
        require(sys.stdin.isatty(), "Manual terminal required")
        state = engine.read(project, run)
        require(state["version"] == args.version, "Stale version")
        print(json.dumps(state, indent=2), file=sys.stderr)
        payload = dict(
            run=run, version=args.version, action=command, summary="Local confirmation"
        )
        if command == "review":
            task = state["tasks"].get(args.task, {})
            require(task.get("state") == "submitted", "No submitted task")
            actor = "local-human"
            payload.update(
                task=args.task,
                data=dict(
                    revision=task["evidence"]["revision"], decision=args.decision
                ),
            )
        phrase = "approve" if command == "approve" else args.decision
        require(
            input(f"After inspecting the plan/diff type {phrase} to confirm: ")
            == phrase,
            "Cancelled",
        )
    return engine.apply(project, actor, **payload, request=payload, compact=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    from hub import register

    register(commands)
    from hub import exchange, sandbox

    sandbox.register(commands)
    exchange.register(commands)
    commands.add_parser("settings")
    commands.add_parser("jobs")
    commands.add_parser("menu")
    commands.add_parser("impact").add_argument("path", nargs="?")
    start = commands.add_parser("start")
    start.add_argument("mode")
    start.add_argument("title")
    commands.add_parser("status").add_argument("run", nargs="?", default="")
    for name in ("submit", "usage", "history", "approve", "review"):
        part = commands.add_parser(name)
        part.add_argument("run")
        if name in ("approve", "review"):
            part.add_argument("version", type=int)
        if name == "review":
            part.add_argument("task")
            part.add_argument("decision", choices=["accept", "reject"])
    board = commands.add_parser("dashboard")
    board.add_argument("run", nargs="?", default="")
    board.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    root = Path.home() / ".devagent"
    (root / "data").mkdir(parents=True, exist_ok=True)
    engine = Engine(root)
    folder = project_root()
    project = hashlib.sha256(os.fsencode(folder)).hexdigest()
    if args.command in ("notes", "import-usage"):
        return print(
            json.dumps(exchange.exchange(engine, project, args), ensure_ascii=False)
        )
    from hub import terminal

    if args.command == "settings":
        return terminal.settings(root, project, folder)
    if args.command == "jobs":
        return terminal.jobs(root, project)
    if args.command in ("sandbox", "run"):
        if getattr(args, "background", False):
            require(
                "--background" in sys.argv[1 : sys.argv.index("--test")],
                "Place --background before --test",
            )
            return terminal.launch(root, project)
        return print(
            json.dumps(
                terminal.run_job(
                    root,
                    project,
                    lambda: sandbox.execute(root, engine, project, folder, args),
                )
            )
        )
    if args.command in ("menu", "impact"):
        from hub.navigation import impact, menu

        if args.command == "menu":
            return print(menu(engine, project, folder, git_label()))
        return print(json.dumps(impact(folder, args.path), ensure_ascii=False))
    if args.command == "hub":
        from hub import dispatch

        return dispatch(root, engine, project, folder, args)
    if args.command == "dashboard":
        return dashboard(engine, project, folder, args)
    print(
        json.dumps(
            execute(engine, project, args),
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        EOFError,
        subprocess.SubprocessError,
    ) as exc:
        sys.exit(str(exc) or "Cancelled")
