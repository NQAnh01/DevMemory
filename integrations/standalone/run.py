"""Local, single-user transport for the shared workflow state machine."""

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.workflow.engine import Engine, require  # noqa: E402


def project_key():
    root = Path.cwd()
    if shutil.which("git"):
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True
        )
        if not result.returncode:
            root = Path(result.stdout.rstrip("\n")).resolve()
    return hashlib.sha256(os.fsencode(root)).hexdigest()


def execute(engine, project, args):
    command, run = args.command, getattr(args, "run", "")
    if command in ("status", "history"):
        return engine.read(project, run, command == "history", request=vars(args))
    if command == "usage":
        return engine.usage(project, run)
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
    args = parser.parse_args()
    root = Path.home() / ".devagent"
    (root / "data").mkdir(parents=True, exist_ok=True)
    print(
        json.dumps(
            execute(Engine(root), project_key(), args),
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, EOFError) as exc:
        sys.exit(str(exc) or "Cancelled")
