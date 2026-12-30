"""Local, single-user transport for the shared workflow state machine."""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from app.workflow.engine import live, require
from hub.factory import Factory, check_role
from hub.snapshot import digest, snapshot  # noqa: E402


def outcome(result):
    qa = result.get("qa") or {}
    verdict = qa.get("verdict") if isinstance(qa,dict) else qa
    verdict = result.get("verdict") or verdict
    if verdict == "FAIL":
        return 2
    if result.get("scope_errors"):
        return 5
    if result.get("blockers") or result.get("state") in ("WAITING","UNCERTAIN") or verdict in ("BLOCKED","NOT RUN","PARTIAL"):
        return 3
    return 0


def checked(result):
    print(json.dumps(result,ensure_ascii=False))
    if result.get("blockers"):
        sys.exit(2)
    if code:=outcome(result):
        sys.exit(code)


def render(engine, root, run):
    name = "".join(c if c.isprintable() else "?" for c in root.name)
    bar = "━" * 32
    lines = [
        "🚀 DevAgent | Standalone",
        bar,
        f"📂 Project    {name}",
        f"Root         {root}",
    ]
    if not run:
        return "\n".join([*lines, "⚪ No runs in this project"])
    state = run["state"]
    if state in ("native", "native_closed"):
        label = "Native · IDE edits" if state == "native" else "Native · closed"
        return "\n".join([*lines, f"Run          {run['id']}", label,
                          "Manual review required · NO MANAGED APPROVAL"])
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
    if state=="active" and not workers:
        status, marker = "⚪ Active · no live worker", "→"
    limit = 1 if run["mode"] == "guided" else engine.cfg.workers
    if run.get("factory"):
        limit = 2 if run["mode"] in ("dev","quick","fix","refactor") and len(run["tasks"]) > 1 else 1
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
        frame = render(engine, engine.folder, run)
        if run and run.get("factory"):
            frame += f"\nv{run['version']} · {run['reports']}"
            from hub.brief import next_action
            frame += f"\nTiếp theo · {next_action(run)}"
            frame += f"\nWorkflow JSON · {engine.usage(project,rid)['total']} tokens (cl100k, không phải usage IDE)"
            if "analysis" in run.get("notes", {}) and run["steps"]==["discovery"]:
                frame += " · Analysis only, NOT VERIFIED"
            if run.get("qa"):
                frame += " · QA " + run["qa"]["verdict"]
            for key, t in run["tasks"].items():
                frame += f"\n{key} · {t['state']}"
        if rid:
            from hub.orchestrator import status, scheduler
            for event in scheduler.history(hub,rid)[:3]:
                frame += f"\n  {event['at']} · {event['event']} · {event['reason']} · {event['holder']}"
            for entry in status(hub,rid)[:5]:
                frame += f"\n  CLI {entry['task']} · {entry['state']} · {entry['profile']} · {entry['result']} · {entry['job']} {entry.get('owner','')}"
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


def receipt(r):
    """State an agent needs to act. Bodies stay in the reports directory."""
    from hub.brief import next_action
    qa = r.get("qa") or {}
    return dict(id=r["id"], version=r["version"], state=r["state"], mode=r["mode"], step=r["step"],
                next=next_action(r), ready=r["ready"], reports=r["reports"],
                tasks={k: dict(state=t["state"], paths=t["paths"]) for k, t in r["tasks"].items()},
                changed=sorted(r.get("changes", {})), frontier=list(r.get("frontier", {})),
                decisions=len(r.get("decisions", {})), review=r.get("review"),
                verdict=qa.get("verdict"), reason=qa.get("reason"),
                failed=[k for k, row in qa.get("results", {}).items() if row["status"] != "PASS"])


def execute(engine, project, args):
    command, run = args.command, getattr(args, "run", "")
    if command in ("status", "history"):
        result = engine.read(project, run, command == "history", request={"command": command, "run": run})
        if command=="history":
            from hub.scheduler import history
            from hub.core import Hub
            result["dispatch_events"]=history(Hub(engine.path.parent.parent,project),run)
        return result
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
        from hub.lifecycle import read_body
        body = read_body(args.file, engine.folder)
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
                "frontier", "decision", "context", "plan", "claim", "submit",
                "pause", "cancel", "resume", "reopen", "finish",
            ),
            "Invalid action",
        )
        payload = dict(run=run, **body)
    else:
        actor = "qa-runner" if command == "qa" else "local-human"
        payload = dict(run=run, version=args.version, action=command,
                       summary=command, task=getattr(args, "task", ""))
        if command == "review":
            payload["data"] = dict(decision=args.decision)
            if args.assessment:
                from hub.lifecycle import read_body
                payload["data"]["assessment"] = read_body(args.assessment,engine.folder)
    auto = getattr(args,"auto_qa",False)
    require(not auto or payload["action"]=="submit", "Only submit can request auto QA")
    try:
        result = engine.apply(project, actor, **payload, request=payload, compact=True)
    except ValueError as exc:
        if payload["action"]=="claim":
            from hub import scheduler
            from hub.core import Hub
            reason=str(exc)
            if reason not in ("Dependency or active lease","Task unavailable","Stale version",
                              "BLOCKED: concurrent or unsupported local write lock"):
                reason="Conflicting local work" if reason.startswith("Conflicting local work in run ") else "Claim rejected"
            with Hub(engine.path.parent.parent,project).db() as db:
                scheduler.init(db)
                scheduler.event(db,project,run,payload.get("task",""),"","BLOCKED",reason)
        raise
    if auto and result["index"]==2:
        request = dict(run=run,version=result["version"],action="qa",summary="qa")
        result = engine.apply(project,"qa-runner",**request,request=request,compact=True)
    return result


