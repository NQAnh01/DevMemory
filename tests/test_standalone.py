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
    nested = project / "src"
    nested.mkdir()
    other = tmp_path / "other"
    other.mkdir()
    trap = tmp_path / "git"
    trap.write_text("#!/bin/sh\ntouch " + str(tmp_path / "called") + "\nexit 99\n")
    trap.chmod(0o755)
    env = dict(os.environ, HOME=str(home), PYTHONPATH=str(other),
               PATH=str(tmp_path) + ":" + os.environ["PATH"])
    original = "def add(x,y): return x-y\nlegacy = 42\n"
    (project / "calc.py").write_text(original)
    (project / "calc.py").chmod(0o644)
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

    def call(*args, cwd=project, body=None, error=None, code=0):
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
        assert p.returncode==code, p.stderr
        return json.loads(p.stdout)

    def board(*args, cwd=project):
        return subprocess.check_output(
            [local / "bin/devagent", "dashboard", *args], cwd=cwd, env=env, text=True
        )

    assert "No runs" in board()
    call("start", "verify", "cannot self certify", error="Use qa")
    r = call("start", "dev", "new feature")
    rid = r["id"]
    assert call("continue")["id"] == rid
    assert call("brief",rid,"--find","add")["excerpts"][0]["line"] == 1
    assert call("status", cwd=other) == {"runs": []}
    call("status", rid, cwd=other, error="Unknown run")
    assert call("--root", str(project), "status", rid, cwd=nested)["id"] == rid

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
    assert "Discovery" in board()
    assert call("impact", "calc.py")["imports"] == []
    assert call("hub", "config")["enabled"] is False
    assert "Standalone" in subprocess.check_output([local / "bin/devagent", "menu"],
                                                   cwd=project, env=env, text=True)
    for args in (["settings"], ["run", "--background"], ["update"]):
        p = subprocess.run([local / "bin/devagent", *args], input="0\n", text=True,
                           capture_output=True, cwd=project, env=env)
        assert (p.returncode == 0) == (args == ["settings"])
    send("claim", "A", error="Phase 1")
    fact = dict(file="calc.py", line=1, finding="subtracts", quote=original.splitlines()[0])
    q = dict(id="D1", topic="operation", question="operation?", options=["sum", "product"],
             recommendation="sum", source=fact, depends=[])
    send("frontier", questions=[q])
    send("plan", error="Invalid phase")
    send("decision", D1="sum")
    send("frontier", questions=[q], error="Repeated")
    send("frontier", questions=[dict(q, id="D2", question="which calculation?", depends=["D1"])],
         error="Repeated")
    context = dict(citations={k:[0] for k in ("callers","contracts","rules","legacy","contradictions","rationale")}, roots=["calc.py"], facts=[fact], decisions=["D1"], callers="fixture only",
                   rules="no format", contracts="integer", legacy="keep constant", resolutions={},
                   contradictions="D1 resolved", unknowns=[], rationale="all callers checked")
    context["facts"].append(dict(file="calc.py",line=2,quote="legacy = 42",finding="constant"))
    context["citations"]["legacy"] = [1]
    send("context", **dict(context, facts=[dict(fact, quote="wrong")]), error="quote")
    plan = dict(cleanup="fixture-only", invariants={"AC-2": dict(
                    file="calc.py", line=2, quote="legacy = 42", finding="constant preserved")}, intent="sum", rules="no formatting", flow="call add", impact="calc",
                dependencies="none", contracts="int", reuse="add", risks="wrong sign",
                non_goals="UI", preserve="legacy", allowed_behavior="add only",
                facts=[fact], unknowns=[], kind="FUNC-ONLY", risk="low",
                image=os.getenv("DEVAGENT_QA_IMAGE", "sha256:" + "0"*64),
                waivers=dict(negative="integers only", boundary="no bounds", retry="pure function"),
                regression_files=[], review_policy="local",
                audit_na={k:"isolated arithmetic only" for k in ("API_CONTRACT_STATUS",
                    "SECURITY_L1_STATUS", "SAST_STATUS", "OFFLOAD_VERIFY_STATUS")},
                prohibited="legacy", validation="add via QA", inputs=["calc.py"], ac={"AC-1": dict(given="[2,3]", when="add",
                                                    then="5", coverage=["normal"]),
                    "AC-2": dict(given="constant", when="legacy", then="42", coverage=["regression"])},
                tasks=[dict(id="A", goal="add", needs=[], regions={"calc.py": [1, 1]},
                            criteria=["AC-1", "AC-2"])])
    send("plan", **dict(plan, unknowns=["contract"]), error="Open frontier")
    send("plan", **plan, error="Gate 1")
    send("context", **context)
    send("plan", **plan)
    assert "Awaiting approval" in board()
    send("approve", error="Invalid action")
    send("resume", error="pending gates")
    call("approve", rid, str(r["version"]), error="Manual terminal")
    call("approve", rid, "1", error="Stale version")

    def manual(command, token, *rest):
        import pty
        master, slave = pty.openpty()
        try:
            os.write(master, (command + " " + token + "\n").encode())
            prefix = ["local"] if command in ("apply", "stage") else []
            p = subprocess.run([local / "bin/devagent", *prefix, command, rid, str(r["version"]), *rest],
                               cwd=project, env=env, stdin=slave, capture_output=True, timeout=20)
            assert p.returncode == 0, p.stderr
        finally:
            os.close(master)
            os.close(slave)
        return call("status", rid)

    r = manual("approve", r["package"])
    send("claim", "A")
    assert "Workers    1/1" in board()
    lease = r["tasks"]["A"]["lease"]
    cases = [dict(id="TC-1", ac="AC-1", category="normal", input="[2,3]",
                  action="add", expected="5"),
             dict(id="TC-2", ac="AC-2", category="regression", input="constant",
                  action="legacy", expected="42")]
    for change in ({"input":"[4,1]"}, {"action":"subtract"}, {"expected":"6"}):
        send("submit", "A", error="coverage", lease=lease,
             cases=[dict(cases[0], **change), cases[1]],
             files={"calc.py": original.replace("x-y", "x+y")})
    send("submit", "A", error="region", lease=lease, cases=cases,
         files={"calc.py": "def add(x,y): return x+y # legacy = 42\n"})
    for bad in ("def add(x,y): return x+y\nlegacy = 43\n", original.replace("x-y", "x - y")):
        send("submit", "A", error="edit" if "x - y" in bad else "region",
             lease=lease, cases=cases, files={"calc.py": bad})
    send("submit", "A", error="coverage", lease=lease, cases=[],
         files={"calc.py": original.replace("x-y", "x+y")})
    send("submit", "A", lease=lease, cases=cases, files={"calc.py": original.replace("x-y", "x*y")})
    assert "qa" not in r and r["index"] == 2
    send("review", error="Invalid action")
    if os.getenv("DEVAGENT_QA_IMAGE"):
        # Kill only the disposable installed CLI after Docker returns and before DB completion.
        driver = local / "runtime/hub/sandbox.py"
        original_driver = driver.read_bytes()
        try:
            driver.write_bytes(original_driver + b"""
_original_verify = verify
def verify(*args):
    report = _original_verify(*args)
    assert report["verdict"] == "FAIL", report
    os.kill(os.getpid(), 9)
""")
            killed = subprocess.run([local / "bin/devagent", "qa", rid, str(r["version"])],
                                    env=env, cwd=project, capture_output=True, timeout=60)
            assert killed.returncode == -9, killed.stderr
        finally:
            driver.write_bytes(original_driver)
        call("qa", rid, str(r["version"]), error="interrupted QA")
        r = manual("reconcile", r["candidate"])
    r = call("qa", rid, str(r["version"]),code=2 if os.getenv("DEVAGENT_QA_IMAGE") else 3)
    assert r["state"] == "blocked"
    if os.getenv("DEVAGENT_QA_IMAGE"):
        assert r["qa"]["verdict"] == "FAIL", r["qa"]
        r = manual("repair", r["candidate"], "A")
        send("claim", "A")
        reply = call("--compact","submit",rid,"--auto-qa",body=dict(
            version=r["version"],action="submit",summary="repair",task="A",
            data=dict(lease=r["tasks"]["A"]["lease"],cases=cases,
                      files={"calc.py":original.replace("x-y","x+y")})))
        assert reply["verdict"]=="PASS" and "changes" not in reply
        r = call("status",rid)
        assert r["version"]==reply["version"]
        assert r["qa"]["verdict"] == "PASS" and r["state"] == "active"
        r = manual("review", r["receipt"], "A", "accept")
        assert "100%" in board() and "Completed" in board()
        assert "APPROVED" in (Path(r["reports"]) / "QA_REPORT.md").read_text()
    assert call("history", rid)["events"][0][0] == r["version"]
    assert call("usage", rid)["total"] > 0
    assert (project / "calc.py").read_text() == original
    assert not (tmp_path / "called").exists()
    # Local operations are explicit. Preserve an unrelated staged file and a dirty edit.
    def git(*argv):
        return subprocess.check_output(["/usr/bin/git", *argv], cwd=project, env=env)

    git("init", "-q")
    unrelated = project / ".local-note"
    unrelated.write_text("staged")
    git("add", ".local-note")
    unrelated.write_text("dirty")
    def local_read(op):
        return subprocess.check_output([local / "bin/devagent", "local", op],
                                       cwd=project, env=env, text=True)
    assert ".local-note" in local_read("status")
    assert "+dirty" in local_read("diff")
    assert "+staged" in local_read("staged")
    for forbidden in ("commit", "push", "commit-tree", "update-ref", "send-pack",
                      "merge", "rebase", "reset", "checkout", "pull"):
        call("local", forbidden, error="invalid choice")
    if os.getenv("DEVAGENT_QA_IMAGE"):
        (project / "calc.py").chmod(0o644)
        manual("apply", r["candidate"])
        assert (project / "calc.py").read_text() == original.replace("x-y", "x+y")
        feature=call("memory","--path","calc.py")["features"][0]
        assert feature["lessons"][0]["state"]=="repaired" and not feature["stale"]
        assert call("memory","--learn",rid,"--case","TC-1","--cause","Wrong arithmetic operator",
                    "--prevent","Retain the addition regression")["stored"]
        feature=call("memory","--path","calc.py")["features"][0]
        assert feature["lessons"][0]["prevention"]=="Retain the addition regression"
        subsequent=call("start","dev","related change")
        recalled=call("brief",subsequent["id"],"--find","add")
        assert recalled["history_hints"][0]["lessons"][0]["case"]=="TC-1"
        assert not recalled["approval"] and not recalled["decisions"]
        before = call("status",rid)
        assert call("test",rid,"--original")["verdict"]=="PASS"
        assert call("test","--all")["verdict"]=="PASS"
        assert call("memory","--path","calc.py")["features"][0]["changed"]==[]
        (project/"calc.py").write_text(original)
        def failed(*params):
            result = subprocess.run([local/"bin/devagent","test",*params],cwd=project,env=env,
                                    capture_output=True,text=True)
            assert result.returncode==2, result.stderr
            return json.loads(result.stdout)
        regression = failed("--affected")
        assert regression["verdict"]=="FAIL"
        assert failed(rid,"--failed")["attempts"][0]["cases"]=={"TC-1":"FAIL"}
        assert call("status",rid)==before
        assert len(call("today")["retests"])==4
        history = call("test","history")["history"]
        assert len({item["attempt"] for item in history})==4
        Path(history[0]["report"]).write_text("tampered")
        assert call("test","history")["history"][0]["verdict"]=="BLOCKED"
        assert call("memory")["features"][0]["changed"]==["calc.py"]
        assert (project/"calc.py").read_text()==original
    assert git("show", ":.local-note") == b"staged"
    assert unrelated.read_text() == "dirty"
    workflow.write_text("mine")
    hub("install", False)
    assert workflow.read_text() == "mine"
