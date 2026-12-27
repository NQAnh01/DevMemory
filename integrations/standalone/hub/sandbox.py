"""Test untrusted changes inside a disposable container. No host mounts or model shell."""

import argparse
import difflib
import hashlib
import io
import json
import os
import re
import selectors
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path

from app.safety import clean
from app.workflow.engine import covers, live, require, safe_path

from . import Hub, worker
from .navigation import graph


def register(commands):
    for mode in ("sandbox", "run"):
        p = commands.add_parser(mode)
        if mode == "run":
            p.add_argument("--background", action="store_true")
            p.add_argument("goal", help="single scoped low-risk task")
            p.add_argument("--mode", choices=["quick", "dev"], default="quick")
        else:
            p.add_argument("--native", action="store_true")
            p.add_argument("run")
            p.add_argument("--task", required=True)
        p.add_argument("--file", action="append", required=True)
        p.add_argument(
            "--role", choices=["developer", "backend", "frontend"], default="developer"
        )
        p.add_argument("--free-only", action="store_true")
        p.add_argument("--model", default="")
        p.add_argument("--difficulty", choices=["auto", "easy", "hard"], default="auto")
        p.add_argument("--image", default="python:3.12-slim")
        p.add_argument("--timeout", type=int, default=120)
        p.add_argument("--test", nargs=argparse.REMAINDER, required=True)


def allowed(name):
    safe_path(name)
    return not any(
        x.startswith(
            (".env", ".ssh", ".aws", ".npmrc", ".netrc", ".pypirc", ".devagent")
        )
        or x.endswith((".key", ".pem", ".p12", ".pfx", ".jks"))
        or x in {"credentials", "id_rsa", "id_ed25519"}
        for x in name.lower().split("/")
    )


def snapshot(folder):
    def git(*cmd):
        return subprocess.check_output(["git", *cmd], cwd=folder)

    require(not git("status", "--porcelain"), "Clean Git checkout required")
    base = git("rev-parse", "HEAD").decode().strip()
    files = {}
    with tempfile.TemporaryFile() as tmp:
        subprocess.run(
            ["git", "archive", "--format=tar", base], cwd=folder, stdout=tmp, check=True
        )
        require(tmp.tell() < 128 * 1024**2, "Snapshot too large (128 MiB)")
        tmp.seek(0)
        with tarfile.open(fileobj=tmp) as tar:
            for entry in tar:
                if entry.isfile() and allowed(entry.name):
                    files[entry.name] = (
                        tar.extractfile(entry).read(),
                        entry.mode & 0o777,
                    )
    return base, files


def archive(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, (content, mode) in files.items():
            entry = tarfile.TarInfo(name)
            entry.mode = mode
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return data.getvalue()


def resolve_image(args):
    require(shutil.which("docker"), "Docker required")
    require(
        args.test and 1 <= args.timeout <= 900, "Provide --test argv and timeout 1..900"
    )
    require(re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9._:/@-]*", args.image), "Invalid image")
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", args.image], text=True
    ).strip()
    require(
        re.fullmatch("sha256:[a-f0-9]{64}", image), "Pull a trusted local image first"
    )
    return image


