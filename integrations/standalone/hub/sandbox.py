"""QA only. No project mounts, inherited provider environment or host test command."""
import io
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile
import time
import uuid

from app.safety import clean
from app.workflow.engine import require
from .snapshot import digest, permitted

# Lock process creation before loading any project byte. The reviewed, immutable
# image supplies /qa.py, not a shell, package manager or test from the candidate.
LOCK = """
import ctypes, runpy, tarfile, sys, os
os.umask(0o022)
with tarfile.open(fileobj=sys.stdin.buffer, mode="r|") as source:
    for entry in source:
        if not entry.isfile() or entry.name.startswith("/") or ".." in entry.name.split("/"):
            raise SystemExit(125)
        path = "/work/" + entry.name
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "xb") as out:
            out.write(source.extractfile(entry).read())
os.setgroups([])
os.setgid(65534)
os.setuid(65534)
if os.getuid() != 65534 or os.access("/work", os.W_OK):
    raise SystemExit(125)
def restrict():
    lib = ctypes.CDLL('libseccomp.so.2')
    lib.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(lib.seccomp_init(0x7fff0000))
    if not ctx or lib.prctl(38, 1, 0, 0, 0):
        raise SystemExit(125)
    for name in (b'execve', b'execveat', b'fork', b'vfork', b'clone', b'clone3', b'ptrace', b'unshare', b'setns'):
        nr = lib.seccomp_syscall_resolve_name(name)
        if nr == -1 or lib.seccomp_rule_add(ctx, 0x00050001, nr, 0):
            raise SystemExit(125)
    if lib.seccomp_load(ctx):
        raise SystemExit(125)
# An immutable image adapts a single input to an observation. The process
# importing candidate source cannot write the parent controller's stdout.
import json
request = json.load(open("/work/request.json"))
rows = []
regressions = {}
jobs = [(False, tc) for tc in request.pop("cases")]
for path in request.get("regression", {}):
    jobs.append((True, dict(id=path, input=path, action="regression")))
for regression, case in jobs:
    rd, wr = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(rd)
        os.dup2(2, 1)
        try:
            restrict()
            if regression:
                import unittest, types, io
                path = "/work/src/" + case["input"]
                if not path.endswith(".py"):
                    raise RuntimeError("Unsupported regression runner")
                sys.path.insert(0, "/work/src")
                mod = types.ModuleType("frozen_test")
                mod.__file__ = path
                exec(compile(open(path, "rb").read(), path, "exec"), vars(mod))
                suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
                observations = {}
                exercised = set()
                returned = {}
                import ast
                source_tree = ast.parse(open(path, "rb").read())
                direct = {node.lineno for node in ast.walk(source_tree)
                          if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                          and node.func.attr == "assertEqual" and len(node.args) == 2
                          and isinstance(node.args[0], ast.Call)
                          and isinstance(node.args[1], ast.Constant)}
                class Evidence(unittest.TextTestResult):
                    def startTest(self, test):
                        super().startTest(test)
                        if test.id() in observations:
                            raise RuntimeError("Duplicate regression ID")
                        observations[test.id()] = 0
                        def count(frame, event, arg):
                            if (event == "call" and frame.f_code.co_filename.startswith("/work/src/")
                                    and frame.f_code.co_filename != path
                                    and frame.f_code.co_name != "<module>"):
                                exercised.add(test.id())
                            if (event == "return" and frame.f_code.co_filename.startswith("/work/src/")
                                    and frame.f_code.co_filename != path and frame.f_back
                                    and frame.f_back.f_code.co_filename == path):
                                returned[test.id()] = (frame.f_back.f_lineno, arg)
                            if (event == "call" and frame.f_globals.get("__name__") == "unittest.case"
                                    and frame.f_code.co_name == "assertEqual"
                                    and frame.f_back.f_code.co_filename == path
                                    and frame.f_back.f_lineno in direct
                                    and test.id() in returned
                                    and returned[test.id()][0] == frame.f_back.f_lineno
                                    and returned[test.id()][1] is frame.f_locals.get("first")
                                    and frame.f_locals.get("self") is test):
                                observations[test.id()] += 1
                        sys.setprofile(count)
                    def stopTest(self, test):
                        sys.setprofile(None)
                        super().stopTest(test)
                result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=Evidence).run(suite)
                if not (result.testsRun and result.wasSuccessful() and not result.skipped
                        and not result.expectedFailures):
                    raise RuntimeError("Missing, skipped or failing regression: " + path)
                if set(observations) != exercised or len(observations) != result.testsRun or not all(observations.values()):
                    raise RuntimeError("Missing unittest assertion")
                value = json.dumps(observations)
            else:
                observe = runpy.run_path("/qa.py")["observe"]
                value = observe(case)
            if not isinstance(value, str) or not value.strip():
                raise RuntimeError("No observation")
            with os.fdopen(wr, "wb") as out:
                out.write(json.dumps(value).encode())
            os._exit(0)
        except BaseException:
            import traceback
            traceback.print_exc()
            os._exit(1)
    os.close(wr)
    with os.fdopen(rd, "rb") as stream:
        raw = stream.read(16385)
    _, status = os.waitpid(pid, 0)
    if status or not raw or len(raw) > 16384:
        raise RuntimeError("Observation failed for " + case["id"])
    actual = json.loads(raw)
    if not isinstance(actual, str):
        raise RuntimeError("Invalid observation")
    if regression:
        observations = json.loads(actual)
        if not observations or not all(type(n) == int and n > 0 for n in observations.values()):
            raise RuntimeError("Empty regression")
        regressions[case["input"]] = dict(source=request["regression"][case["input"]], assertions=observations)
        continue
    rows.append(dict(id=case["id"], actual=actual, status="PASS", attempts=1,
                     assertions=1, log="isolated observation, exec denied, host compares expected"))
paths = sorted(os.path.relpath(os.path.join(root, file), "/work/src")
               for root, _, files in os.walk("/work/src") for file in files)
expected = request.pop("paths")
print(json.dumps(dict(**request, executed_regressions=regressions, results=rows, leftovers=len(set(paths) ^ set(expected)),
                      cleanup_log="checked immutable filesystem inventory; no database mounted")))
"""
ARGV = ["/usr/bin/python3", "-I", "-S", "-B", "-c", LOCK]
# The trusted UI driver and browser are built into a separate reviewed image.
# No executable, script or command line is supplied by the project.
UI_ARGV = ARGV[:-1] + [LOCK.split("def restrict():")[0] + """
os.execve("/usr/bin/node", ["node", "/ui.js"], {"HOME": "/tmp", "PATH": "/usr/bin"})
"""]


