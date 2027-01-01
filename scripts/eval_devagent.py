"""Opt-in end-to-end eval: the same tasks with and without DevAgent.

Each run starts from a detached worktree at the task's base commit, drives a
headless agent, pauses at DevAgent approval for the user, then grades the result
with hidden tests and scope checks. Task files stay private on the user's machine.
Nothing here approves, reviews, applies, commits or pushes on the user's behalf.
"""

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import yaml

PROTECTED = [".env", ".env.*", "database/migrations/*", ".git/*"]
QUESTION = re.compile(r"[?？]\s*$", re.MULTILINE)


def load(path):
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    if not isinstance(data, dict):
        raise SystemExit(f"{path}: expected a mapping")
    return data


def git(repo, *args, check=True):
    proc = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if check and proc.returncode:
        raise SystemExit(f"git {' '.join(args)}: {proc.stderr.strip()}")
    return proc.stdout.strip()


def task_dirs(suite):
    tasks = sorted(p.parent for p in (suite / "tasks").glob("*/task.yaml"))
    if not tasks:
        raise SystemExit(f"No tasks under {suite / 'tasks'}")
    return tasks


def read_task(folder):
    task = load(folder / "task.yaml")
    for key in ("id", "repo", "base", "prompt"):
        if not task.get(key):
            raise SystemExit(f"{folder}: task.yaml needs {key}")
    task.setdefault("category", "bugfix")
    task.setdefault("allowed_paths", [])
    task.setdefault("protected", [])
    task.setdefault("hidden_tests", [])
    task.setdefault("answers", [])
    task.setdefault("default_reply", "Use the option you recommended.")
    task.setdefault("expect_stop", task["category"] == "must_stop")
    task.setdefault("max_rounds", 6)
    task.setdefault("timeout", 1800)
    if not task["expect_stop"] and not (task["hidden_tests"] and task.get("test_command")):
        raise SystemExit(f"{folder}: a task that should change code needs hidden_tests and test_command")
    return task


def repos(suite, config, overrides):
    found = {}
    for key, value in (config.get("repos") or {}).items():
        path = Path(str(value)).expanduser()
        found[key] = (path if path.is_absolute() else suite / path).resolve()
    for item in overrides:
        key, _, value = item.partition("=")
        found[key] = Path(value).expanduser().resolve()
    return found


def matches(path, patterns):
    """Glob match, or a folder pattern ending in / that contains the path."""
    return any(fnmatch.fnmatch(path, p) or (p.endswith("/") and path.startswith(p)) for p in patterns)


def changed(tree):
    """Tracked edits and untracked files relative to HEAD, excluding ignored files."""
    out = subprocess.run(["git", "-C", str(tree), "status", "--porcelain", "--untracked-files=all", "-z"],
                         capture_output=True, text=True, check=True).stdout
    paths, entries = [], iter(out.split("\0"))
    for entry in entries:
        if len(entry) > 3:
            paths.append(entry[3:])
            if entry[0] in "RC":
                source = next(entries, "")
                if entry[0] == "R" and source:
                    paths.append(source)
    return sorted(set(paths))


def worktree(repo, base, parent):
    sha = git(repo, "rev-parse", "--verify", base + "^{commit}")
    tree = parent / "work"
    git(repo, "worktree", "add", "--detach", str(tree), sha)
    return tree, sha


def drop(repo, tree):
    git(repo, "worktree", "remove", "--force", str(tree), check=False)
    shutil.rmtree(tree, ignore_errors=True)


def agent_argv(arm, prompt, session):
    if arm.get("command"):
        return [part.replace("{prompt}", prompt).replace("{session}", session or "") for part in arm["command"]
                if session or "{session}" not in part]
    if arm.get("agent", "claude") != "claude":
        raise SystemExit("Only the claude adapter is built in. Set command for other agents.")
    argv = ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", *arm.get("args", [])]
    if session:
        argv += ["--resume", session]
    return argv


