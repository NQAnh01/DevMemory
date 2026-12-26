"""Opt-in Codex CLI acceptance run on a clean, detached DevMemory checkout."""

import argparse
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen

import yaml

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8765"
TARGET = "tests/test_devagent_live.py"


def inspect_stream(lines):
    children = set()
    done = set()
    usage = None
    thread = None
    for line in lines:
        event = json.loads(line)
        if event.get("type") == "thread.started":
            thread = event.get("thread_id")
        if event.get("type") == "turn.completed":
            usage = event.get("usage")
        item = event.get("item") or {}
        if (
            item.get("type") != "collab_tool_call"
            or event.get("type") != "item.completed"
        ):
            continue
        if (
            item.get("tool") in ("spawn_agent", "spawnAgent")
            and item.get("status") == "completed"
        ):
            children.update(item.get("receiver_thread_ids", []))
        for key, state in (item.get("agents_states") or {}).items():
            if state.get("status") == "completed":
                done.add(key)
    return {
        "thread": thread,
        "spawned": sorted(children),
        "completed_children": sorted(children & done),
        "cli_turn_usage": usage,
    }


def attach_usage(summary, run):
    """Only inspect the fresh thread IDs returned by this execution."""
    sessions = Path(os.getenv("CODEX_HOME", Path.home() / ".codex")) / "sessions"
    paths = []
    for thread in [summary["thread"], *summary["spawned"]]:
        if not isinstance(thread, str) or not re.fullmatch("[0-9a-fA-F-]{36}", thread):
            return False
        matches = list(sessions.glob(f"*/*/*/rollout-*-{thread}.jsonl"))
        if len(matches) != 1 or matches[0].is_symlink():
            return False
        paths.append(matches[0])
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "skills/dev/codex_usage.py"),
            run,
            *map(str, paths),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        return False
    summary["session_usage"] = json.loads(result.stdout)
    return True


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def run(worktree, scratch):
    if (worktree / TARGET).exists():
        raise SystemExit("Expected an unused test target")
    (scratch / "config").mkdir()
    (scratch / "config/projects.yaml").write_text(
        yaml.safe_dump(
            {"projects": {"devmemory": {"name": "DevMemory", "roots": [str(worktree)]}}}
        )
    )
    token = secrets.token_hex(32)
    env = {
        **os.environ,
        "PYTHONPATH": str(worktree),
        "ROOT_USER": "owner",
        "ROOT_PASSWORD": secrets.token_hex(24),
        "MCP_TOKEN": token,
        "PUBLIC_ORIGIN": "",
    }
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
            "--no-access-log",
        ],
        cwd=scratch,
        env=env,
    )
    try:
        for _ in range(60):
            time.sleep(0.25)
            if proc.poll() is not None:
                raise SystemExit("Test server failed. Port 8765 must be free.")
            try:
                with urlopen(BASE + "/health", timeout=1) as response:
                    if (
                        proc.poll() is None
                        and response.status == 200
                        and (scratch / "data/workflow.db").exists()
                    ):
                        break
            except OSError:
                pass
        else:
            raise SystemExit("No isolated MCP server")
        prompt = f"""dev Use skills/dev/SKILL.md and references in this repo, real DevMemory MCP mode dev from context to completed. Identify workspace {worktree}.
I explicitly approve this low-risk scope: add only {TARGET} with a regression test that a worker claim hides overlapping tasks from ready and a status read never discloses leases.
Spawn a real read-only explorer and then a separate real reviewer after edits. Wait for each. No recursion, commits, deployment or other edits. Coordinator alone uses MCP and keeps leases. Record the scope decision. One task, independent false because one MCP account, risk low. Use {sys.executable} -m pytest -q {TARGET} tests/test_workflow.py. Use skills/dev/devagent.py snapshot for evidence.
One workflow transition per model response. Never simulate tools, report blockers."""
        with (scratch / "events").open("w+") as output:
            result = subprocess.run(
                [
                    "codex",
                    "exec",
                    "--json",
                    "--sandbox",
                    "workspace-write",
                    "--enable",
                    "multi_agent_v2",
                    "-c",
                    f'mcp_servers.devmemory.url="{BASE}/mcp"',
                    "-c",
                    'mcp_servers.devmemory.bearer_token_env_var="DEVAGENT_TEST_TOKEN"',
                    "-c",
                    'shell_environment_policy.exclude=["DEVAGENT_TEST_TOKEN"]',
                    "-",
                ],
                input=prompt,
                stdout=output,
                text=True,
                check=False,
                cwd=worktree,
                env={**os.environ, "DEVAGENT_TEST_TOKEN": token},
                timeout=1200,
            )
            output.seek(0)
            summary = inspect_stream(output)
        with sqlite3.connect(scratch / "data/workflow.db") as db:
            runs = db.execute(
                "SELECT id,json_extract(body,'$.state') FROM runs"
            ).fetchall()
        summary["runs"] = runs
        measured = len(runs) == 1 and attach_usage(summary, runs[0][0])
        print(json.dumps(summary, indent=2))
        if (
            result.returncode
            or not measured
            or not summary["cli_turn_usage"]
            or len(summary["completed_children"]) < 2
            or len(runs) != 1
            or runs[0][1] != "completed"
        ):
            raise SystemExit(
                "Incomplete CLI evidence. Check login, host capabilities and session logs."
            )
        status = subprocess.check_output(
            ["git", "status", "--porcelain", "--untracked-files=all"],
            text=True,
            cwd=worktree,
        )
        if (
            status.strip() != "?? " + TARGET
            or git("rev-parse", "HEAD")
            != subprocess.check_output(
                ["git", "rev-parse", "HEAD"], cwd=worktree, text=True
            ).strip()
        ):
            raise SystemExit("Unexpected worktree changes")
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        required=True,
        action="store_true",
        help="Uses authenticated Codex quota. Retains the worktree.",
    )
    parser.parse_args()
    worktree = Path(tempfile.mkdtemp(prefix="devagent-live-")) / "devmemory"
    git("worktree", "add", "--detach", str(worktree), "HEAD")
    print("Review retained worktree", worktree, flush=True)
    with tempfile.TemporaryDirectory(prefix="devagent-test-") as d:
        run(worktree, Path(d))


if __name__ == "__main__":
    main()