PHP_ARGV = ARGV[:-1] + [LOCK.split("def restrict():")[0] + """
import runpy
runpy.run_path("/php.py", run_name="__main__")
"""]


def argv(kind, adapter=""):
    if adapter == "phpunit":
        return PHP_ARGV
    return UI_ARGV if kind == "UI-CHANGE" else ARGV
AUDITS = ("CODE_AUDIT_STATUS", "API_CONTRACT_STATUS", "SECURITY_L1_STATUS",
          "SAST_STATUS", "OFFLOAD_VERIFY_STATUS")


def archive(files):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, content in files.items():
            entry = tarfile.TarInfo(name)
            entry.mode = 0o444
            entry.size = len(content)
            tar.addfile(entry, io.BytesIO(content))
    return data.getvalue()


def docker(args, payload=None, timeout=30, record=None):
    exe = next((p for p in ("/usr/bin/docker", "/usr/local/bin/docker")
                if Path(p).is_file()), None)
    require(exe, "Docker unavailable")
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        proc = subprocess.run(
            [exe, "--host=unix:///var/run/docker.sock", *args], cwd=tmp,
            env={"HOME": tmp, "PATH": "/usr/bin:/bin", "DOCKER_CONFIG": tmp},
            input=payload or b"", capture_output=True, timeout=timeout,
        )
    require(len(proc.stdout) + len(proc.stderr) <= 4000000, "Output limit")
    if record is not None:
        record["exit"] = proc.returncode
        record["stderr"] = clean(proc.stderr.decode(errors="replace"))
        record["stdout"] = clean(proc.stdout.decode(errors="replace"))
        return proc.stdout
    if proc.returncode:
        raise ValueError(clean(proc.stderr.decode(errors="replace")[:1000]) or "Docker failed")
    return proc.stdout


