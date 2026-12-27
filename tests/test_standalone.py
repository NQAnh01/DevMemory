import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_local_workflow(tmp_path):
    home = tmp_path / "user home"
    project = tmp_path / "repo"
    project.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    subprocess.run(
        [
            "git",
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.invalid",
            "commit",
            "--allow-empty",
            "-qm",
            "base",
        ],
        cwd=project,
        check=True,
    )
    nested = project / "src"
    nested.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    env = dict(os.environ, HOME=str(home), PYTHONPATH=str(other))
    (other / "yaml.py").write_text("raise RuntimeError('project import')")
    # Exercise the real installer and CLI offline using the test interpreter.
    local = home / ".devagent"

    def hub(cmd, ok=True):
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import runpy,sys; hub=runpy.run_path(sys.argv[1]);sys.exit(int(hub[sys.argv[2]](['standalone'])))",
                str(ROOT / "scripts/ai_hub.py"),
                cmd,
            ],
            env=env,
            capture_output=True,
            text=True,
        )
        assert result.returncode == (0 if ok else 1), result.stderr

    hub("install")
    hub("status")
    workflow = home / ".gemini/antigravity/global_workflows/dev.md"
    assert "Standalone" in workflow.read_text()
    assert len(list(workflow.parent.glob("dev*.md"))) == 5
    for name in ["dev-plan", "dev-review", "dev-settings", "dev-status"]:
        alias = workflow.with_name(name + ".md")
        assert (
            alias.is_file()
            and alias.read_bytes()
            == (home / ".gemini/config/workflows" / alias.name).read_bytes()
        )
    assert "devagent menu" in workflow.read_text()
    assert (
        workflow.read_bytes() == (home / ".gemini/config/workflows/dev.md").read_bytes()
    )
    (local / "venv").symlink_to(sys.prefix)

    def call(*args, cwd=project, body=None, error=None):
        p = subprocess.run(
            [local / "bin/devagent", *args],
            cwd=cwd,
            input=json.dumps(body),
            env=env,
            text=True,
            capture_output=True,
        )
        if error:
            assert p.returncode and error in p.stderr, p
            return
        assert not p.returncode, p.stderr
        return json.loads(p.stdout)

    def board(*args, cwd=project):
        return subprocess.check_output(
            [local / "bin/devagent", "dashboard", *args], cwd=cwd, env=env, text=True
        )

    assert "No runs" in board()
    r = call("start", "dev", "new feature")
    rid = r["id"]
    assert call("status", cwd=other) == {"runs": []}
    call("status", rid, cwd=other, error="Unknown run")
    assert call("status", rid, cwd=nested)["id"] == rid

    def send(action="advance", task="", error=None, **data):
        nonlocal r
        receipt = call(
            "submit",
            rid,
            body=dict(
                version=r["version"],
                action=action,
                task=task,
                summary="checked",
                data=data,
            ),
            error=error,
        )
        if receipt:
            r = receipt

    send("pause")
    assert "Paused" in board(rid)
    send("resume")
    for phase in ("context", "explore", "analyze", "clarify", "impact"):
        if phase == "analyze":
            output = board(cwd=nested)
            assert rid in output and "🔄 [3/9] Analyze" in output and "22%" in output
            assert "No runs" in board(cwd=other)
        assert r["step"] == phase
        send()
    send(
        tasks=[dict(id="A", goal="feature", paths=["src"], criteria=["works"])],
        risk="low",
    )
    send("claim", "A")
    assert "Workers    1/2" in board()
    lease = r["tasks"]["A"]["lease"]
    (nested / "a.py").write_text("def add(a,b): return a+b\nassert add(2,3)==5\n")

    def verify():
        result = json.loads(
            subprocess.check_output(
                [
                    sys.executable,
                    "-I",
                    local / "skills/dev/devagent.py",
                    "check",
                    "--scope",
                    "src",
                    "--",
                    sys.executable,
                    "src/a.py",
                ],
                cwd=project,
                env=env,
            )
        )
        return dict(
            revision=result["revision"],
            command="python src/a.py",
            files=result["files"],
            results=["addition passed"],
            outcome=result["outcome"],
        )

    proof = verify()
    send("submit", "A", lease=lease, evidence=proof)
    send("review", "A", revision=proof["revision"], decision="accept")
    send(**verify())
    send(revision=proof["revision"])
    assert r["state"] == "completed"
    assert "100%" in board() and "Completed" in board()
    assert call("history", rid)["events"][0][0] == r["version"]
    assert call("usage", rid)["total"] > 0
    r = call("start", "guided", "manual")
    rid = r["id"]
    for _ in range(5):
        send()
    send(
        tasks=[dict(id="A", goal="feature", paths=["src"], criteria=["works"])],
        risk="migration",
    )
    assert r["state"] == "awaiting_approval"
    assert "Awaiting approval" in board()
    send("approve", error="Invalid action")
    call("approve", rid, str(r["version"]), error="Manual terminal")
    import pty

    master, slave = pty.openpty()
    try:
        os.write(master, b"approve\n")
        approved = subprocess.run(
            [local / "bin/devagent", "approve", rid, str(r["version"])],
            cwd=project,
            env=env,
            stdin=slave,
            capture_output=True,
            timeout=10,
        )
        assert approved.returncode == 0, approved.stderr
    finally:
        os.close(master)
        os.close(slave)
    assert call("status", rid)["state"] == "active"
    workflow.write_text("mine")
    hub("install", False)
    assert workflow.read_text() == "mine"