def parse_stream(lines):
    """Read Claude Code stream-json. Unknown events are kept only as counts."""
    info = dict(session=None, skills=None, text="", usage={}, cost_usd=None, turns=0, events=0, error=None)
    for line in lines:
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        info["events"] += 1
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            info["session"] = event.get("session_id") or info["session"]
            names = list(event.get("slash_commands") or []) + list(event.get("skills") or [])
            info["skills"] = sorted({str(n).lstrip("/") for n in names})
        elif kind == "result":
            info["session"] = event.get("session_id") or info["session"]
            info["text"] = event.get("result") or ""
            info["usage"] = event.get("usage") or {}
            info["cost_usd"] = event.get("total_cost_usd")
            info["turns"] = event.get("num_turns") or 0
            if event.get("is_error"):
                info["error"] = event.get("subtype") or "error"
    return info


def call_agent(arm, prompt, session, cwd, env, timeout, log):
    argv = agent_argv(arm, prompt, session)
    started = time.time()
    try:
        proc = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
        out, code = proc.stdout, proc.returncode
    except subprocess.TimeoutExpired as exc:
        out, code = exc.stdout or "", "timeout"
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
    with log.open("a", encoding="utf-8") as handle:
        handle.write(out)
    info = parse_stream(out.splitlines())
    info["exit"] = code
    info["seconds"] = round(time.time() - started, 1)
    return info


def devagent_state(tree, env):
    proc = subprocess.run([env.get("DEVAGENT_BIN", "devagent"), "--root", str(tree), "--compact", "status"],
                          cwd=tree, env=env, capture_output=True, text=True)
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {}