def inspect_image(image, ui=False, adapter=""):
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", image), "Pin local image ID")
    info = json.loads(docker(["image", "inspect", image]))[0]
    config = info["Config"]
    require(info["Id"] == image and not config.get("Volumes")
            and not config.get("Healthcheck") and not config.get("Env")
            and (config.get("Labels") or {}).get("devagent.qa") == (adapter or ("playwright" if ui else "1")),
            "Requires reviewed offline QA image without mounts, env or healthcheck")


def isolated(image, files, request, record):
    ui = record.get("ui", False)
    adapter = record.get("adapter", "")
    inspect_image(image, ui, adapter)
    command = UI_ARGV if ui else argv("FUNC-ONLY", adapter)
    name = "devagent-" + request["nonce"]
    bundle = {"request.json": json.dumps(dict(**request, paths=sorted(files))).encode()}
    for path, (content, _) in files.items():
        permitted(path)
        clean(content.decode())
        bundle["src/" + path] = content
    options = ["create", "-i", "--name", name, "--pull=never", "--network=none",
               "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
               "--user=0:0", "--cap-add=SETUID", "--cap-add=SETGID",
               "--tmpfs=/work:rw,noexec,nosuid,nodev,size=96m,mode=0755",
               "--pids-limit=128" if ui else "--pids-limit=8", "--memory=768m",
               "--log-driver=none", "--no-healthcheck"]
    if ui or adapter:
        options += ["--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=96m,mode=1777"]
    owner = uuid.uuid4().hex
    options += ["--label", "devagent.owner=" + owner, "--entrypoint", command[0], image, *command[1:]]
    record["docker"] = options
    try:
        container = docker(options, timeout=120).decode().strip()
    except subprocess.TimeoutExpired:
        # The daemon can complete create after the client disconnects. Never remove by name.
        record["cleanup_pending"] = name
        item = json.loads(docker(["inspect", name]))[0]
        if (item["Config"].get("Labels", {}).get("devagent.owner") == owner
                and item["Image"] == image and item["State"]["Status"] == "created"
                and re.fullmatch("[0-9a-f]{64}", item["Id"])):
            docker(["rm", item["Id"]])
            record.pop("cleanup_pending")
        raise
    require(re.fullmatch("[0-9a-f]{64}", container), "Docker ID")
    try:
        output = docker(["start", "-a", "-i", container], archive(bundle), timeout=120, record=record)
        record["stdout"] = clean(output.decode())
        state = json.loads(docker(["inspect", container]))[0]["State"]
        require(record["exit"] == state["ExitCode"], "Docker exit mismatch")
        require(state["Status"] == "exited" and not state["OOMKilled"], "Incomplete run")
    finally:
        docker(["rm", "-f", container])
    record["container"] = container
    record["removed"] = True
    record["transport_hash"] = digest(record["stdout"].encode())
    return json.loads(record["stdout"])


def jpeg_size(blob):
    require(blob.startswith(b"\xff\xd8") and blob.endswith(b"\xff\xd9"), "Not JPEG")
    i = 2
    while i + 9 < len(blob) and blob[i] == 255:
        marker = blob[i + 1]
        length = int.from_bytes(blob[i + 2:i + 4], "big")
        require(length >= 2 and i + length + 2 <= len(blob), "Truncated JPEG")
        if marker in (192, 193, 194):
            height = int.from_bytes(blob[i+5:i+7], "big")
            width = int.from_bytes(blob[i+7:i+9], "big")
            return f"{width}x{height}"
        i += length + 2
    raise ValueError("Missing JPEG dimensions")


