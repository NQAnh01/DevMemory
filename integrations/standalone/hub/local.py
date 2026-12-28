"""Finite local operations only. No raw command, revision or option passthrough."""
import difflib
import json
import os
import uuid
from contextlib import contextmanager
from pathlib import Path
import re
import subprocess

from app.workflow.engine import require
from .factory import confirm, package, verify_receipt
from .snapshot import candidate, digest, snapshot

READS = {
    "status": ["status", "--porcelain", "--ignore-submodules=all", "--no-renames"],
    "diff": ["diff", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all"],
    "staged": ["diff", "--cached", "--no-ext-diff", "--no-textconv", "--ignore-submodules=all"],
    "history": ["log", "-20", "--no-show-signature", "--format=%h %s"],
}


def register(commands):
    sub = commands.add_parser("local").add_subparsers(dest="operation", required=True)
    for name in READS:
        sub.add_parser(name)
    for name in ("apply", "stage", "reconcile-write"):
        cmd = sub.add_parser(name)
        cmd.add_argument("run")
        cmd.add_argument("version", type=int)


def client(root):
    metadata = root / ".git"
    require(metadata.is_dir() and not metadata.is_symlink(), "Select a regular local repository root")
    exe = next((p for p in ("/usr/bin/git", "/usr/local/bin/git") if Path(p).is_file()), None)
    require(exe, "Git unavailable")
    env = dict(PATH="/usr/bin:/bin", HOME="/dev/null", GIT_CONFIG_NOSYSTEM="1",
               GIT_CONFIG_GLOBAL="/dev/null", GIT_OPTIONAL_LOCKS="0",
               GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1")
    base = [exe, "--no-pager", "--literal-pathspecs", "--no-replace-objects",
            "--git-dir=" + str(metadata), "--work-tree=" + str(root),
            "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
            "-c", "protocol.allow=never", "-c", "gc.auto=0",
            "-c", "maintenance.auto=false", "-c", "submodule.recurse=false"]

    def run(args, data=b""):
        require(args[0] in {"config", "status", "diff", "log", "apply", "add", "ls-files", "cat-file", "hash-object"},
                "Unsupported local operation")
        result = subprocess.run([*base, *args], cwd=root, env=env, input=data,
                                capture_output=True, timeout=30,
                                umask=0o022 if args[0] == "apply" else 0o077)
        require(result.returncode == 0, result.stderr.decode(errors="replace") or "Local check failed")
        return result.stdout

    names = run(["config", "--local", "--no-includes", "--name-only", "--list", "-z"])
    require(not any(k.lower().startswith((b"filter.", b"include.", b"includeif.",
                b"core.worktree", b"core.sshcommand", b"extensions.partialclone",
                b"credential.", b"diff.external", b"core.alternaterefscommand"))
                    for k in names.split(b"\0")), "Review local filters/includes manually")
    return run


def patch(files, changes):
    lines = []
    for path, value in changes.items():
        require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._/-]*", path), "Manual path review required")
        original = files.get(path, (b"",))[0].decode()
        require((not original or original.endswith("\n")) and value.endswith("\n"),
                "Manual review required for missing final newline")
        lines.extend(difflib.unified_diff(original.splitlines(True), value.splitlines(True),
                                           "a/" + path if path in files else "/dev/null",
                                           "b/" + path))
    return "".join(lines).encode()


def preflight(run, root, current, index, changes, stage):
    for p, text in changes.items():
        raw = text.encode()
        require(run(["hash-object", "--stdin", "--path=" + p], raw) ==
                run(["hash-object", "--stdin", "--no-filters"], raw),
                "BLOCKED: Git attributes transform approved bytes")
        if stage and current[p][1] == 0o755:
            require(run(["config", "--bool", "core.filemode"]).strip() == b"true",
                    "BLOCKED: executable mode cannot be verified")
    require(snapshot(root)[0] == current and run(["ls-files", "--stage", "-z"]) == index,
            "BLOCKED: concurrent workspace or index edit")


@contextmanager
def exclusive(root):
    require(os.name == "posix", "BLOCKED: local locking unavailable")
    import fcntl
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("BLOCKED: concurrent or unsupported local write lock") from None
        yield
    finally:
        os.close(fd)


def execute(engine, project, args):
    if args.operation in READS:
        return client(engine.folder)(READS[args.operation]).decode(errors="replace")
    with exclusive(engine.folder):
        return write_local(engine, project, args)


def write_local(engine, project, args):
    root = engine.folder
    op = args.operation
    require(op in ("apply", "stage", "reconcile-write"), "Local operation only")
    run = client(root)
    r = engine.read(project, args.run)
    require(r.get("factory") == 3 and r["version"] == args.version
            and r["state"] == "completed" and r.get("review") == "APPROVED"
            and r["approval"] == package(r)
            and r["candidate"] == digest([r["package"], r["changes"]]),
            "Verified candidate required")
    verify_receipt(r)
    if op in ("apply","stage"):
        from contextlib import closing
        from .factory import check_overlaps
        with closing(engine.connect()) as db:
            check_overlaps(db,project,r["id"],r["changes"])
    if op in ("apply", "stage") and r.get("recovery"):
        from contextlib import closing
        from .recovery import peer_check
        with closing(engine.connect()) as db:
            peer_check(engine, db, r, True)
    journal = Path(r["manifest"]).parent / "pending-write.json"
    require(journal.resolve() == journal, "Unsafe journal")
    if op == "reconcile-write":
        require(journal.is_file(), "No interrupted write")
        pending = json.loads(journal.read_text())
        require(pending["candidate"] == r["candidate"], "Wrong pending candidate")
        observed = dict(files=digest(snapshot(root)[0]), index=digest(run(["ls-files","--stage","-z"])))
        confirm(dict(r, pending=pending, observed=observed), op)
        require(observed == dict(files=digest(snapshot(root)[0]), index=digest(run(["ls-files","--stage","-z"]))),
                "Workspace changed during reconciliation")
        journal.rename(journal.with_name("reviewed-" + uuid.uuid4().hex + ".json"))
        return "Acknowledged only. Inspect local files and index before any new operation."
    require(not journal.exists(), "BLOCKED: inspect local changes and reconcile-write first")
    confirm(r, op)
    if r.get("protocol") == 6:
        from .factory import ledger_rows
        require(r["qa"]["ledger"] == digest(ledger_rows(engine.path.parent.parent, project, args.run)),
                "Dispatch ledger changed since QA")
    verify_receipt(r)
    current, files = snapshot(root)
    paths = sorted(r["changes"])
    index = run(["ls-files", "--stage", "-z"])
    def record_intent():
        with journal.open("x") as stream:
            json.dump(dict(candidate=r["candidate"], operation=op, paths=paths,
                           files=digest(current), index=digest(index)), stream)
            stream.flush()
            os.fsync(stream.fileno())
        require(snapshot(root)[0] == current and run(["ls-files","--stage","-z"]) == index,
                "BLOCKED: drift during write preparation")
    expected = current.copy()
    def entries(raw):
        return {item.split(b"\t", 1)[1]: item.split(b"\t", 1)[0] for item in raw.split(b"\0") if item}

    if op == "apply":
        require(digest(current) == r["baseline"], "Local work changed")
        from . import scope, maintenance
        maintenance.inspect(files,r["changes"],r["plan"].get("maintenance",{}),r["plan"].get("new_tests",[]),r["plan"].get("conventions"))
        regions, edits = scope.combine(r["tasks"])
        scope.check(files, regions, r["changes"], edits)
        require(all(p not in files or files[p][1] in (0o644, 0o755) for p in paths),
                "Nonstandard permissions. Apply manually")
        data = patch(files, r["changes"])
        run(["apply", "--check", "--whitespace=nowarn", "-"], data)
        require(snapshot(root)[0] == current, "Local work changed")
        require(run(["ls-files", "--stage", "-z"]) == index, "Index drift before apply")
        for path in paths:
            expected[path] = [digest(r["changes"][path].encode()), current.get(path, [None, 0o644])[1]]
        preflight(run, root, current, index, r["changes"], False)
        record_intent()
        run(["apply", "--whitespace=nowarn", "-"], data)
        require(snapshot(root)[0] == expected and run(["ls-files", "--stage", "-z"]) == index,
                "BLOCKED: unexpected post-apply changes. Inspect local work, no automatic rollback")
    else:
        # Derive the expected tree from the immutable approved manifest.
        baseline = json.loads(Path(r["manifest"]).read_text())
        require(digest(baseline) == r["baseline"], "Baseline changed")
        for p in paths:
            previous = run(["ls-files", "--stage", "-z", "--", p])
            if p in baseline:
                require(previous and digest(run(["cat-file", "blob", ":" + p])) == baseline[p][0],
                        "Pre-existing local edits. Stage manually")
            else:
                require(not previous, "Existing index entry")
            baseline[p] = [digest(r["changes"][p].encode()), baseline.get(p, [None, 0o644])[1]]
        require(current == baseline, "Candidate drift")
        require(not run(["diff", "--cached", "--name-only", "-z", "--", *paths]),
                "Existing staged work. Stage manually")
        require(not run(["ls-files", "-u", "--", *paths]), "Unmerged files")
        require(snapshot(root)[0] == current and run(["ls-files", "--stage", "-z"]) == index,
                "Workspace or index drift before stage")
        run(["add", "--dry-run", "--", *paths])
        preflight(run, root, current, index, r["changes"], True)
        record_intent()
        run(["add", "--", *paths])
        before, after = entries(index), entries(run(["ls-files", "--stage", "-z"]))
        for path in paths:
            key = path.encode()
            mode = b"100755" if current[path][1] == 0o755 else b"100644"
            require(after.get(key, b"").split(b" ")[0] == mode
                    and digest(run(["cat-file", "blob", ":" + path])) == current[path][0],
                    "BLOCKED: staged bytes or mode differ, inspect index")
            before.pop(key, None)
            after.pop(key)
        require(before == after and snapshot(root)[0] == current,
                "BLOCKED: unexpected post-stage changes. Inspect index, no automatic rollback")
    journal.unlink()
    return op + " " + r["candidate"]
