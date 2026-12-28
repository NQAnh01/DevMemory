"""Typed test bindings and isolated execution for one or more suites."""
import json
import re
import subprocess

from app.workflow.engine import require
from . import sandbox
from .snapshot import LIMIT, digest


def check_method(files, raw):
    path, method = raw.split("::")
    require(path in files, "Missing PHPUnit source " + path)
    text = files[path][0].decode()
    require(re.search(r"(?m)^\s*(?:public\s+)?function\s+" + re.escape(method) + r"\s*\(", text),
            "Missing PHPUnit method " + raw)


def validate(plan, files):
    ids, scenarios, covered, tests, inputs, suites = set(), set(), set(), set(), set(), set()
    require(len(set(plan.new_tests)) == len(plan.new_tests) and all(
            len(set(ac.coverage)) == len(ac.coverage) for ac in plan.ac.values()), "Duplicate test or coverage")
    for suite in plan.suites:
        require(suite.id not in suites, "Duplicate suite")
        suites.add(suite.id)
        require(len(set(suite.inputs)) == len(suite.inputs) <= 20000
                and sum(getattr(files, "sizes", {}).get(p, 0) for p in suite.inputs) <= LIMIT,
                "Suite payload exceeds budget or duplicates an input")
        inputs.update(suite.inputs)
        require(not tests.intersection(suite.tests) and set(suite.tests) <= set(suite.inputs)
                and len(set(suite.tests)) == len(suite.tests), "Invalid suite test ownership")
        tests.update(suite.tests)
        methods = set()
        for tc in suite.cases:
            require(tc.id not in ids and tc.ac in plan.ac and tc.category in plan.ac[tc.ac].coverage,
                    "Unknown AC, duplicate TC or coverage mismatch")
            ids.add(tc.id)
            covered.add((tc.ac, tc.category))
            sandbox.scenario(tc.action, tc.input, tc.category, suite.kind)
            key = (tc.action, tc.input)
            if tc.action in ("vue","reserve","add"):
                key = (tc.action, digest(json.loads(tc.input)))
            require(key not in scenarios, "Duplicate scenario")
            scenarios.add(key)
            if tc.action == "phpunit":
                path = tc.input.split("::")[0]
                require(path in suite.tests and tc.expected == "PASS", "Expected PHPUnit evidence")
                methods.add(path)
                if path in plan.new_tests:
                    require(tc.category != "regression", "Regression must predate candidate")
                else:
                    check_method(files, tc.input)
            if tc.action == "vue":
                path = json.loads(tc.input)["component"]
                require(path in suite.inputs and (tc.category != "regression" or path in files),
                        "Missing Vue component")
            fresh = tc.action=="phpunit" and tc.input.split("::")[0] in plan.new_tests
            sandbox.binding(tc.model_dump(),plan.ac[tc.ac].model_dump(),None if fresh else files)
        actions = {tc.action for tc in suite.cases}
        require(not actions.intersection({"phpunit","vue"}) or len(actions) == 1, "Mixed adapters")
        if "phpunit" in actions:
            require(methods == set(suite.tests), "Map every PHPUnit file")
        if suite.kind == "UI-CHANGE":
            require(not suite.tests, "No frozen JS suite runner")
    require(set(plan.new_tests) <= {tc.input.split("::")[0] for s in plan.suites for tc in s.cases
                                   if tc.action=="phpunit"}, "Bind every new test to PHPUnit")
    require(inputs == set(plan.inputs) and tests == set(plan.regression_files) | set(plan.new_tests),
            "Unassigned suite inputs or tests")
    require(covered == {(key, cat) for key, ac in plan.ac.items() for cat in ac.coverage},
            "Missing AC binding")
    require((plan.kind == "UI-CHANGE") == any(s.kind == "UI-CHANGE" for s in plan.suites),
            "UI scope mismatch")


def adapter(suite):
    action = suite["cases"][0]["action"]
    return action if action in ("phpunit", "vue") else ""


def preflight(plan, files):
    problems = []
    if plan["review_policy"] == "independent":
        problems.append("Authenticated independent reviewer unavailable")
    if plan["cleanup"] != "fixture-only":
        problems.append("Persistent storage cleanup unverified")
    suites = plan.get("suites") or [dict(id="legacy", image=plan["image"], kind=plan["kind"],
        inputs=plan["inputs"], cases=[dict(action=a["when"], input=a["given"])
                                      for a in plan["ac"].values()])]
    for suite in suites:
        try:
            ui = suite["kind"] == "UI-CHANGE"
            name = adapter(suite)
            sandbox.inspect_image(suite["image"], ui, name)
            for tc in suite["cases"]:
                if tc["action"] == "phpunit" and tc["input"].split("::")[0] not in plan.get("new_tests", []):
                    check_method(files, tc["input"])
                if tc["action"] == "vue":
                    path = json.loads(tc["input"])["component"]
                    if path in files:
                        text = files[path][0].decode()
                        require("<template" in text, "Unsupported Vue fixture")
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, IndexError) as error:
            problems.append(suite["id"] + ": " + str(error)[:400])
    for key in sandbox.AUDITS[1:]:
        if key not in plan["audit_na"] and not (key == "OFFLOAD_VERIFY_STATUS" and plan["offload"]):
            problems.append(key + ": no built-in audit provider")
    return problems


def execute(r, files, baseline):
    reports, results, artifacts = {}, {}, {}
    for suite in r["plan"]["suites"]:
        key = suite["id"]
        plan = dict(r["plan"], image=suite["image"], inputs=suite["inputs"],
                    kind=suite["kind"], regression_files=suite["tests"])
        part = dict(r, plan=plan, cases=suite["cases"], attempt=digest([r["attempt"], key])[:32])
        previous = baseline if any(c["category"] == "regression" for c in part["cases"]) else None
        report = sandbox.verify(part, files, previous)
        reports[key] = report
        results.update(report["results"])
        artifacts.update(report.get("artifacts", {}))
    require(results.keys() == {c["id"] for c in r["cases"]}, "Missing suite result")
    verdicts = {v["verdict"] for v in reports.values()}
    verdict = "FAIL" if "FAIL" in verdicts else "BLOCKED" if "BLOCKED" in verdicts else "PASS"
    stdout = json.dumps({k:v["stdout"] for k,v in reports.items()}, sort_keys=True)
    reasons = [key+": "+v["reason"] for key,v in reports.items() if v.get("reason")]
    require(len(set(v["container"] for v in reports.values() if v.get("container"))) ==
            sum(bool(v.get("container")) for v in reports.values()), "Repeated runner evidence")
    return dict(candidate=r["candidate"], suite=r["suite"], nonce=r["attempt"], results=results,
                reports=reports, verdict=verdict, **({"reason":" | ".join(reasons)[:1000]} if reasons else {}), stdout=stdout, stdout_hash=digest(stdout.encode()),
                artifacts=artifacts, checks={}, audits={k:"NOT RUN" for k in sandbox.AUDITS},
                image=[v["image"] for v in reports.values()],
                container=[v.get("container") for v in reports.values()],
                cleanup_scope="isolated suites",
                leftovers=0 if all(v["leftovers"] == 0 for v in reports.values()) else None)