def evaluate(report, data, cases):
    require(report.get("removed") and re.fullmatch("[a-f0-9]{64}", report.get("container", ""))
            and report.get("transport_hash") == digest(report["stdout"].encode())
            and json.loads(report["stdout"]) == data, "Unverified Docker transport")
    require(isinstance(data, dict) and data.get("nonce") == report["nonce"]
            and data.get("candidate") == report["candidate"]
            and data.get("suite") == report["suite"], "Stale evidence")
    require(not any(data.get(k) for k in ("skipped", "flaky", "errors", "retries")),
            "Incomplete suite")
    require(data.get("regression") == report["regression"], "Wrong regression inventory")
    rows = data["results"]
    require(isinstance(rows, list) and len(rows) == len(cases)
            and {x["id"] for x in rows} == cases.keys(), "Missing/duplicate tests")
    for row in rows:
        case = cases[row["id"]]
        require(row["status"] in ("PASS", "FAIL") and row["actual"].strip()
                and type(row["assertions"]) is int and row["assertions"] > 0
                and row["log"].strip() and type(row.get("attempts")) is int
                and row["attempts"] == 1 and not row.get("skipped") and not row.get("flaky"),
                "Skipped, flaky or empty test")
        case.update(actual=row["actual"], log=row["log"], log_hash=digest(row["log"]),
                    status="PASS" if row["status"] == "PASS" and
                    row["actual"] == case["expected"] else "FAIL")
    require(type(data["leftovers"]) is int and data["leftovers"] == 0
            and data["cleanup_log"].strip(), "Cleanup unverified")
    checks = data.get("checks", {})
    require(isinstance(checks, dict) and checks.keys() <= set(AUDITS)
            and all(isinstance(v, dict) and isinstance(v.get("log"), str)
                    for v in checks.values()), "Invalid audit")
    report.update(leftovers=0, cleanup_log=data["cleanup_log"], checks=checks)
    if report["ui"]:
        for row in rows:
            shots = row["screens"]
            require(isinstance(shots, dict) and set(shots) == {"1440x900", "390x844"},
                    "Desktop and mobile required")
            require(row.get("decoded") == ["1440x900", "390x844"] and
                    row.get("observations") == row["actual"].split("/"),
                    "Missing image decode or viewport assertions")
            stored = {}
            for size, encoded in shots.items():
                blob = base64.b64decode(encoded, validate=True)
                require(0 < len(blob) <= 150000 and jpeg_size(blob) == size, "Invalid JPEG")
                require(b"\xff\xda" in blob and len(blob) > 256, "Missing JPEG scan")
                stored[size] = digest(blob)
                report.setdefault("artifacts", {})[digest(blob)] = encoded
            cases[row["id"]]["screens"] = stored
    else:
        require(not any("screens" in row for row in rows), "Unexpected screenshot")
    report["verdict"] = ("PASS" if report["exit"] == 0 and
                         all(x["status"] == "PASS" for x in cases.values()) else "FAIL")