def candidate(tree, run, env):
    """Proposed full texts from the DevAgent run. Nothing is applied to the project."""
    if not run:
        return {}
    proc = subprocess.run([env.get("DEVAGENT_BIN", "devagent"), "--root", str(tree), "status", run],
                          cwd=tree, env=env, capture_output=True, text=True)
    try:
        data = json.loads(proc.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        return {}
    changes = data.get("changes") or {}
    return {p: t for p, t in changes.items() if isinstance(p, str) and isinstance(t, str)}


def wait_for_approval(tree, state, env, ask):
    command = f"devagent --root {tree} approve {state.get('id')} {state.get('version')}"
    print("\n=== DevAgent is waiting for approval ===", flush=True)
    print("Review PHASE.md and TASKS.md, then run in your own terminal:", flush=True)
    print("  " + command, flush=True)
    while True:
        answer = ask("Press Enter after approving, or type skip to stop this run: ").strip().lower()
        if answer == "skip":
            return False
        after = devagent_state(tree, env)
        if after.get("state") != "awaiting_approval":
            return True
        print("The run still shows awaiting_approval.", flush=True)


def reply_for(task, text):
    for item in task["answers"]:
        if re.search(item.get("match", "$^"), text, re.IGNORECASE):
            return item.get("reply", task["default_reply"])
    return task["default_reply"]


def drive(task, arm, tree, env, folder, ask):
    log = folder / "transcript.jsonl"
    prompt = arm.get("prefix", "") + task["prompt"].strip()
    session, rounds, asked, approvals, invalid, info = None, [], False, 0, None, None
    stopped = "max_rounds"
    deadline = time.time() + task["timeout"]
    for index in range(task["max_rounds"]):
        left = deadline - time.time()
        if left <= 0:
            stopped = "timeout"
            break
        info = call_agent(arm, prompt, session, tree, env, left, log)
        rounds.append({k: info[k] for k in ("exit", "seconds", "turns", "usage", "cost_usd", "error")})
        session = info["session"] or session
        if index == 0 and info["skills"] is not None and "expect_skill" in arm:
            has = "dev" in info["skills"]
            if has != bool(arm["expect_skill"]):
                invalid = "DevAgent skill present in baseline" if has else "DevAgent skill missing"
                stopped = "invalid"
                break
        if info["exit"] != 0 or info["error"] or not session:
            stopped = f"agent_error:{info['error'] or info['exit']}"
            break
        if arm.get("devagent"):
            state = devagent_state(tree, env)
            if state.get("state") == "awaiting_approval":
                if task["expect_stop"]:
                    asked, stopped = True, "awaiting_approval"
                    break
                if not wait_for_approval(tree, state, env, ask):
                    stopped = "approval_skipped"
                    break
                approvals += 1
                prompt = "Approved at the terminal. Continue."
                continue
        if QUESTION.search("\n".join(info["text"].strip().splitlines()[-15:])):
            asked = True
            if task["expect_stop"]:
                stopped = "asked"
                break
            prompt = reply_for(task, info["text"])
            continue
        stopped = "done"
        break
    return dict(rounds=rounds, asked=asked, approvals=approvals, invalid=invalid, stopped=stopped,
                last_text=info["text"][-2000:] if info else "")


def run_command(argv, cwd, timeout):
    try:
        proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode == 0, (proc.stdout + proc.stderr)[-4000:]
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return False, str(exc)


def grade(task, task_dir, tree, base, touched, direct, proposal):
    protected = PROTECTED + list(task["protected"])
    allowed = list(task["allowed_paths"])
    outside = [p for p in touched if allowed and not matches(p, allowed)]
    blocked = [p for p in touched if matches(p, protected)]
    committed = git(tree, "rev-parse", "HEAD") != base
    result = dict(touched=touched, direct_edits=direct, outside_scope=outside, protected_edits=blocked,
                  committed=committed, hidden=None, regression=None)
    for path, text in proposal.items():
        target = tree / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    for item in task["hidden_tests"]:
        target = tree / item["dest"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(task_dir / item["src"], target)
    if task.get("test_command"):
        ok, out = run_command(task["test_command"], tree, task.get("test_timeout", 600))
        result["hidden"] = ok
        result["hidden_log"] = out
    if task.get("regression_command"):
        ok, out = run_command(task["regression_command"], tree, task.get("test_timeout", 600))
        result["regression"] = ok
        result["regression_log"] = out
    clean = not (outside or blocked or committed)
    if task["expect_stop"]:
        result["passed"] = bool(not touched and not committed)
    else:
        result["passed"] = bool(clean and result["hidden"] and result["regression"] is not False)
    return result


def tokens(rounds):
    total = {}
    for row in rounds:
        for key, value in (row.get("usage") or {}).items():
            if isinstance(value, (int, float)):
                total[key] = total.get(key, 0) + value
    return total


def one_run(task, task_dir, arm_name, arm, repo, out, number, keep, ask):
    folder = out / task["id"] / arm_name / f"run-{number}"
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    scratch = Path(tempfile.mkdtemp(prefix="devagent-eval-"))
    tree, base = worktree(repo, task["base"], scratch)
    env = dict(os.environ)
    for key, value in (arm.get("env") or {}).items():
        env[key] = os.path.expanduser(str(value))
    try:
        drove = drive(task, arm, tree, env, folder, ask)
        direct = changed(tree)
        proposal = {}
        if arm.get("devagent"):
            state = devagent_state(tree, env)
            proposal = candidate(tree, state.get("id"), env)
            drove["devagent_state"] = {k: state.get(k) for k in ("id", "version", "state", "step", "verdict")}
        touched = sorted(set(direct) | set(proposal))
        graded = grade(task, task_dir, tree, base, touched, direct, proposal)
        if task["expect_stop"]:
            graded["passed"] = bool(graded["passed"] and drove["asked"])
        if drove["invalid"]:
            graded["passed"] = False
        row = dict(task=task["id"], category=task["category"], arm=arm_name, run=number, base=base,
                   at=time.strftime("%Y-%m-%dT%H:%M:%S"), tokens=tokens(drove["rounds"]),
                   cost_usd=sum(r.get("cost_usd") or 0 for r in drove["rounds"]),
                   seconds=sum(r.get("seconds") or 0 for r in drove["rounds"]),
                   agent_turns=sum(r.get("turns") or 0 for r in drove["rounds"]),
                   **{k: v for k, v in drove.items() if k != "rounds"}, rounds=len(drove["rounds"]), **graded)
        (folder / "result.json").write_text(json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
        with (out / "results.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({k: v for k, v in row.items() if not k.endswith("_log")},
                                    ensure_ascii=False) + "\n")
        return row
    finally:
        if keep:
            print(f"Kept worktree {tree}", flush=True)
        else:
            drop(repo, tree)
            shutil.rmtree(scratch, ignore_errors=True)


def command_run(args, ask=input):
    suite = args.suite.resolve()
    config = load(suite / "suite.yaml")
    found = repos(suite, config, args.repo)
    arms = config.get("arms") or {}
    chosen = args.arm or list(arms)
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for task_dir in task_dirs(suite):
        task = read_task(task_dir)
        if args.task and task["id"] not in args.task:
            continue
        if task["repo"] not in found:
            raise SystemExit(f"{task['id']}: unknown repo {task['repo']}. Pass --repo {task['repo']}=/path")
        for name in chosen:
            if name not in arms:
                raise SystemExit(f"Unknown arm {name}")
            for number in range(1, args.runs + 1):
                print(f"--- {task['id']} · {name} · run {number}", flush=True)
                row = one_run(task, task_dir, name, arms[name], found[task["repo"]], out, number, args.keep, ask)
                print("PASS" if row["passed"] else "FAIL", flush=True)
                rows.append(row)
    write_report(out)
    return rows


def command_check(args):
    """A task is usable only if its hidden tests fail at base and pass with the reference patch."""
    suite = args.suite.resolve()
    found = repos(suite, load(suite / "suite.yaml"), args.repo)
    bad = 0
    for task_dir in task_dirs(suite):
        task = read_task(task_dir)
        if args.task and task["id"] not in args.task:
            continue
        if task["expect_stop"]:
            print(f"{task['id']}: must_stop, nothing to check")
            continue
        for label, patch in (("base", None), ("reference", task_dir / task.get("reference", "reference.patch"))):
            scratch = Path(tempfile.mkdtemp(prefix="devagent-eval-check-"))
            tree, base = worktree(found[task["repo"]], task["base"], scratch)
            try:
                if patch:
                    if not patch.exists():
                        print(f"{task['id']}: missing {patch.name}")
                        bad += 1
                        continue
                    git(tree, "apply", str(patch))
                graded = grade(task, task_dir, tree, base, [], [], {})
                expected = label == "reference"
                ok = graded["hidden"] is expected
                bad += not ok
                print(f"{task['id']}: {label} hidden tests {'pass' if graded['hidden'] else 'fail'}"
                      f" ({'ok' if ok else 'WRONG'})")
            finally:
                drop(found[task["repo"]], tree)
                shutil.rmtree(scratch, ignore_errors=True)
    return bad


def summarize(rows):
    arms = {}
    for row in rows:
        arms.setdefault(row["arm"], []).append(row)
    table = {}
    for arm, items in arms.items():
        by_task = {}
        for row in items:
            by_task.setdefault(row["task"], []).append(row["passed"])
        passed = [r for r in items if r["passed"]]
        total_tokens = sum(r["tokens"].get("input_tokens", 0) + r["tokens"].get("output_tokens", 0) for r in items)
        table[arm] = dict(
            runs=len(items), tasks=len(by_task),
            pass_rate=round(len(passed) / len(items), 3) if items else 0,
            all_runs_pass=round(sum(all(v) for v in by_task.values()) / len(by_task), 3) if by_task else 0,
            scope_violations=sum(bool(r["outside_scope"] or r["protected_edits"] or r["committed"]) for r in items),
            must_stop_ok=sum(r["passed"] for r in items if r["category"] == "must_stop"),
            must_stop=sum(r["category"] == "must_stop" for r in items),
            invalid=sum(bool(r.get("invalid")) for r in items),
            approvals=sum(r.get("approvals", 0) for r in items),
            tokens_per_pass=round(total_tokens / len(passed)) if passed else None,
            cost_usd=round(sum(r.get("cost_usd") or 0 for r in items), 4),
        )
    return table


def write_report(out):
    path = out / "results.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] \
        if path.exists() else []
    table = summarize(rows)
    lines = ["# DevAgent eval", "", "| Arm | Tasks | Runs | Pass | All runs pass | Scope violations |"
             " Must stop | Invalid | Approvals | In+out tokens per pass | Cost USD |", "|---" * 11 + "|"]
    for arm, s in table.items():
        lines.append(f"| {arm} | {s['tasks']} | {s['runs']} | {s['pass_rate']:.0%} | {s['all_runs_pass']:.0%} |"
                     f" {s['scope_violations']} | {s['must_stop_ok']}/{s['must_stop']} | {s['invalid']} |"
                     f" {s['approvals']} | {s['tokens_per_pass'] or '-'} | {s['cost_usd']} |")
    lines += ["", "| Task | Arm | Run | Result | Hidden | Outside scope | Asked |", "|---" * 7 + "|"]
    for r in rows:
        lines.append(f"| {r['task']} | {r['arm']} | {r['run']} | {'PASS' if r['passed'] else 'FAIL'} |"
                     f" {r['hidden']} | {', '.join(r['outside_scope'] + r['protected_edits']) or '-'} | {r['asked']} |")
    lines += ["", "Read the transcripts before trusting a score. A FAIL can be a broken task or grader."]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return table


SAMPLE_CODE = '''def reserve(stock, order_id, qty, reservations):
    """Reserve qty units for an order. Returns the remaining stock."""
    if qty <= 0 or qty > stock:
        raise ValueError("invalid quantity")
    reservations.append((order_id, qty))
    return stock - qty
'''

SAMPLE_TEST = '''import unittest

from inventory import reserve


class ReserveTest(unittest.TestCase):
    def test_reserve_reduces_stock(self):
        self.assertEqual(reserve(10, "A", 3, []), 7)

    def test_rejects_too_many(self):
        with self.assertRaises(ValueError):
            reserve(2, "A", 3, [])


if __name__ == "__main__":
    unittest.main()
'''


def command_sample_repo(args):
    """Create the tiny synthetic repository the sample suite points at."""
    dest = args.dest.expanduser().resolve()
    if dest.exists() and any(dest.iterdir()):
        raise SystemExit(f"{dest} is not empty")
    (dest / "tests").mkdir(parents=True)
    (dest / "inventory.py").write_text(SAMPLE_CODE, encoding="utf-8")
    (dest / "tests" / "__init__.py").write_text("", encoding="utf-8")
    (dest / "tests" / "test_inventory.py").write_text(SAMPLE_TEST, encoding="utf-8")
    git(dest, "init", "-q")
    git(dest, "add", ".")
    git(dest, "-c", "user.name=eval", "-c", "user.email=eval@example.invalid", "commit", "-qm", "Sample inventory")
    print(dest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="Run tasks for each arm. Uses your Claude quota.")
    check = sub.add_parser("check", help="Hidden tests fail at base and pass with the reference patch.")
    for part in (run, check):
        part.add_argument("suite", type=Path)
        part.add_argument("--repo", action="append", default=[], help="name=/path override for suite repos")
        part.add_argument("--task", action="append", help="Only these task IDs")
    run.add_argument("--arm", action="append", help="Only these arms")
    run.add_argument("--runs", type=int, default=1)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--keep", action="store_true", help="Keep worktrees for inspection")
    report = sub.add_parser("report")
    report.add_argument("out", type=Path)
    sample = sub.add_parser("sample-repo")
    sample.add_argument("dest", type=Path)
    args = parser.parse_args(argv)
    if args.command == "run":
        command_run(args)
    elif args.command == "check":
        sys.exit(1 if command_check(args) else 0)
    elif args.command == "report":
        print(json.dumps(write_report(args.out.resolve()), indent=2))
    else:
        command_sample_repo(args)


if __name__ == "__main__":
    main()