def measure(engine, project, args):
    """Refresh the token report at the points where a phase ends."""
    ends = args.command in ("build", "qa", "review") or getattr(args, "auto_qa", False) or getattr(args, "operation", "") == "apply"
    if ends and getattr(args, "run", None):
        from hub.metering import automatic
        line = automatic(engine, project, args.run)
        if line and sys.stderr.isatty():
            print(line, file=sys.stderr)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--compact",action="store_true")
    commands = parser.add_subparsers(dest="command", required=True)
    from hub import register

    register(commands)
    from hub import exchange, local
    local.register(commands)

    exchange.register(commands)
    from hub import lifecycle, brief, regression, connections, orchestrator, delegate, metering, ruleset
    delegate.register(commands)
    metering.register(commands)
    orchestrator.register(commands)
    regression.register(commands)
    connections.register(commands)
    lifecycle.register(commands)
    brief.register(commands)
    commands.add_parser("rules").add_argument("rule",nargs="?")
    commands.add_parser("inspect").add_argument("--run")
    commands.add_parser("skills")
    ruleset.register(commands)
    commands.add_parser("doctor").add_argument("--run")
    recovery = commands.add_parser("recover")
    recovery.add_argument("title")
    recovery.add_argument("context", type=Path)
    recovery.add_argument("--peer", type=Path)
    commands.add_parser("pair").add_argument("run")
    commands.add_parser("settings")
    commands.add_parser("ui").add_argument("--port", type=int, default=0)
    commands.add_parser("jobs")
    commands.add_parser("menu").add_argument("--plain",action="store_true")
    commands.add_parser("impact").add_argument("path", nargs="?")
    start = commands.add_parser("start")
    start.add_argument("mode")
    start.add_argument("title")
    commands.add_parser("status").add_argument("run", nargs="?", default="")
    for name in ("submit", "usage", "history", "approve", "review", "qa", "repair", "release", "share", "reconcile"):
        part = commands.add_parser(name)
        part.add_argument("run")
        if name == "submit":
            part.add_argument("--file", type=Path, action="append")
            part.add_argument("--auto-qa",action="store_true")
        if name in ("approve", "review", "qa", "repair", "release", "share", "reconcile"):
            part.add_argument("version", type=int)
        if name in ("review", "repair", "release"):
            part.add_argument("task")
        if name == "review":
            part.add_argument("decision", choices=["accept", "reject"])
            part.add_argument("--assessment", type=Path)
    board = commands.add_parser("dashboard")
    board.add_argument("run", nargs="?", default="")
    board.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    root = Path.home() / ".devagent"
    folder = args.root.absolute()
    require(".." not in folder.parts and all(x.casefold() != ".git" for x in folder.parts)
            and folder == folder.resolve() and folder.is_dir(), "Explicit regular project root required")
    require(not root.is_relative_to(folder) and not folder.is_relative_to(root)
            and root.resolve() == root, "State must be outside project")
    for item in ("data", "reports", "jobs", "data/workflow.db", "data/hub.db"):
        require((root / item).resolve() == root / item, "Unsafe storage link")
    (root / "data").mkdir(parents=True, exist_ok=True)
    engine = Factory(root, folder)
    project = hashlib.sha256(os.fsencode(folder)).hexdigest()
    from hub import recovery
    if args.command in ("dispatch","dispatch-status","dispatch-resume","dispatch-reconcile","pool-reset","routes"):
        result = orchestrator.execute(engine,root,project,args)
        print(json.dumps(result,ensure_ascii=False))
        if isinstance(result,dict) and (code:=outcome(result)):
            sys.exit(code)
        return
    if args.command=="report":
        return print(metering.execute(engine,project,args),end="" if not args.json else "\n")
    if args.command in ("draft","build"):
        result = delegate.execute(engine,root,project,args)
        measure(engine,project,args)
        print(json.dumps(result,ensure_ascii=False,separators=(",",":")))
        if code:=outcome(result):
            sys.exit(code)
        return
    if args.command in ("connect","connections","quota","budget"):
        return print(json.dumps(connections.execute(root,project,folder,args),ensure_ascii=False))
    if args.command in ("test","memory","today"):
        result = regression.execute(engine,project,args)
        print(json.dumps(result,ensure_ascii=False))
        if code:=outcome(result):
            sys.exit(code)
        return
    if args.command in ("inspect", "skills"):
        from hub import inspection
        return print(inspection.skills() if args.command == "skills" else inspection.panel(engine, project, args.run))
    if args.command=="rules":
        from hub.maintenance import registry,VERSION
        rules=registry()
        require(not args.rule or args.rule in rules,"Unknown rule ID")
        return print(json.dumps(dict(version=VERSION,rules={args.rule:rules[args.rule]} if args.rule else rules)))
    if args.command=="ruleset":
        return print(json.dumps(ruleset.execute(folder,args),ensure_ascii=False,separators=(",",":")))
    if args.command=="project-map":
        from hub.intelligence import project_map
        return print(json.dumps(project_map(engine,project,args.path),ensure_ascii=False))
    if args.command=="tokens":
        return print(json.dumps(brief.tokens(engine,project,args.run)))
    if args.command=="tasks":
        return print(json.dumps(brief.active(engine,project),ensure_ascii=False))
    if args.command in ("brief","continue"):
        result = brief.build(engine,project,args)
        return print(json.dumps(result,ensure_ascii=False,separators=(",",":")))
    if args.command=="watch":
        args.run = brief.select(engine,project,args.run)
        args.watch = True
        return dashboard(engine, project, folder, args)
    if args.command=="check":
        args.run = brief.select(engine,project,args.run)
        args.command = "doctor"
    if args.command in lifecycle.ACTIONS + lifecycle.CHECKS:
        return checked(lifecycle.execute(engine,project,args))
    if args.command == "doctor":
        if args.run:
            return checked(lifecycle.diagnose(engine,project,args.run,qa=True))
        return print(json.dumps(recovery.doctor(folder)))
    if args.command == "recover":
        return print(json.dumps(recovery.recover(engine, root, args)))
    if args.command == "pair":
        return print(json.dumps(recovery.pair(engine, project, args.run)))
    if args.command == "local":
        result = local.execute(engine, project, args)
        measure(engine, project, args)
        return print(result)
    if args.command in ("notes", "import-usage"):
        if args.command == "import-usage" or args.action == "sync":
            p = (args.file if args.command == "import-usage" else args.directory).expanduser().absolute()
            require(not any(x.casefold() == ".git" for x in p.parts) and p.resolve() == p and
                    not p.is_relative_to(folder) and not folder.is_relative_to(p),
                    "Exchange outside project only")
        return print(
            json.dumps(exchange.exchange(engine, project, args), ensure_ascii=False)
        )
    from hub import terminal

    if args.command == "settings":
        return terminal.settings(root, project, folder)
    if args.command == "jobs":
        return terminal.jobs(root, project)
    if args.command in ("menu", "impact"):
        from hub.navigation import impact, menu

        if args.command == "menu":
            if not args.plain and sys.stdin.isatty() and sys.stdout.isatty():
                from hub.navigation import interactive
                return interactive(engine,project,folder,root)
            return print(menu(engine, project, folder, ""))
        return print(json.dumps(impact(folder, args.path), ensure_ascii=False))
    if args.command == "ui":
        args.command, args.action = "hub", "ui"
    if args.command == "hub":
        if args.action in ("route", "work"):
            current = engine.read(project, args.run)
            require(current.get("factory") == 3 and current.get("protocol") == 6, "Legacy history is read-only")
            if args.action == "work":
                check_role(current, args.role)
                require(current["baseline"] == digest(snapshot(folder)[0]), "Baseline drift")
        from hub import dispatch

        return dispatch(root, engine, project, folder, args)
    if args.command == "dashboard":
        return dashboard(engine, project, folder, args)
    result = execute(engine, project, args)
    measure(engine, project, args)
    if args.compact and args.command == "status" and result.get("factory"):
        result = receipt(result)
    if args.compact and args.command in ("submit","start","qa"):
        task = next((k for k,v in result["tasks"].items() if v.get("lease")),None)
        result = dict(id=result["id"],version=result["version"],state=result["state"],
                      step=result["step"],ready=result["ready"],reports=result["reports"],
                      task=task,lease=result["tasks"][task]["lease"] if task else None,
                      verdict=result.get("qa",{}).get("verdict"))
        if args.command=="start" and (note:=ruleset.pointer(ruleset.active(folder))):
            result["project_rules"]=note
    print(
        json.dumps(
            result,
            ensure_ascii=False,
            separators=(",", ":"),
        )
    )
    if args.command in ("qa","submit") and (code:=outcome(result)):
        sys.exit(code)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        EOFError,
        subprocess.SubprocessError,
    ) as exc:
        sys.exit(str(exc) or "Cancelled")