def scenario(action, raw, category, kind):
    require(category != "concurrency", "BLOCKED: no isolated competing actors adapter")
    if action == "phpunit":
        require(category in ("normal","regression"), "BLOCKED: PHPUnit cannot attest retry, boundary or negative traces")
        require(kind == "FUNC-ONLY" and re.fullmatch(
            r"tests/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+Test\.php::test[A-Za-z0-9_]+", raw),
            "Expected frozen PHPUnit file::method")
        return
    if action == "vue":
        require(category in ("normal","regression","retry"),"Unsupported Vue coverage")
        require(kind == "UI-CHANGE", "Vue requires UI verification")
        spec = json.loads(raw)
        require(isinstance(spec, dict) and set(spec) == {"component", "click", "observe"}
                and isinstance(spec["component"], str)
                and re.fullmatch(r"(?:[a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.vue", spec["component"])
                and isinstance(spec["click"], list) and len(spec["click"]) <= 10
                and all(isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_-]+", k)
                        for k in [*spec["click"], spec["observe"]])
                and (category != "retry" or len(set(spec["click"])) < len(spec["click"])),
                "Invalid Vue interaction")
        return
    if kind == "UI-CHANGE":
        require(category in ("normal","regression") and action == "read heading" and (raw == "page" or re.fullmatch(r"h[1-6]", raw)),
                "Unsupported UI observation")
    elif action == "legacy":
        require(raw == "constant" and category == "regression", "Legacy input ignored")
    elif action == "add":
        values = json.loads(raw)
        require(isinstance(values, list) and len(values) == 2
                and all(type(x) is int for x in values), "Expected two integers")
        if category=="negative":
            require(min(values)<0,"Expected negative operand")
        if category=="boundary":
            require(0 in values,"Expected zero boundary")
    elif action == "reserve":
        values = json.loads(raw)
        require(isinstance(values, list) and len(values) == 2 and type(values[0]) is int
                and values[0] >= 0 and isinstance(values[1], list) and values[1]
                and all(isinstance(v,list) and len(v)==2 and isinstance(v[0],str)
                        and v[0].strip() and type(v[1]) is int for v in values[1]),
                "Expected stock and order sequence")
        if category=="negative":
            require(any(n<=0 or n>values[0] for _,n in values[1]),"Expected invalid order")
        if category=="boundary":
            require(any(n in (0,values[0],values[0]+1) for _,n in values[1]),"Expected inventory boundary")
        if category == "retry":
            require(any(x in values[1][:i] for i,x in enumerate(values[1])), "Retry has no duplicate order")
    else:
        raise ValueError("No reviewed input schema for action")
    require(category != "retry" or action == "reserve", "Retry requires order trace")


def binding(tc, ac, files):
    require(ac["given"] == tc["input"] and ac["then"] == tc["expected"]
            and ac["coverage"] == [tc["category"]], "Unbound AC observation")
    if tc["action"] != "phpunit":
        require(ac["when"] == tc["action"], "Different AC action")
        return
    path,method=tc["input"].split("::")
    lines=[line.strip() for line in ac["when"].splitlines() if line.strip()]
    require(lines and all(re.fullmatch(r"\$this->assert(?:Same|True|False|InstanceOf)\([^;{}]*\w+\([^;{}]*\)[^;{}]*\);",line)
                          for line in lines), "Expected approved direct PHPUnit assertions")
    if files is not None:
        text=files[path][0].decode()
        bodies=re.findall(r"(?m)^\s*(?:public\s+)?function\s+"+re.escape(method)+
                          r"\s*\(\s*\)\s*(?::\s*void\s*)?\{([^{}]*)\}",text)
        require(len(bodies)==1 and [s.strip() for s in bodies[0].splitlines() if s.strip()]==lines,
                "PHPUnit observation differs from approved assertions")
    return len(lines)


def verify(r, files, baseline=None):
    if baseline is None:
        return run_suite(r, files)
    regression = [tc for tc in r["cases"] if tc["category"] == "regression"]
    require(regression, "Missing executable invariant")
    frozen = sorted({tc["input"].split("::")[0] for tc in regression if tc["action"] == "phpunit"})
    plan = dict(r["plan"], regression_files=frozen,
                inputs=[p for p in r["plan"]["inputs"] if p in baseline])
    previous = run_suite(dict(r, cases=regression, plan=plan, candidate=r["baseline"],
                              attempt=r["attempt"]+"-base"), baseline)
    report = run_suite(r, files)
    report["baseline_evidence"] = previous
    if previous["verdict"] == "PASS" and report["verdict"] == "PASS":
        require(previous["container"] != report["container"], "Baseline must run separately")
    if previous["verdict"] != "PASS" or any(
            previous["results"][tc["id"]]["actual"] != report["results"][tc["id"]]["actual"]
            for tc in regression):
        for tc in regression:
            result = report["results"][tc["id"]]
            if result["status"] == "PASS":
                result["status"] = "BLOCKED"
        if report["verdict"] == "PASS":
            report.update(verdict="BLOCKED", reason="Legacy baseline unverified or changed: " + previous.get("reason", previous["verdict"])[:500])
    return report


