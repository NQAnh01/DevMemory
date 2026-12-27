"""Pinned suite driver. Only reviewed PHPUnit sources; no project bootstrap or scripts."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

src = Path("/work/src")
request = json.loads(Path("/work/request.json").read_text())
cases = request.pop("cases")
executed = {}
rows = []
for filename, sha in request["regression"].items():
    path = src / filename
    if not filename.endswith("Test.php") or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError("Unexpected regression file")
    with tempfile.TemporaryDirectory(dir="/tmp") as tmp:
        junit = Path(tmp) / "result.xml"
        argv = ["/usr/bin/php", "-n", "-d", "extension_dir=/ext"]
        for ext in "json ctype iconv tokenizer phar mbstring pdo pdo_sqlite sqlite3 dom xml xmlwriter fileinfo simplexml".split():
            argv.extend(["-d", "extension=" + ext])
        argv += ["/vendor/phpunit/phpunit/phpunit", "--no-configuration", "--do-not-cache-result",
                 "--bootstrap", "/bootstrap.php", "--log-junit", str(junit), str(path)]
        proc = subprocess.run(argv, cwd=src, timeout=40, capture_output=True, text=True,
                              env=dict(LD_LIBRARY_PATH="/libs", APP_ENV="testing",
                                       DB_CONNECTION="sqlite", DB_DATABASE=":memory:"))
        log = dict(argv=argv, exit=proc.returncode, stdout=proc.stdout, stderr=proc.stderr)
        if proc.returncode not in (0, 1) or not junit.exists() or proc.stderr:
            raise ValueError(log)
        raw = junit.read_bytes()
        log["junit_sha256"] = hashlib.sha256(raw).hexdigest()
        methods = {}
        failed = set()
        for case in ET.fromstring(raw).iter("testcase"):
            name = case.attrib["name"]
            assertions = int(case.attrib["assertions"])
            if (case.get("file") != str(path) or assertions <= 0 or name in methods
                    or any(child.tag != "failure" for child in case)):
                raise ValueError("Skipped, errored or ambiguous test")
            methods[name] = assertions
            if len(case):
                failed.add(name)
        if not methods or bool(failed) != bool(proc.returncode):
            raise ValueError("Missing assertions or inconsistent exit")
        executed[filename] = dict(source=sha, assertions=methods, **log)
        for tc in cases:
            file, method = tc["input"].split("::")
            if file == filename:
                status = "FAIL" if failed else "PASS"
                rows.append(dict(id=tc["id"], actual="FAIL" if method in failed else "PASS",
                                 assertions=methods[method], status=status, attempts=1,
                                 log=json.dumps(log)))
if set(executed) != {tc["input"].split("::")[0] for tc in cases} or list(Path("/tmp").iterdir()):
    raise ValueError("Unmapped file or residual data")
print(json.dumps(dict(**request, results=rows, executed_regressions=executed, leftovers=0,
                      cleanup_log="SQLite memory processes exited; tmpfs empty")))
