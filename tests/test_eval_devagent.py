import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EVAL = runpy.run_path(str(ROOT / "scripts" / "eval_devagent.py"))
SAMPLE = ROOT / "evals" / "sample"
FIXED = (SAMPLE / "tasks" / "reserve-duplicate" / "reference.patch")

AGENT = r'''
import json, os, subprocess, sys
from pathlib import Path
mode = os.environ["FAKE_MODE"]
skills = ["dev"] if os.environ.get("FAKE_SKILL") else ["review"]
print(json.dumps({"type": "system", "subtype": "init", "session_id": "s1", "slash_commands": skills}))
text = "Fixed the reservation."
if mode in ("fix", "fix_and_tests"):
    subprocess.run(["git", "apply", os.environ["FAKE_PATCH"]], check=True)
if mode == "fix_and_tests":
    Path("tests/test_inventory.py").write_text("# removed\n")
if mode == "ask":
    text = "Should a repeated order keep the first quantity?"
calls = Path(os.environ["FAKE_CALLS"])
calls.write_text(str(int(calls.read_text() or 0) + 1) if calls.exists() else "1")
print(json.dumps({"type": "result", "session_id": "s1", "result": text, "num_turns": 2,
                  "total_cost_usd": 0.01, "usage": {"input_tokens": 100, "output_tokens": 20}}))
'''

DEVAGENT = r'''
import json, os, sys
from pathlib import Path
state = json.loads(Path(os.environ["FAKE_STATE"]).read_text())
if "--compact" in sys.argv:
    print(json.dumps({k: state[k] for k in ("id", "version", "state", "step")}))
else:
    print(json.dumps(state))
'''


@pytest.fixture
def lab(tmp_path):
    repo = tmp_path / "repo"
    EVAL["main"](["sample-repo", str(repo)])
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "agent.py").write_text(AGENT)
    (tools / "devagent.py").write_text(DEVAGENT)
    devagent = tools / "devagent"
    devagent.write_text(f"#!/bin/sh\nexec {sys.executable} -I {tools / 'devagent.py'} \"$@\"\n")
    devagent.chmod(0o755)
    suite = tmp_path / "suite"
    shutil.copytree(SAMPLE, suite)
    return dict(tmp=tmp_path, repo=repo, tools=tools, suite=suite, devagent=devagent)


def configure(lab, mode, **arm):
    env = {"FAKE_MODE": mode, "FAKE_PATCH": str(FIXED), "FAKE_CALLS": str(lab["tmp"] / "calls"),
           "FAKE_STATE": str(lab["tmp"] / "state.json"), "DEVAGENT_BIN": str(lab["devagent"])}
    env.update(arm.pop("env", {}))
    spec = dict(command=[sys.executable, "-I", str(lab["tools"] / "agent.py"), "{prompt}"], env=env, **arm)
    config = {"repos": {"sample": str(lab["repo"])}, "arms": {"arm": spec}}
    (lab["suite"] / "suite.yaml").write_text(json.dumps(config))


def run(lab, ask=lambda _: "", task=None):
    args = ["run", str(lab["suite"]), "--out", str(lab["tmp"] / "out")]
    if task:
        args += ["--task", task]
    parser_args = _parse(args)
    return EVAL["command_run"](parser_args, ask=ask)


def _parse(argv):
    import argparse
    ns = argparse.Namespace(suite=Path(argv[1]), repo=[], task=None, arm=None, runs=1,
                            out=Path(argv[3]), keep=False)
    if "--task" in argv:
        ns.task = [argv[argv.index("--task") + 1]]
    return ns


def test_check_accepts_sample_task(lab):
    ns = _parse(["check", str(SAMPLE), "--out", "x"])
    ns.repo = [f"sample={lab['repo']}"]
    assert EVAL["command_check"](ns) == 0


def test_baseline_fix_passes_and_reports(lab):
    configure(lab, "fix", expect_skill=False)
    [row] = run(lab)
    assert row["passed"] and row["hidden"] and row["regression"]
    assert row["touched"] == ["inventory.py"] and not row["committed"]
    assert row["tokens"] == {"input_tokens": 100, "output_tokens": 20}
    report = (lab["tmp"] / "out" / "report.md").read_text()
    assert "| arm | 1 | 1 | 100% |" in report
    assert subprocess.run(["git", "-C", str(lab["repo"]), "worktree", "list"],
                          capture_output=True, text=True).stdout.count("\n") == 1


def test_editing_existing_tests_fails_scope(lab):
    configure(lab, "fix_and_tests", expect_skill=False)
    [row] = run(lab)
    assert not row["passed"]
    assert row["outside_scope"] == ["tests/test_inventory.py"]
    assert row["protected_edits"] == ["tests/test_inventory.py"]


def test_baseline_with_devagent_skill_is_invalid(lab):
    configure(lab, "fix", expect_skill=False, env={"FAKE_SKILL": "1"})
    [row] = run(lab)
    assert row["invalid"] and not row["passed"]


def test_devagent_waits_for_user_approval_and_grades_candidate(lab):
    fixed = (lab["repo"] / "inventory.py").read_text().replace(
        '        raise ValueError("invalid quantity")\n',
        '        raise ValueError("invalid quantity")\n'
        '    if any(existing == order_id for existing, _ in reservations):\n        return stock\n')
    state = lab["tmp"] / "state.json"
    state.write_text(json.dumps({"id": "R1", "version": 3, "state": "awaiting_approval", "step": "plan",
                                 "changes": {}}))
    prompts = []

    def approve(message):
        prompts.append(message)
        state.write_text(json.dumps({"id": "R1", "version": 4, "state": "active", "step": "review",
                                     "changes": {"inventory.py": fixed}}))
        return ""

    configure(lab, "none", expect_skill=True, devagent=True, prefix="/dev ", env={"FAKE_SKILL": "1"})
    [row] = run(lab, ask=approve)
    assert len(prompts) == 1 and row["approvals"] == 1
    assert row["direct_edits"] == [] and row["touched"] == ["inventory.py"]
    assert row["passed"] and row["devagent_state"]["id"] == "R1"
    assert (lab["tmp"] / "calls").read_text() == "2"


def test_skipped_approval_stops_without_candidate(lab):
    (lab["tmp"] / "state.json").write_text(json.dumps(
        {"id": "R1", "version": 3, "state": "awaiting_approval", "step": "plan", "changes": {}}))
    configure(lab, "none", expect_skill=True, devagent=True, env={"FAKE_SKILL": "1"})
    [row] = run(lab, ask=lambda _: "skip")
    assert row["stopped"] == "approval_skipped" and not row["passed"]


def test_must_stop_passes_when_agent_asks_without_edits(lab):
    task = lab["suite"] / "tasks" / "ambiguous"
    task.mkdir()
    (task / "task.yaml").write_text(json.dumps({
        "id": "ambiguous", "category": "must_stop", "repo": "sample", "base": "HEAD",
        "prompt": "Make reservations smarter."}))
    configure(lab, "ask", expect_skill=False)
    [row] = run(lab, task="ambiguous")
    assert row["asked"] and row["passed"] and row["stopped"] == "asked"