def run_suite(r, files):
    plan = r["plan"]
    cases = {tc["id"]: dict(**tc, actual=None, status="NOT RUN") for tc in r["cases"]}
    report = dict(nonce=r.get("attempt") or uuid.uuid4().hex, candidate=r["candidate"], suite=digest(r["cases"]),
                  argv=argv(plan["kind"]), image=plan["image"], started=time.time(), results=cases,
                  verdict="BLOCKED", stdout="", exit=None, leftovers=None,
                  audits={k: "NOT RUN" for k in AUDITS}, ui=plan["kind"] == "UI-CHANGE")
    report["regression"] = {p: digest(files[p][0]) for p in plan.get("regression_files", [])}
    request = {k: report[k] for k in ("nonce", "candidate", "suite", "regression")}
    request["cases"] = [{k: tc[k] for k in ("id", "input", "action")} for tc in r["cases"]]
    try:
        counts={}
        for tc in r["cases"]:
            if "ac" in tc:
                counts[tc["id"]]=binding(tc,plan["ac"][tc["ac"]],files)
        actions = {tc["action"] for tc in r["cases"]}
        if actions & {"phpunit", "vue"}:
            require(len(actions) == 1, "One reviewed adapter per suite")
            report["adapter"] = actions.pop()
            report["argv"] = argv(plan["kind"], report["adapter"])
            for tc in r["cases"]:
                scenario(tc["action"], tc["input"], tc["category"], plan["kind"])
        from .snapshot import payload
        data = isolated(plan["image"], payload(files, plan["inputs"]), request, report)
        evaluate(report, data, cases)
        if report.get("adapter") == "phpunit":
            require(set(data["executed_regressions"]) == set(report["regression"]),
                    "Wrong PHPUnit inventory")
            for tc in r["cases"]:
                path, method = tc["input"].split("::")
                require(method in data["executed_regressions"][path]["assertions"],
                        "PHPUnit method missing")
                if tc["id"] in counts:
                    require(data["executed_regressions"][path]["assertions"][method]==counts[tc["id"]],
                            "Unexpected PHPUnit assertion count")
            report["cleanup_scope"] = "ephemeral sqlite process and removed container"
        else:
            report["cleanup_scope"] = "browser contexts" if report["ui"] else "immutable fixture files"
        if plan.get("cleanup", "fixture-only") != "fixture-only":
            report["leftovers"] = None
            raise ValueError("Persistent storage cleanup unverified")
        for tc in r["cases"]:
            if "category" in tc:
                scenario(tc["action"], tc["input"], tc["category"], plan["kind"])
            if tc["action"] == "reserve":
                stock, orders = json.loads(tc["input"])
                accepted, trace = set(), []
                for name, qty in orders:
                    if name not in accepted and 0 < qty <= stock:
                        stock -= qty
                        accepted.add(name)
                    trace.append([stock, sorted(accepted)])
                case = cases[tc["id"]]
                case["oracle"] = trace
                if json.loads(case["actual"]) != trace:
                    case["status"] = report["verdict"] = "FAIL"
        if report["regression"]:
            executed = data.get("executed_regressions", {})
            require(isinstance(executed, dict) and executed.keys() == report["regression"].keys()
                    and all(v["source"] == report["regression"][p] and v["assertions"]
                            and all(type(n) == int and n > 0 for n in v["assertions"].values())
                            for p, v in executed.items()),
                    "Image cannot prove existing regression suite was run")
            report["executed_regressions"] = executed
    except (ValueError, TypeError, AttributeError, KeyError, IndexError, OSError,
            subprocess.SubprocessError) as exc:
        report["verdict"] = "BLOCKED"
        report["reason"] = str(exc)[:1000]
        for case in cases.values():
            if case["status"] != "FAIL":
                case.update(status="BLOCKED", reason=report["reason"])
    if report["exit"] and report["verdict"] == "BLOCKED":
        report["error"] = "Runner exited without valid evidence"
    report.update(finished=time.time(), stdout_hash=digest(report["stdout"].encode()))
    return report
