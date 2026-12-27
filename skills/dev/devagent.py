"""Local-only runtime helpers. Never execute commands supplied by the server."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.etree import ElementTree


if Path(__file__).resolve().is_relative_to(Path.home() / ".devagent"):
    raise SystemExit("Legacy helper disabled in Standalone. Use devagent qa.")


def git(*args):
    return subprocess.check_output(["git", *args])


def snapshot(base):
    """Cover tracked changes, deletions and new nonignored files, without git add."""
    commit = (
        git("rev-parse", "--verify", "--end-of-options", base + "^{commit}")
        .strip()
        .decode()
    )
    changed = git(
        "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", commit, "--"
    )
    new = git("ls-files", "--others", "--exclude-standard", "-z")
    files = sorted(set((changed + new).split(b"\0")) - {b""})
    digest = hashlib.sha256(commit.encode())
    digest.update(
        git("diff", "--no-ext-diff", "--no-textconv", "--binary", commit, "--")
    )
    fingerprints = {}
    for raw in files:
        path = Path(os.fsdecode(raw))
        if path.is_symlink() or any(p.is_symlink() for p in path.parents):
            raise ValueError("Inspect symlinks manually")
        digest.update(raw + b"\0")
        item = hashlib.sha256(b"deleted")
        if path.exists():
            digest.update(str(path.stat().st_mode).encode() + b"\0")
            with path.open("rb") as src:
                item = hashlib.file_digest(src, "sha256")
                item.update(str(path.stat().st_mode).encode())
                digest.update(item.digest())
        fingerprints[os.fsdecode(raw)] = item.hexdigest()
    return {
        "base": commit,
        "revision": digest.hexdigest(),
        "fingerprints": fingerprints,
        "files": [os.fsdecode(p) for p in files],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["snapshot", "check", "worktree", "doctor"])
    parser.add_argument("--base", default="HEAD")
    parser.add_argument("--scope", action="append", default=[])
    argv = sys.argv[1:]
    idx = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:idx])
    args.command = argv[idx + 1 :]
    os.chdir(os.fsdecode(git("rev-parse", "--show-toplevel").rstrip(b"\n")))
    before = snapshot(args.base)
    if args.action == "worktree":
        if (
            before["files"]
            or before["base"] != git("rev-parse", "HEAD").decode().strip()
        ):
            parser.error("Use a clean HEAD to create an isolated worktree")
        path = Path(tempfile.mkdtemp(prefix="devagent-")) / "worker"
        git("worktree", "add", "--detach", str(path), before["base"])
        print(json.dumps({"path": str(path), "base": before["base"]}))
        return
    if args.action == "doctor":
        print(
            json.dumps(
                {
                    "python": sys.version.split()[0],
                    "git": git("--version").decode().strip(),
                    "base": before["base"],
                    "dirty": bool(before["files"]),
                }
            )
        )
        return

    def validate(info):
        if args.scope and any(
            not any(p == s or p.startswith(s + "/") for s in args.scope)
            for p in info["files"]
        ):
            parser.error("Changes outside assigned scope")

    validate(before)
    if args.action == "check":
        if not args.command:
            parser.error("Specify a trusted local command after --")
        cmd = args.command
        is_pytest = Path(cmd[0]).name in ("pytest", "py.test", "pytest.exe") or cmd[
            1:3
        ] == ["-m", "pytest"]
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "result.xml"
            if is_pytest:
                if any(arg.startswith(("--junitxml", "--junit-xml")) for arg in cmd):
                    parser.error("DevAgent needs its own pytest XML report")
                cmd = [*cmd, "--junitxml=" + str(report)]
            result = subprocess.run(
                cmd,
                check=False,
                stdout=sys.stderr,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            )
            outcome = "failed" if result.returncode else "passed"
            if is_pytest and not result.returncode:
                if not report.is_file():
                    parser.error("Missing pytest evidence")
                suites = list(ElementTree.parse(report).iter("testsuite"))
                totals = {
                    k: sum(int(s.get(k, "0")) for s in suites)
                    for k in ("tests", "skipped", "failures", "errors")
                }
                before["pytest"] = totals
                if totals["skipped"] or not totals["tests"]:
                    outcome = "skipped"
                if totals["failures"] or totals["errors"]:
                    outcome = "failed"
        after = snapshot(before["base"])
        validate(after)
        if any(before[k] != v for k, v in after.items()):
            parser.error("Workspace changed during verification")
        before.update(
            exit_code=result.returncode,
            outcome=outcome,
        )
        print(json.dumps(before))
        raise SystemExit(result.returncode or (0 if outcome == "passed" else 1))
    print(json.dumps(before))


if __name__ == "__main__":
    main()