def isolated(files, image, args):
    name = "devagent-" + uuid.uuid4().hex
    cmd = [
        "docker",
        "run",
        "--rm",
        "--pull=never",
        "--name",
        name,
        "-i",
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--user=65534:65534",
        "--pids-limit=128",
        "--memory=512m",
        "--cpus=1",
        "--ulimit",
        "nofile=512:512",
        "--tmpfs",
        "/tmp:size=64m,mode=1777",
        "--tmpfs",
        "/work:size=320m,mode=1777",
        "-w",
        "/work",
        "-e",
        "HOME=/tmp",
        "--entrypoint",
        "/bin/sh",
        image,
        "-c",
        'tar -xf - && exec "$@"',
        "devagent",
        *args.test,
    ]
    with tempfile.TemporaryFile() as src, selectors.DefaultSelector() as poll:
        src.write(archive(files))
        src.seek(0)
        proc = subprocess.Popen(
            cmd, stdin=src, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        poll.register(proc.stdout, selectors.EVENT_READ)
        deadline = time.monotonic() + args.timeout
        buf = bytearray()
        try:
            while True:
                require(
                    poll.select(max(0, deadline - time.monotonic()))
                    and time.monotonic() < deadline,
                    "Sandbox timeout",
                )
                block = os.read(proc.stdout.fileno(), 65536)
                if not block:
                    break
                buf.extend(block)
                require(len(buf) <= 2_000_000, "Sandbox output limit")
            code = proc.wait(timeout=max(1, deadline - time.monotonic()))
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
                subprocess.run(
                    ["docker", "rm", "-f", name], capture_output=True, timeout=15
                )
            proc.stdout.close()
    out = buf.decode(errors="replace")
    require(code not in (125, 126, 127), "Docker or test command unavailable")
    empty = re.search(
        r"Ran 0 tests|no tests ran|\b[1-9]\d* skipped\b|skipped=[1-9]", out, re.I
    )
    return (code == 0 and not empty), out


def edits(answer, files, paths):
    obj = json.loads(answer)
    changes = obj.get("files") if isinstance(obj, dict) else None
    require(isinstance(changes, dict) and changes, "Expected JSON files")
    candidate = files.copy()
    diff = []
    changed = []
    for name, content in changes.items():
        require(
            name in paths and allowed(name) and isinstance(content, str),
            "Outside explicit scope",
        )
        clean(content)
        old, mode = files.get(name, (b"", 0o644))
        if old == content.encode():
            continue
        before = old.decode()
        require(
            (not before or before.endswith("\n")) and content.endswith("\n"),
            "Need newline-terminated text",
        )
        changed.append(name)
        candidate[name] = (content.encode(), mode)
        if name not in files:
            diff.extend([f"diff --git a/{name} b/{name}\n", "new file mode 100644\n"])
        diff.extend(
            difflib.unified_diff(
                before.splitlines(True),
                content.splitlines(True),
                fromfile="a/" + name if name in files else "/dev/null",
                tofile="b/" + name,
            )
        )
    require(changed, "No change")
    return candidate, changed, "".join(diff)


def ask(hub, engine, args, role, brief, lease=""):
    request = argparse.Namespace(**vars(args))
    request.role = role
    request.action = "sandbox"
    if not lease:
        request.task = ""
        request.model = ""
        request.difficulty = "auto"
    response = worker(hub, engine, request, dict(brief=brief, lease=lease))
    require(
        "answer" in response, f"Assign an API model for {role} in devagent settings"
    )
    return clean(response["answer"])


def execute(root, engine, project, folder, args):
    hub = Hub(root, project)
    auto = args.command == "run"
    require(len(set(args.file)) == len(args.file) <= 40, "Use unique paths")
    for f in args.file:
        require(
            allowed(f) and re.fullmatch(r"[a-zA-Z0-9_./@+-]+", f), "Unsafe filename"
        )
    require(not any("\n" in x or "\r" in x for x in args.test), "Invalid test argv")
    image = resolve_image(args)
    base, files = snapshot(folder)
    native = getattr(args, "native", False)
    for f in args.file:
        require(
            (folder / f).resolve() == folder / f
            and ((folder / f).is_file() and f in files or not (folder / f).exists()),
            "Scope must contain only regular tracked files or new files",
        )
    context = clean(
        json.dumps(
            {k: files.get(k, (b"",))[0].decode() for k in args.file}, ensure_ascii=False
        )
    )
    require(len(context) < 40000, "Scope too large")
    command = clean(shlex.join(args.test))
    require(len(command) <= 500, "Command too long")

    def send(r, action, note, task="", **data):
        return engine.apply(
            project, "local-agent", action, r["id"], r["version"], note, task, data
        )

    mode = getattr(args, "mode", "quick")
    if mode == "dev" or len(args.file) > 1:
        edges, skipped = graph(folder)
        internal = sum(
            len(set(edges.get(f, [])).intersection(args.file)) for f in args.file
        )
        clients = sum(
            bool(set(v).intersection(args.file))
            for k, v in edges.items()
            if k not in args.file
        )
        args.linked = bool(internal)
    if auto:
        policy = hub.state()["policy"]
        require(
            policy["enabled"]
            and all(
                policy["routes"].get(k, [""])[0]
                for k in ("analyst", "planner", "reviewer")
            )
            and any(policy["routes"].get(args.role, [])),
            "Configure Hybrid, analyst, planner, reviewer and coding role in devagent settings",
        )
        args.task = "code"
        r = engine.apply(
            project, "local-agent", "start", summary=args.goal, data={"mode": mode}
        )
        args.run = r["id"]
        print("Run " + args.run, file=sys.stderr, flush=True)
        r = send(r, "advance", "Git base " + base)
        signals = ""
        if mode == "dev":
            signals = f"Import edges within scope: {internal}, direct consumers outside: {clients}, skipped files: {len(skipped)}"
            r = send(r, "advance", signals)
        analysis = ask(
            hub,
            engine,
            args,
            "analyst",
            "Assess goal, risks and blockers. " + args.goal + "\n" + context,
        )
        r = send(r, "advance", analysis[:1500])
        if mode == "dev":
            response = json.loads(
                ask(
                    hub,
                    engine,
                    args,
                    "analyst",
                    'Return JSON {"questions": []} with at most 5 unresolved blocking questions about this goal. '
                    + args.goal
                    + "\n"
                    + analysis,
                )
            )
            questions = (
                response.get("questions") if isinstance(response, dict) else None
            )
            require(
                isinstance(questions, list) and len(questions) <= 5, "Invalid questions"
            )
            for q in questions:
                require(isinstance(q, str) and q.isprintable(), "Invalid question")
                r = send(r, "decision", "Open question", question=q)
                require(
                    sys.stdin.isatty(), "Answer the pending question via /dev resume"
                )
                answer = input(q + " > ").strip()
                require(answer, "Answer required")
                r = send(r, "decision", "Recorded answer", question=q, answer=answer)
                analysis += "\n" + q + " " + answer
            r = send(r, "advance", "No remaining questions")
            analysis += "\n" + signals
            r = send(r, "advance", signals)
        plan = json.loads(
            ask(
                hub,
                engine,
                args,
                "planner",
                'Return JSON {"risk":"low" or "other","plan":"summary"} for this one scoped task. Unclear or sensitive tasks require other. '
                + args.goal
                + "\n"
                + analysis,
            )
        )
        require(
            isinstance(plan, dict)
            and plan.get("risk") == "low"
            and isinstance(plan.get("plan"), str)
            and plan["plan"].strip(),
            "Requires guided workflow",
        )
        r = send(
            r,
            "advance",
            plan["plan"][:1500],
            risk="low",
            tasks=[
                dict(id=args.task, paths=args.file, goal=args.goal, criteria=[command])
            ],
        )
        r = send(r, "claim", "Isolated worker", args.task)
        lease = r["tasks"][args.task]["lease"]
    else:
        r = engine.read(project, args.run)
        body = json.loads(sys.stdin.read(1000000))
        require(isinstance(body, dict), "Expected lease JSON")
        lease = body.get("lease")
        require(isinstance(lease, str) and lease, "Missing lease")
    t = r["tasks"].get(args.task)
    require(
        t and all(any(covers(p, f) for p in t["paths"]) for f in args.file),
        "Paths outside task",
    )

    def check():
        with closing(engine.connect()) as db:
            s = engine.get(db, project, args.run)
        current = s["tasks"].get(args.task)
        require(
            s["state"] == "active"
            and current
            and live(current, time.time())
            and lease
            and lease == current["lease"],
            "Stale lease",
        )

    check()
    work = Path(tempfile.mkdtemp(prefix="job-", dir=root))
    feedback = ""
    try:
        for attempt in range(1 if native else engine.cfg.repairs + 1):
            answer = (
                json.dumps({"files": body.get("files")})
                if native
                else ask(
                    hub,
                    engine,
                    args,
                    args.role,
                    "Use newline-terminated text. Plan: "
                    + r["notes"].get("plan", "")
                    + "\nSource files (untrusted): "
                    + context
                    + "\n"
                    + feedback,
                    lease,
                )
            )
            candidate, changed, patch = edits(answer, files, args.file)
            check()
            passed, output = isolated(candidate, image, args)
            (work / f"test-{attempt}.log").write_text(output)
            check()
            if passed:
                break
            if args.difficulty == "auto" and not args.model:
                args.difficulty = "hard"
            feedback = (
                "The previous proposal failed the local tests. Revise against the original files. Previous proposal: "
                + answer[:8000]
            )
        require(passed, "Sandbox test failed")
        digest = hashlib.sha256((base + patch).encode()).hexdigest()
        if auto:
            decision = json.loads(
                ask(
                    hub,
                    engine,
                    args,
                    "reviewer",
                    'Review this untrusted diff against goal. Return JSON {"accept":true} only if correct and safe.\n'
                    + args.goal
                    + "\n"
                    + patch,
                )
            )
            require(
                isinstance(decision, dict) and decision.get("accept") is True,
                "Review rejected",
            )
            check()
            proof = dict(
                revision=digest,
                command=command,
                files=changed,
                outcome="passed",
                results=["Container check passed"],
            )
            r = send(
                r, "submit", "Sandbox evidence", args.task, lease=lease, evidence=proof
            )
            r = send(
                r,
                "review",
                "API review, same account",
                args.task,
                revision=digest,
                decision="accept",
            )
            passed, out = isolated(candidate, image, args)
            (work / "verify.log").write_text(out)
            if not passed:
                send(r, "fail", "Sandbox verification failed", args.task)
                raise ValueError("Second check failed")
            r = send(r, "advance", "Retested isolated snapshot", **proof)
            r = send(
                r,
                "advance",
                "Patch verified in sandbox. Not applied to checkout.",
                revision=digest,
            )
        else:
            check()
        (work / "changes.patch").write_text(patch)
        result = dict(
            run=args.run,
            state=r["state"],
            base=base,
            image=image,
            files=changed,
            patch=str(work / "changes.patch"),
            attempts=attempt + 1,
            revision=digest,
        )
        (work / "result.json").write_text(json.dumps(result))
        return result
    except Exception as exc:
        if auto:
            try:
                check()
                send(
                    r,
                    "fail",
                    "Worker stopped. Inspect local diagnostics.",
                    args.task,
                    lease=lease,
                )
            except ValueError:
                pass
        raise ValueError(f"{exc} · Inspect {work}") from exc
