"""Standalone transaction boundary. Server runs remain readable but cannot issue v3 grants."""
from contextlib import closing, nullcontext
import base64
import difflib
import fnmatch
import re
import json
from pathlib import Path
import sys
import tempfile
import time
import uuid
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, ValidationError
from app.safety import clean
from app.workflow.engine import Engine, require, step, view
from .core import Schema
from .snapshot import candidate, digest, permitted, snapshot
from . import ruleset, sandbox, scope, suites, maintenance

Text = Annotated[str, Field(min_length=1, max_length=32768)]
Key = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")]
Category = Literal["normal", "negative", "boundary", "retry", "regression", "concurrency"]


class Fact(Schema):
    file: Text
    line: int = Field(gt=0)
    finding: Text
    quote: Text


class Question(Schema):
    id: Key
    question: Text
    topic: Key
    source: Fact
    options: list[Text] = Field(min_length=2)
    recommendation: Text
    depends: list[Key]


class Criterion(Schema):
    given: Text
    when: Text
    then: Text
    coverage: list[Category] = Field(min_length=1)


class Task(Schema):
    id: Key
    goal: Text
    needs: list[Key]
    resources: dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.:-]{0,79}$")], Literal["read","write"]] = Field(default_factory=dict,max_length=64)
    replacements: dict[Text, dict[str, Annotated[str, StringConstraints(strip_whitespace=False)]]] = Field(default_factory=dict)
    regions: dict[Text, list[int] | list[list[int]]] = Field(min_length=1)
    criteria: list[Key] = Field(min_length=1)


class Case(Schema):
    id: Text = Field(pattern=r"^TC-[\w-]+$")
    ac: Key
    category: Category
    input: Text
    action: Text
    expected: Text


class Suite(Schema):
    id: Key
    kind: Literal["FUNC-ONLY", "UI-CHANGE"]
    image: Text = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    inputs: list[Text] = Field(min_length=1)
    tests: list[Text]
    cases: list[Case] = Field(min_length=1)


class SharedCriterion(Criterion):
    phpunit: Criterion
    vue: Criterion


class Plan(Schema):
    shared_business: dict[Key, SharedCriterion] = Field(default_factory=dict)
    maintenance: dict[Text, dict[Text, Text]] = Field(default_factory=dict)
    suites: list[Suite] = Field(default_factory=list)
    new_tests: list[Text] = Field(default_factory=list)
    intent: Text
    rules: Text
    flow: Text
    impact: Text
    dependencies: Text
    contracts: Text
    alternatives: dict[Text, Text] = Field(default_factory=dict)
    reuse: Text
    risks: Text
    non_goals: Text
    preserve: Text
    invariants: dict[Key, Fact]
    allowed_behavior: Text
    prohibited: Text
    validation: Text
    offload: bool = False
    facts: list[Fact] = Field(min_length=1)
    unknowns: list[Text]
    kind: Literal["FUNC-ONLY", "UI-CHANGE"]
    risk: Literal["low", "medium", "high"]
    image: Text = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    inputs: list[Text] = Field(min_length=1)
    waivers: dict[Category, Text]
    regression_files: list[Text]
    excluded_tests: dict[Text, Text] = Field(default_factory=dict)
    dispatch: dict[Key, Literal["developer", "frontend", "backend"]] = Field(default_factory=dict)
    cleanup: Literal["fixture-only", "persistent"] = "persistent"
    review_policy: Literal["local", "session", "independent"]
    audit_na: dict[Key, Text]
    ac: dict[Key, Criterion] = Field(min_length=1)
    tasks: list[Task] = Field(min_length=1)


class Discovery(Schema):
    indirect: dict[Text, Text] = Field(default_factory=dict)
    roots: list[Text] = Field(min_length=1)
    facts: list[Fact] = Field(min_length=1)
    callers: Text
    contracts: Text
    rules: Text
    legacy: Text
    contradictions: Text
    resolutions: dict[Text, Text]
    unknowns: list[Text]
    decisions: list[Key]
    rationale: Text
    citations: dict[Text, list[int]]


def grouped(entries, indirect, callers):
    """Expand "folder/sub/**" to unrelated siblings. Transitive callers must stay listed one by one."""
    groups = {k: v for k, v in entries.items() if k.endswith("/**")}
    result = {k: v for k, v in entries.items() if k not in groups}
    for key in sorted(groups, key=len, reverse=True):
        prefix = key[:-2]
        permitted(prefix.rstrip("/"))
        require(prefix.count("/") >= 2, "Group at least two folders deep: " + key)
        require(groups[key].startswith("unrelated:"), "Groups only classify unrelated files")
        members = {p for p in indirect if p.startswith(prefix)} - result.keys()
        missed = sorted(members & callers)
        require(not missed, "List transitive callers individually: " + ", ".join(missed[:30]))
        require(members, "Empty group: " + key)
        result.update(dict.fromkeys(members, groups[key]))
    return result


def close_discovery(r, data, files):
    from .navigation import affected, dependents, related
    d = Discovery.model_validate(data)
    require(d.roots and len(set(d.roots))==len(d.roots),"R02 unique discovery roots required")
    require(not r["frontier"] and not d.unknowns and not r.get("pending_topics")
            and set(d.decisions) == r["decisions"].keys(), "Unresolved discovery")
    for p in d.roots:
        permitted(p)
    for fact in d.facts:
        check_fact(fact, files)
    fields = {"callers", "contracts", "rules", "legacy", "contradictions", "rationale"}
    require(set(d.citations) == fields and all(
        refs and all(0 <= i < len(d.facts) for i in refs)
        and len(getattr(d, name).strip()) >= 5 for name, refs in d.citations.items()),
        "Missing discovery citations or explanation")
    cited = {i for refs in d.citations.values() for i in refs}
    require(cited == set(range(len(d.facts))), "Unassigned discovery fact")
    locations = {(fact.file, fact.line) for fact in d.facts}
    require(len(locations) == len(d.facts) and len(locations) >= 2,
            "Independent source citations required")
    require(set(d.citations["legacy"]) != set(d.citations["contracts"]),
            "Separate legacy and contract citations required")
    graph = related(files)
    direct, indirect, unresolved = affected(files, d.roots, classify=True, graph=graph)
    d.indirect = grouped(d.indirect, indirect, dependents(d.roots, graph))
    require(d.indirect.keys() <= indirect and all(
            reason.startswith(("impact:", "unrelated:")) and len(reason.split(":",1)[1].strip()) >= 12
            for reason in d.indirect.values()), "Classify indirect dependencies with rationale")
    seen = direct | (indirect - d.indirect.keys())
    required = {p for p in seen if p in files} | {
        p for p in files if Path(p).name in ("AGENTS.md", "PLAN.md", "PHASE.md", "TASKS.md")}
    missing = required - {f.file for f in d.facts}
    require(not missing, "Missing caller, dependency or rule evidence: " + ", ".join(sorted(missing)[:30]))
    unresolved = {p for p in unresolved if len(d.resolutions.get(p,"").strip())<12}
    require(not unresolved, "Resolve dynamic links and skipped files: " + ", ".join(sorted(unresolved)[:30]))
    if r.get("context"):
        r.setdefault("known_facts", []).extend(r["context"]["facts"])
    r["context"] = d.model_dump()
    r["gate1"] = digest([r["baseline"], r["context"], r["decisions"]])


def topic(value):
    return "".join(c for c in value.casefold() if c.isalnum())


def downstream(tasks, roots):
    bad = set(roots)
    for key, task in tasks.items():
        if bad.intersection(task.get("needs", [])):
            bad.add(key)
    return bad


def invalidate(r, invalid, repair=False):
    touched = [p for t in r["tasks"].values() for p in t.get("paths", [])]
    if len(set(touched)) != len(touched):
        invalid = set(r["tasks"])
    for key, task in r["tasks"].items():
        if key in invalid:
            for path in task.get("paths", []):
                r["changes"].pop(path, None)
            task.pop("lease", None)
            task.update(state="todo", repairs=task.get("repairs", 0) + int(repair))
        elif task["state"] == "blocked":
            task["state"] = "testing"
    r["cases"] = [tc for k, t in r["tasks"].items()
                  if k not in invalid and t["state"] == "testing"
                  for tc in t.get("locked_cases", [])]
    for k in ("qa", "review", "suite", "candidate", "receipt", "attestation", "assessment"):
        r.pop(k, None)


def test_file(p):
    return any(part.casefold() in ("tests", "test", "__tests__", "spec", "e2e", "cypress", "specs", "integration-tests") for part in Path(p).parts) or bool(
        re.search(r"(^test_|test\.php$|_test\.py$|\.(test|spec|cy|e2e|pest)\.)", Path(p).name, re.I))


def inventory_files(files):
    """Static discovery only. Never load project plugins or execute configuration."""
    found = {p for p in files if test_file(p)}
    for config in files:
        name = Path(config).name.lower()
        if not re.match(r"^(phpunit.*\.xml|pest\.php|playwright\.config\.|cypress\.config\.|vitest\.config\.|vite\.config\.|package\.json|composer\.json|pytest\.ini|pyproject\.toml)", name):
            continue
        text = files[config][0].decode()
        if name in ("package.json", "composer.json"):
            scripts = json.loads(text).get("scripts", {})
            text = " ".join(str(v) for k,v in scripts.items() if re.search("test|spec|e2e|check", k, re.I))
        base = Path(config).parent
        patterns = re.findall(r"""(?:^|[\s'"=>])((?:\./)?[\w*/?{}.,@-]+)(?=[\s'"<]|$)""", text)
        for pat in patterns:
            if pat in (".", "./", "*", "**"):
                continue
            pat = str(base / pat)
            variants = [pat]
            for alt in re.findall(r"\{([^{}]+)\}", pat):
                variants = [s.replace("{"+alt+"}", v) for s in variants for v in alt.split(",")]
            for glob in variants:
                found.update(p for p in files if p != config and
                             (p.startswith(glob.rstrip("/")+"/") or fnmatch.fnmatchcase(p,glob)
                              or fnmatch.fnmatchcase(p,glob.replace("**/",""))))
        if re.search(r"(testDir|specPattern|testMatch|include|testpaths)\s*[:=]\s*[^'\"\s\[]", text):
            raise ValueError("Dynamic test configuration requires manual inventory: " + config)
    return found


def restore_independent(r, tasks, plan, files):
    prior = r.pop("held", None)
    if not prior or prior.get("extended") or plan.suites or any(t.replacements for t in plan.tasks) or any(
            isinstance(v[0],list) for t in plan.tasks for v in t.regions.values()):
        return
    new = plan.model_dump()
    for key, t in tasks.items():
        old = prior["tasks"].get(key)
        if not old or old["state"] != "testing" or key in plan.dispatch:
            continue
        if (old.get("resources",{}) != t.get("resources",{}) or any(old[k] != t[k] for k in ("goal", "regions", "criteria", "needs"))
                or any(tasks[n]["state"] != "testing" for n in t["needs"])
                or any(prior["ac"].get(ac) != new["ac"][ac] for ac in t["criteria"])):
            continue
        changes = {p: prior["changes"][p] for p in t["paths"]}
        try:
            proposed = candidate(files, t["regions"], changes)
            maintenance.protect(new["invariants"],files,proposed)
            maintenance.inspect(files,changes,plan.maintenance,plan.new_tests,
                                maintenance.plan_profile(files,plan.inputs,set(t["paths"])))
        except ValueError:
            continue
        tasks[key] = old
        r["changes"].update(changes)
        r["cases"].extend(old["locked_cases"])


def check_fact(fact, files):
    require(fact.file in files and fact.line <= len(files[fact.file][0].splitlines()),
            "Missing source line")
    require(fact.quote == files[fact.file][0].decode().splitlines()[fact.line-1].strip(),
            "Source quote mismatch")


def package(r):
    value = [r["id"], r["title"], r["baseline"], r["decisions"], r.get("gate1"),
             r["plan"], sandbox.argv(r["plan"]["kind"], r["plan"].get("adapter", "")), r["plan_version"]]
    if r["plan"].get("suites"):
        value.append([sandbox.argv(s["kind"], suites.adapter(s)) for s in r["plan"]["suites"]])
    if "recovery" in r:
        value.append(r["recovery"])
    return digest(value)


def prepare(r, data, files):
    if isinstance(data,dict) and isinstance(data.get("suites"),list) and data["suites"] and isinstance(data["suites"][0],dict):
        data = dict(data)
        data.setdefault("image",data["suites"][0].get("image"))
    plan = Plan.model_validate(data)
    if plan.shared_business:
        require(len(r.get("recovery",{}).get("members",{}))==2 and plan.suites and
                all(k in plan.ac and ac.coverage==plan.ac[k].coverage and
                    all(value.strip() for value in (ac.given,ac.when,ac.then))
                    for k,ac in plan.shared_business.items()),"Unbound shared business criteria")
    require(not plan.offload or r.get("sharing"), "Share permission required")
    require(not plan.unknowns and not r["frontier"] and not r.get("pending_topics"), "Open frontier or unknowns")
    require(r.get("gate1") and r["gate1"] == digest([r["baseline"], r["context"], r["decisions"]]),
            "Gate 1 discovery required")
    require(set(plan.audit_na) <= set(sandbox.AUDITS[1:]) and
            (not plan.offload or "OFFLOAD_VERIFY_STATUS" not in plan.audit_na), "Invalid audit waiver")
    coverage = {kind for ac in plan.ac.values() for kind in ac.coverage}
    require({"normal", "regression"} <= coverage and set(plan.waivers) ==
            {"negative", "boundary", "retry"} - coverage, "Incomplete coverage or waiver")
    adapter = ""
    if plan.suites:
        require(plan.image == plan.suites[0].image, "Default image must match first suite")
        suites.validate(plan, files)
    else:
        require(not plan.new_tests, "New tests need explicit suite bindings")
        scenarios = set()
        for ac in plan.ac.values():
            require(len(ac.coverage) == 1 and "concurrency" not in ac.coverage, "One scenario per coverage category")
            try:
                value = digest(json.loads(ac.given))
            except ValueError:
                value = " ".join(ac.given.split())
            key = (value, " ".join(ac.when.casefold().split()))
            require(key not in scenarios, "Duplicate scenario")
            scenarios.add(key)
        if plan.kind == "UI-CHANGE":
            require(all(ac.given != "page" for ac in plan.ac.values()),
                    "Select distinct heading levels for UI scenarios")
        for ac in plan.ac.values():
            sandbox.scenario(ac.when, ac.given, ac.coverage[0], plan.kind)
        actions = {ac.when for ac in plan.ac.values()}
        adapter = ""
        if actions & {"phpunit", "vue"}:
            require(len(actions) == 1, "One adapter per plan")
            adapter = next(iter(actions))
            for ac in plan.ac.values():
                if adapter == "phpunit":
                    require(ac.given.split("::")[0] in plan.regression_files and ac.then == "PASS",
                            "Freeze PHPUnit tests and expect PASS")
                    suites.check_method(files, ac.given)
                    raise ValueError("Use explicit suites with approved PHPUnit observations")
                else:
                    require(json.loads(ac.given)["component"] in plan.inputs, "Missing Vue component")
    require(set(plan.invariants) == {k for k, ac in plan.ac.items() if "regression" in ac.coverage},
            "Map legacy invariants to regression criteria")
    for proof in plan.invariants.values():
        require(any(f["file"] == proof.file and f["line"] == proof.line
                    for i,f in enumerate(r["context"]["facts"]) if i in r["context"]["citations"]["legacy"]),
                "Invariant missing legacy citation")
        check_fact(proof, files)
        require(proof.file in plan.inputs, "Missing legacy input")
    require(bool(plan.dispatch) == plan.offload and set(plan.dispatch) <= {t.id for t in plan.tasks},
            "Specify offloaded tasks and coding roles")
    require(all(value.strip() for value in (plan.intent,plan.flow,plan.reuse,plan.non_goals,
                plan.allowed_behavior,plan.prohibited,plan.preserve,plan.impact,plan.validation)),
            "R01 R09 R26 nonempty behavior and reuse decisions required")
    for fact in plan.facts:
        check_fact(fact, files)
    tasks, paths, ids = {}, set(), set()
    for task in plan.tasks:
        require(task.id not in tasks and set(task.needs) <= tasks.keys(),
                "Duplicate task or dependency out of order")
        scope.validate(files, task.regions, task.replacements)
        require(not ids.intersection(task.criteria), "One owner per AC")
        for prior in tasks.values():
            from .scheduler import overlaps
            require(not overlaps(task.resources,prior["resources"]) or prior["id"] in task.needs,
                    "Shared resource requires dependency")
            for path in prior["regions"].keys() & task.regions.keys():
                require(path in files and prior["id"] in task.needs and all(
                        b < c or d < a for a,b in scope.ranges(prior["regions"][path])
                        for c,d in scope.ranges(task.regions[path])), "Overlapping task files or missing dependency")
        paths.update(task.regions)
        ids.update(task.criteria)
        tasks[task.id] = dict(**task.model_dump(), paths=list(task.regions),
                              state="todo", repairs=0)
    for task in plan.tasks:
        maintenance.authorize(files,task.regions,task.replacements,
                              {k:v for k,v in plan.maintenance.items() if k in task.regions})
    maintenance.validate(files,paths,plan.maintenance)
    require(paths <= set(r["context"]["roots"]), "Scope outside discovery")
    from .navigation import affected, related
    graph=related(files)
    from .scheduler import derive
    derive(plan,tasks,files,graph[0])
    impacted, unresolved = affected(files, paths, graph=graph)
    if plan.risk=="high":
        require(not unresolved, "High risk dynamic callers need an isolated scope or verified static mapping")
    inventory=inventory_files(files)
    shared={src for src,targets in graph[0].items() if paths.intersection(targets)}-paths-inventory
    require(shared <= {proof.file for proof in plan.invariants.values()},
            "Missing regression invariant for external callers: "+", ".join(sorted(shared)[:15]))
    shared_paths={path:sorted(src for src in shared if path in graph[0].get(src,())) for path in paths}
    require(plan.alternatives.keys()<=paths and all(
            len(plan.alternatives.get(path,"").strip())>=24 for path,refs in shared_paths.items() if len(refs)>1),
            "R28 compare an isolated alternative for each source with multiple callers")
    if shared:
        require("regression" in coverage and len(plan.reuse.strip())>=12 and len(plan.impact.strip())>=12,
                "Document shared helper reuse and caller compatibility")
    require(set(plan.new_tests) <= paths - files.keys() and
            all(re.fullmatch(r"tests/(?:\w+/)*\w+Test\.php",p) for p in plan.new_tests),
            "New test must be a scoped new PHPUnit file")
    protected = (inventory & impacted) | set(plan.regression_files)
    require(not paths.intersection(inventory), "Existing tests are read-only")
    require(not paths.intersection(protected), "Regression sources are immutable")
    require(protected == set(plan.regression_files) and protected <= set(plan.inputs),
            "Missing existing regression files")
    require(set(plan.excluded_tests) == inventory - protected
            and all(len(reason.strip()) >= 12 for reason in plan.excluded_tests.values()),
            "Classify all indirect regression files")
    require(set(plan.regression_files) <= files.keys(), "Missing frozen test")
    require(len(plan.inputs) == len(set(plan.inputs)), "Duplicate QA input")
    require(ids == plan.ac.keys() and all(k.startswith("AC-") for k in ids), "AC mapping")
    require(paths <= set(plan.inputs) <= files.keys() | paths, "Missing QA input")
    if not plan.suites and hasattr(files, "sizes"):
        from .snapshot import LIMIT
        require(len(plan.inputs) <= 20000 and sum(files.sizes.get(p, 0) for p in plan.inputs) <= LIMIT,
                "QA payload exceeds budget")
    for path in plan.inputs:
        permitted(path)
        if path in files:
            clean(files[path][0].decode())
    restore_independent(r, tasks, plan, files)
    r.update(plan=plan.model_dump(), tasks=tasks, risk=plan.risk,
             plan_version=r["version"] + 1, state="awaiting_approval")
    r["plan"]["caller_review"]=dict(external_callers=len(shared),unresolved=sorted(unresolved)[:15],
                                     unresolved_count=len(unresolved))
    r["plan"]["caller_review"]["shared_paths"]={p:len(v) for p,v in shared_paths.items() if v}
    r["plan"]["dependency_set"]=digest(sorted(affected(files,r["context"]["roots"],graph=graph)[0]))
    r["plan"]["maintenance_version"]=maintenance.VERSION
    r["plan"]["rule_set"]=maintenance.policy()
    r["plan"]["conventions"]=maintenance.plan_profile(files,set(plan.inputs)-inventory,paths)
    if adapter:
        r["plan"]["adapter"] = adapter
    r["package"] = package(r)


def validate_cases(r, t, data):
    cases = [Case.model_validate(row).model_dump() for row in data["cases"]]
    require(len({c["id"] for c in cases}) == len(cases)
            and {c["id"] for c in cases}.isdisjoint(c["id"] for c in r["cases"]),
            "Duplicate TC")
    if r["plan"].get("suites"):
        expected = {tc["id"]:tc for suite in r["plan"]["suites"] for tc in suite["cases"]
                    if tc["ac"] in t["criteria"]}
        require(expected == {tc["id"]:tc for tc in cases}, "Changed suite cases")
    else:
        expected = {(ac, cat) for ac in t["criteria"] for cat in r["plan"]["ac"][ac]["coverage"]}
        require(len(cases) == len(expected) and
                {(c["ac"], c["category"]) for c in cases} == expected and
                all((c["input"], c["action"], c["expected"]) ==
                    tuple(r["plan"]["ac"][c["ac"]][k] for k in ("given", "when", "then"))
                    for c in cases),
                "Missing coverage or changed expected")
    if "locked_cases" in t:
        require(t["locked_cases"] == cases, "Cannot weaken locked tests")
    return cases


def submit_candidate(r, task, data, files):
    t = r["tasks"].get(task)
    require(t and t["state"] == "working" and t["until"] > time.time()
            and data.get("lease") == t["lease"], "Live task lease required")
    require(("files" in data) != ("edits" in data), "Supply either edits or files")
    changes = data["files"] if "files" in data else scope.expand(files, t, r["changes"], data["edits"])
    require(set(changes) == set(t["paths"]), "Expected exact approved files")
    proposed = scope.submit(files, r["tasks"], t, r["changes"], changes)
    maintenance.protect(r["plan"]["invariants"],files,proposed)
    maintenance.inspect(files,changes,r["plan"].get("maintenance",{}),r["plan"].get("new_tests",[]),r["plan"].get("conventions"))
    cases = validate_cases(r, t, data)
    if r["plan"].get("suites"):
        for suite in r["plan"]["suites"]:
            for tc in suite["cases"]:
                if tc["action"] == "phpunit" and tc["input"].split("::")[0] in changes:
                    suites.check_method(proposed, tc["input"])
                    sandbox.binding(tc,r["plan"]["ac"][tc["ac"]],proposed)
        added = {p:v for p,v in changes.items() if p in r["plan"]["new_tests"]}
        require(t.get("locked_tests",added) == added, "Cannot change locked test source")
        t["locked_tests"] = added
    t.update(state="testing", locked_cases=cases, accepted_lease=digest(t["lease"]))
    t.pop("lease")
    r["cases"].extend(cases)
    r["changes"].update(changes)
    if all(v["state"] == "testing" for v in r["tasks"].values()):
        r.update(index=2, candidate=digest([r["package"], r["changes"]]),
                 suite=digest(r["cases"]))


def receipt(r):
    qa = r["qa"]
    return digest([r["candidate"], r["suite"], qa["container"], qa["stdout_hash"],
                   qa["results"], qa["image"], qa["nonce"], qa.get("baseline_evidence"), qa.get("ledger"), qa.get("checks", {})])


def verify_results(r):
    qa=r["qa"]
    expected={tc["id"]:tc for tc in r["cases"]}
    require(expected and len(expected)==len(r["cases"]) and qa.get("stdout","").strip()
            and type(qa.get("leftovers")) is int and qa["leftovers"]==0
            and qa.get("results",{}).keys()==expected.keys(),"R18 incomplete runner results")
    for key,tc in expected.items():
        row=qa["results"][key]
        require(row.get("status")=="PASS" and row.get("actual")==tc["expected"]
                and all(row.get(k)==v for k,v in tc.items()) and row.get("log","").strip()
                and row.get("log_hash")==digest(row["log"]),"R18 R19 unbound case "+key)
        if tc["category"]=="regression":
            previous=[report.get("baseline_evidence",{}) for report in qa.get("reports",{"default":qa}).values()
                      if key in report.get("baseline_evidence",{}).get("results",{})]
            require(len(previous)==1 and previous[0].get("candidate")==r["baseline"]
                    and previous[0].get("verdict")=="PASS"
                    and previous[0]["results"][key].get("actual")==row["actual"],
                    "R08 missing legacy evidence "+key)


def current_rules(plan):
    return plan.get("maintenance_version")==maintenance.VERSION and plan.get("rule_set")==maintenance.policy()


def verify_receipt(r, *, replay=False):
    qa = r.get("qa", {})
    require(replay or current_rules(r.get("plan",{})),"Legacy QA needs a fresh plan and verification")
    require(r.get("protocol") == 6 and qa.get("verdict") == "PASS"
            and qa["candidate"] == r["candidate"] and qa["suite"] == digest(r["cases"])
            and qa["stdout_hash"] == digest(qa["stdout"].encode())
            and r.get("receipt") == receipt(r), "QA receipt missing or stale")
    for name, sha in r["evidence"].items():
        file = Path(r["reports"]) / name
        require(file.is_file() and not file.is_symlink() and digest(file.read_bytes()) == sha,
                "Evidence changed: " + name)
    if not replay:
        verify_results(r)


def audit_review(r):
    require(r["plan"]["review_policy"] in ("local", "session"),
            "BLOCKED: separate authenticated reviewer unavailable")
    verify_receipt(r)
    audits = {}
    for key in sandbox.AUDITS:
        if key in r["plan"]["audit_na"]:
            audits[key] = "N/A " + r["plan"]["audit_na"][key]
        elif key == "CODE_AUDIT_STATUS":
            require("changes.txt" in r["evidence"], "Missing changes")
            audits[key] = "LOCAL REVIEW " + r["evidence"]["changes.txt"]
        else:
            check = r["qa"].get("checks", {}).get(key, {})
            require(check.get("status") == "PASS" and check.get("log", "").strip()
                    and check.get("candidate") == r["candidate"],
                    "Missing runner audit: " + key)
            audits[key] = "PASS " + digest(check)
    return audits


def confirm(r, action):
    require(r.get("plan", {}).get("review_policy") != "independent" or
            action not in ("approve", "review", "apply", "stage"),
            "BLOCKED: independent identity unavailable")
    require(sys.stdin.isatty(), "Manual terminal required")
    print(json.dumps(r, ensure_ascii=True, indent=2), file=sys.stderr)
    token = r.get("candidate") or r.get("package") or r["id"]
    if action == "review":
        token = r["receipt"]
    phrase = action + " " + token
    print("Confirm " + phrase, file=sys.stderr)
    require(input() == phrase, "Cancelled")


def reconcile_calls(r, calls):
    key = "OFFLOAD_VERIFY_STATUS"
    checks = r["qa"].setdefault("checks", {})
    checks.pop(key, None)
    if calls and key in r["plan"]["audit_na"]:
        r["qa"].update(verdict="BLOCKED", reason="Offload occurred despite audit waiver")
    elif calls and r["plan"].get("dispatch"):
        # A refused or lost free call yields no code. The accepted text still needs its own matching receipt below.
        if not all(c["cost"] == 0 and c["model"] and c["mid"] and
                   (c["status"] in ("ok", "Network or response error") or re.fullmatch(r"HTTP \d{3}", c["status"])
                    or c.get("cli_fallback_verified") is True
                    or (c["role"] == "jev" and c["status"].startswith("ok ")))
                   for c in calls):
            return
        for task, role in r["plan"]["dispatch"].items():
            t = r["tasks"][task]
            expected = digest({p:r["changes"][p] for p in t["paths"]})
            if not any((c["status"] == "ok" or c.get("cli_fallback_verified") is True) and c["role"] == role and c["task"] == task
                       and c.get("package") == r["package"]
                       and c.get("lease_hash") == t["accepted_lease"]
                       and c.get("files_hash") == expected and c.get("request_hash")
                       and c.get("response_hash") for c in calls):
                return
        checks[key] = dict(candidate=r["candidate"], status="PASS", log=json.dumps(calls))


def ledger_rows(root, project, run):
    from .core import Hub
    with Hub(root, project).db() as db:
        rows = [dict(row) for row in db.execute(
            "SELECT c.rowid,task,role,mid,model,status,cost,p.* FROM calls c "
            "LEFT JOIN proposals p ON p.call_id=c.rowid "
            "WHERE project=? AND run=? ORDER BY c.rowid", (project, run))]

        if db.execute("SELECT 1 FROM sqlite_master WHERE name='cli_attempts'").fetchone():
            recovered = {row[0] for row in db.execute("""
                SELECT a.call_id FROM cli_attempts a JOIN cli_attempts b ON a.job=b.job
                JOIN cli_jobs j ON j.id=a.job JOIN calls x ON x.rowid=a.call_id
                JOIN calls y ON y.rowid=b.call_id JOIN proposals p ON p.call_id=y.rowid
                WHERE j.project=? AND j.run=? AND j.state='SUBMITTED'
                AND a.result IN ('quota','login','rejected') AND b.result='ok' AND b.call_id>a.call_id
                AND x.status='cli:'||a.result AND y.status='ok' AND a.nonce<>b.nonce
                AND length(a.container)=64 AND length(b.container)=64
                AND x.mid='cli:'||a.profile AND y.mid='cli:'||b.profile
                AND x.project=j.project AND y.project=j.project AND x.run=j.run AND y.run=j.run
                AND x.task=j.task AND y.task=j.task AND x.role=y.role
                AND p.lease_hash=json_extract(j.body,'$.lease_hash')
                AND p.package=json_extract(j.body,'$.package')""",(project,run))}
            for row in rows:
                if row["rowid"] in recovered:
                    row["cli_fallback_verified"] = True
        return rows


def check_role(r, role):
    require("qa" not in r, "Dispatch closed after QA")
    require(r["state"] == "active" and r.get("sharing") and r["index"] < 3,
            "Offload requires explicit local permission")
    phases = ({"analyst", "explorer", "architect", "planner", "splitter"},
              {"developer", "frontend", "backend", "test_writer"},
              {"tester", "reviewer", "verifier", "documentation"})
    require(role in phases[r["index"]], "Wrong role for phase")
    if r["index"]:
        require(current_rules(r["plan"]) and r["plan"]["offload"] and r["approval"] == package(r),
                "Offload outside approved plan")


def transition(r, action, task, data, files, now):
    tasks = r["tasks"]
    if action == "share":
        require(r["index"] == 0 and r["state"] == "active", "Phase 1 only")
        confirm(r, action)
        r["sharing"] = True
        return
    if action == "cancel":
        r["state"] = "cancelled"
        return
    if action == "pause":
        require(r["state"] == "active" and "qa" not in r, "Cannot pause after QA")
        r["state"] = "paused"
        return
    if action == "resume":
        require(r["state"] == "paused", "Resume preserves pending gates")
        r["state"] = "active"
        return
    if action == "release":
        t = tasks[task]
        require(r["index"] == 1 and r["state"] == "active" and t["state"] == "working",
                "No active task")
        confirm(r, action)
        t.pop("lease")
        t.update(state="todo")
        return
    if action == "reconcile":
        require(r["index"] == 2 and "qa" not in r, "No interrupted runner")
        name = "devagent-" + r["attempt"]
        if r.get("plan", {}).get("suites"):
            for suite in r["plan"]["suites"]:
                part = digest([r["attempt"],suite["id"]])[:32]
                require(not sandbox.docker(["ps","-a","--filter","name=^/devagent-"+part+"(-base)?$",
                                            "--format","{{.ID}}"]).strip(), "Outstanding suite container")
        require(not sandbox.docker(["ps", "-a", "--filter", "name=^/" + name + "(-base)?$",
                                    "--format", "{{.ID}}"]).strip(), "Outstanding QA container")
        confirm(r, action)
        r["reconciled"] = r["version"]
        return
    if action == "finish":
        require(r["index"] == 0 and r["state"] == "active" and not r["frontier"]
                and r["mode"] in ("analyze", "plan", "discover", "review", "audit")
                and data["report"].strip(), "Read-only report required")
        r.update(state="completed", notes={"analysis": data["report"]}, steps=["discovery"], index=1)
        return
    if action == "approve":
        require(r["state"] == "awaiting_approval" and r["package"] == package(r) and current_rules(r["plan"]),
                "No pending approval")
        planned = r["plan"].get("conventions", {}).get("project")
        if planned is not None and hasattr(files, "project"):
            require(planned == ruleset.relevant(files.project, {p for t in tasks.values() for p in t["paths"]}),
                    "Project rules changed after planning. Revise the plan")
        if r["plan"].get("suites") or r["plan"].get("adapter"):
            problems = suites.preflight(r["plan"], files)
            require(not problems, "QA preflight: " + " | ".join(problems))
        confirm(r, action)
        r.update(approval=r["package"], state="active", index=1,
                 approval_type="local-terminal")
        if all(t["state"] == "testing" for t in tasks.values()):
            r.update(index=2, candidate=digest([r["package"], r["changes"]]), suite=digest(r["cases"]))
        return
    if action=="reopen" and data.get("upgrade_rules"):
        require(data=={"upgrade_rules":maintenance.VERSION} and not task and r.get("plan")
                and not current_rules(r["plan"]) and not r.get("tasks_before_drift"),
                "Rule upgrade requires a legacy plan and unchanged baseline")
        require(not any(t.get("state")=="working" for t in tasks.values()),"Release workers before upgrade")
        confirm(r,"upgrade-rules")
        r["conflicts"].append(dict(task="",version=r["version"],reason="Rules upgraded",
                                   evidence=maintenance.policy(),decision=None))
        invalidate(r,set(tasks))
        for k in ("approval","approval_type","package","plan","gate1","plan_version","held","peer_plan","attempt"):
            r.pop(k,None)
        r.update(index=0,tasks={},changes={},cases=[],sharing=False,state="active")
        return
    if action == "reopen":
        require((task in tasks or (not tasks and not task)) and data["reason"].strip()
                and data["evidence"], "Conflict requires task, reason and evidence")
        key = data.get("decision")
        if tasks or key or r.get("gate1"):
            proof = Fact.model_validate(data.get("evidence"))
            check_fact(proof, files)
            known = [*r.get("context", {}).get("facts", []),
                     *r.get("plan", {}).get("facts", []),
                     *r.get("plan", {}).get("invariants", {}).values(),
                     *(d["source"] for d in r["decisions"].values() if isinstance(d, dict) and "source" in d),
                     *r.get("known_facts", []),
                     *(c["evidence"] for c in r["conflicts"] if isinstance(c["evidence"], dict))]
            require(len(data["reason"].strip()) >= 12 and len(proof.finding.strip()) >= 8
                    and not any((x["file"], x["quote"]) == (proof.file, proof.quote) for x in known),
                    "New conflict evidence required")
            if task:
                from .navigation import affected
                require(proof.file in affected(files, tasks[task].get("paths", []))[0],
                        "Unrelated conflict evidence")
            r["known_facts"] = list({(x["file"], x["quote"]):x for x in known}.values())
        if key:
            require(key in r["decisions"], "Unknown decision")
            decision = r["decisions"][key]
            if isinstance(decision, dict) and decision.get("source"):
                from .navigation import affected
                require(proof.file in affected(files, [decision["source"]["file"]])[0],
                        "Conflict unrelated to decision")
            withdrawn = {key}
            for name, answer in r["decisions"].items():
                if isinstance(answer, dict) and withdrawn.intersection(answer.get("depends", [])):
                    withdrawn.add(name)
            for name in withdrawn:
                old = r["decisions"].pop(name)
                r.setdefault("pending_topics", {})[name] = old.get("topic", name) if isinstance(old, dict) else name
        r["conflicts"].append(dict(task=task, version=r["version"], reason=data["reason"],
                                   evidence=data["evidence"], decision=key))
        if tasks:
            invalidate(r, set(tasks) if r.pop("tasks_before_drift", False)
                       else downstream(tasks, [task]))
            r["held"] = dict(tasks=tasks, extended=bool(r.get("plan",{}).get("suites")), changes=r["changes"], ac=r.get("plan", {}).get("ac", {}))
        for k in ("approval", "package", "plan", "context", "gate1", "plan_version"):
            r.pop(k, None)
        r.update(index=0, tasks={}, changes={}, cases=[], sharing=False, state="active")
        return
    if action=="repair" and r.get("plan"):
        require(current_rules(r["plan"]),"Reopen Phase 1 for current safety checks")
    if action == "repair":
        require(r["state"] == "blocked" and r.get("qa") and task in tasks,
                "Blocked QA task required")
        confirm(r, action)
        invalidate(r, downstream(tasks, [task]), repair=True)
        r.update(index=1, state="active")
        return
    require(r["state"] == "active", "Run not active")
    if r["index"] == 0:
        if action == "context":
            close_discovery(r, data, files)
        elif action == "frontier":
            r.pop("gate1", None)
            require(not r["frontier"] and data["questions"], "Resolve current frontier")
            for raw in data["questions"]:
                q = Question.model_validate(raw)
                check_fact(q.source, files)
                pending = r.get("pending_topics", {})
                require(topic(q.topic) and (q.id not in pending or q.topic == pending[q.id])
                        and (not r["decisions"] or q.depends or q.id in pending)
                        and q.id not in r["frontier"] and q.id not in r["decisions"]
                        and set(q.depends) <= r["decisions"].keys()
                        and q.recommendation in q.options
                        and all(topic(q.topic) != topic(x["topic"]) and topic(q.question) != topic(x["question"])
                                and not (q.source.file == x["source"]["file"]
                                         and q.source.line == x["source"]["line"]
                                         and set(map(topic, q.options)) == set(map(topic, x["options"])))
                                for x in [*r["frontier"].values(), *r["decisions"].values()]),
                        "Repeated or dependent question")
                r["frontier"][q.id] = q.model_dump()
        elif action == "decision":
            require(r["frontier"] and data.keys() == r["frontier"].keys(),
                    "Answer the current frontier together")
            for key, answer in data.items():
                require(isinstance(answer, str) and answer.strip(), "Empty decision")
                r.get("pending_topics", {}).pop(key, None)
                r["decisions"][key] = dict(**r["frontier"][key], answer=answer)
            r["frontier"] = {}
        else:
            require(action == "plan", "Phase 1 only")
            require(r["mode"] in ("dev", "guided", "quick", "fix", "refactor"),
                    "Read-only mode")
            prepare(r, data, files)
        return
    require(r["approval"] == package(r), "Approval invalidated")
    require(current_rules(r["plan"]),"Reopen Phase 1 for current safety checks")
    if r["index"] == 1:
        if action == "claim":
            t = tasks[task]
            require(t["state"] == "todo" or
                    (t["state"] == "working" and t["until"] <= now), "Task unavailable")
            active = [x for x in tasks.values() if x["state"] == "working" and x["until"] > now]
            require(all(tasks[n]["state"] == "testing" for n in t["needs"])
                    and len(active) < (2 if r.get("mode") in ("dev","quick","fix","refactor") else 1)
                    and all(set(t["paths"]).isdisjoint(x["paths"]) for x in active),
                    "Dependency or active lease")
            t.update(state="working", lease=uuid.uuid4().hex, until=now+3600)
        else:
            require(action == "submit", "Phase 2 only")
            submit_candidate(r, task, data, files)
        return
    require(r["candidate"] == digest([r["package"], r["changes"]])
            and r["suite"] == digest(r["cases"]), "Stale candidate")
    if action == "qa":
        require("qa" not in r, "Already tested")
        regions, edits = scope.combine(tasks)
        actual = scope.check(files, regions, r["changes"], edits)
        maintenance.protect(r["plan"]["invariants"],files,actual)
        runner = suites.execute if r["plan"].get("suites") else sandbox.verify
        r["qa"] = runner(r, actual, files)
    else:
        require(task in tasks and action == "review" and r.get("qa", {}).get("verdict") == "PASS",
                "Independent QA required")
        if r["plan"]["review_policy"] == "session" and data.get("decision") == "accept":
            assessment = data.get("assessment", {})
            require(set(data) == {"decision","assessment"} and isinstance(assessment, dict)
                    and assessment.get("receipt") == r["receipt"]
                    and assessment.get("candidate") == r["candidate"]
                    and assessment.get("decision") == "accept"
                    and isinstance(assessment.get("findings"), str) and len(assessment["findings"].strip()) >= 12,
                    "Read-only review assessment bound to candidate and receipt required")
            r["assessment"] = assessment
            data = dict(decision="accept")
        require(set(data) == {"decision"} and data["decision"] in ("accept", "reject"),
                "Review decision required")
        ok = data["decision"] == "accept"
        audits = audit_review(r) if ok else r["qa"]["audits"]
        confirm(r, action)
        if ok:
            verify_receipt(r)
        r["attestation"] = "local-terminal, identity not independently authenticated"
        r["qa"]["audits"] = audits
        r["review"] = "APPROVED" if ok else "CHANGES_REQUESTED"
        if ok:
            for t in tasks.values():
                t["state"] = "done"
            r.update(index=3, state="completed")
        else:
            r["state"] = "blocked"
            for t in tasks.values():
                t["state"] = "blocked"


def documents(r, files):
    dump = lambda x: json.dumps(x, ensure_ascii=False, indent=2)
    docs = {"PHASE.md": "# Phase 1\n\n" + dump({
        k: r[k] for k in ("title", "execution", "native", "drift", "recovery", "baseline", "context", "gate1", "decisions", "frontier", "conflicts",
                          "plan_version", "package", "approval", "plan") if k in r
    }) + "\n\n" + dump(sandbox.argv(r.get("plan", {}).get("kind"), r.get("plan", {}).get("adapter", "")))}
    if r.get("plan",{}).get("suites"):
        docs["RUNNERS.json"] = dump({s["id"]:dict(image=s["image"],argv=sandbox.argv(s["kind"],suites.adapter(s)))
                                      for s in r["plan"]["suites"]})
    docs["TASKS.md"] = "# Task status\n\n" + dump({
        k: {a: b for a, b in t.items() if a != "lease"} for k, t in r["tasks"].items()
    })
    if "analysis" in r["notes"]:
        docs["ANALYSIS.md"] = "# Read only · unverified\n" + r["notes"]["analysis"]
    if r["changes"]:
        docs["QC_TEST_PLAN.md"] = "# Testcase\n\n" + dump(r["cases"])
        docs["proposal.json"] = dump(r["changes"])
        docs["changes.txt"] = "".join(
            line for p, value in r["changes"].items()
            for line in difflib.unified_diff(files.get(p, (b"",))[0].decode().splitlines(True),
                                              value.splitlines(True), "before/"+p, "after/"+p)
        )
    if r.get("native_report"):
        docs["LEGACY_IMPACT.md"] = maintenance.report(r,r["native_report"].get("impact",{}),files)
    elif r["changes"] and "plan" in r:
        docs["LEGACY_IMPACT.md"] = maintenance.report(r,r.get("legacy_impact",{}),files)
    if r.get("plan") or r.get("native_report"):
        docs["RULE_AUDIT.md"]=maintenance.audit(r,r.get("native_report",{}).get("impact",r.get("legacy_impact",{})))
    if "assessment" in r:
        docs["SESSION_REVIEW.json"] = dump(r["assessment"])
    if "qa" in r:
        qa = r["qa"]
        lines = ["# QA Report", r["id"], qa["verdict"],
                 r.get("review", "Pending review"), r.get("attestation", ""), qa.get("reason", ""),
                 "Cleanup scope · " + qa.get("cleanup_scope", "unverified"),
                 "Test leftovers · " + str(qa["leftovers"] if qa["leftovers"] is not None
                                                else "unverified")]
        for key, case in qa["results"].items():
            lines.append(f'{case["ac"]} / {key} · {case["status"]} · Expected '
                         f'{case["expected"]} · Actual {case["actual"]}')
        if r["state"] == "blocked":
            lines.append("Stop. Review evidence and propose returning to Phase 2 if needed.")
        lines.append("Legacy Impact Report · LEGACY_IMPACT.md")
        docs["QA_REPORT.md"] = "\n\n".join(lines) + "\n\n~~~json\n" + dump(qa) + "\n~~~\n"
        docs["stdout.log"] = qa["stdout"]
    return docs


def check_overlaps(db, project, run, paths):
    for body, in db.execute("SELECT body FROM runs WHERE project=? AND id<>? AND json_extract(body,'$.state') NOT IN ('completed','native_closed','cancelled')",(project,run)):
        other = json.loads(body)
        reserved = set(other.get("native",{}).get("regions",{}))
        for task in other.get("tasks",{}).values():
            if task["state"] in ("working","testing","submitted","blocked"):
                reserved.update(task.get("paths",[]))
        require(not reserved.intersection(paths),"Conflicting local work in run "+other["id"])


class Factory(Engine):
    def __init__(self, root, folder):
        super().__init__(root)
        self.folder = folder
        self.exports = root / "reports"
        with closing(self.connect()) as db:
            db.execute("CREATE TABLE IF NOT EXISTS runner_ids("
                       "project TEXT,id TEXT,version INTEGER,nonce TEXT,PRIMARY KEY(project,id,version))")
            db.execute("CREATE TABLE IF NOT EXISTS factory_versions("
                       "project TEXT,id TEXT,version INTEGER,body TEXT,"
                       "PRIMARY KEY(project,id,version))")

    def apply(self, project, actor, action, run="", version=0, summary="",
              task="", data=None, request=None, compact=False):
        data = {} if data is None else data
        require(isinstance(data, dict), "Invalid fields")
        clean(json.dumps(data, ensure_ascii=False, allow_nan=False))
        from .local import exclusive
        lock = exclusive(self.folder) if action in ("claim","submit") else nullcontext()
        if action in ("qa","reconcile"):
            from .scheduler import lock as runner_lock
            lock=runner_lock(self,digest(["runner",project,run]))
        with lock, closing(self.connect()) as db, db:
            manifest, files = snapshot(self.folder)
            baseline = digest(manifest)
            db.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            if action == "start":
                require(data.get("mode") != "verify", "Use qa ID VERSION on a locked candidate")
                require(not run and data["mode"] in self.cfg.flows and
                        0 < len(summary.strip()) <= 200, "Invalid mode or title")
                recovery = data.get("recovery")
                run = recovery["members"][str(self.folder)] if recovery else uuid.uuid4().hex
                require(not db.execute("SELECT 1 FROM runs WHERE project=? AND id=?",
                                       (project, run)).fetchone(), "Duplicate run")
                r = dict(id=run, version=0, factory=3, protocol=6, mode=data["mode"], title=clean(summary),
                         owner=actor, created=now, steps=["discovery", "execute", "verify"],
                         index=0, tasks={}, notes={}, decisions={}, frontier={}, cases=[],
                         conflicts=[], changes={}, baseline=baseline, state="active")
                if recovery:
                    r["recovery"] = recovery
            else:
                r = self.get(db, project, run)
                if action not in ("qa", "reconcile"):
                    if db.execute("SELECT 1 FROM sqlite_master WHERE name='factory_attempts'").fetchone():
                        require(not db.execute("SELECT 1 FROM factory_attempts WHERE project=? AND id=? AND version=?",
                                               (project, run, version)).fetchone(),
                                "Interrupted QA requires reconciliation")
                if action == "reconcile":
                    previous = db.execute("SELECT nonce FROM runner_ids WHERE project=? AND id=? AND version=?",
                                          (project, run, version)).fetchone()
                    require(previous, "No interrupted runner")
                    r["attempt"] = previous[0]
                    require(db.execute("SELECT 1 FROM sqlite_master WHERE name='factory_attempts'").fetchone()
                            and db.execute("SELECT 1 FROM factory_attempts WHERE project=? AND id=? AND version=?",
                                           (project, run, version)).fetchone(), "No interrupted runner")
                require(r.get("factory") == 3 and r.get("protocol") == 6, "Legacy history read-only. Start a new plan")
                require(r.get("execution") != "native", "Native session: managed actions disabled")
                require(r["version"] == version, "Stale version")
                require(r["state"] not in ("completed", "cancelled"), "Closed run")
                require(action != "qa" or
                        (r["state"] == "active" and r["index"] == 2 and "qa" not in r),
                        "No pending QA")
                if action == "reopen":
                    if r["baseline"] != baseline:
                        r["tasks_before_drift"] = True
                        r.pop("held", None)
                    r["baseline"] = baseline
                elif action not in ("cancel", "reconcile"):
                    require(baseline == r["baseline"], "Baseline drift. Reopen Phase 1")
                if action in ("claim","submit") and task in r["tasks"]:
                    check_overlaps(db,project,run,r["tasks"][task]["paths"])
                if action in ("approve", "claim", "submit", "qa", "review"):
                    from .recovery import peer_check
                    peer_check(self, db, r, approving=action == "approve")
                    if r.get("plan"):
                        require(current_rules(r["plan"]),"Reopen Phase 1 for current safety checks")
                if (action=="qa" or (action=="review" and data.get("decision")=="accept")) and r.get("plan") and r.get("changes"):
                    require(r.get("approval") == package(r), "Approval invalidated")
                    r["legacy_impact"]=maintenance.inspect(files,r["changes"],r["plan"].get("maintenance",{}),r["plan"].get("new_tests",[]),r["plan"].get("conventions"))
                if action == "qa":
                    # Commit a durable intent before starting the external runner.
                    # A crash must never result in a silent duplicate execution.
                    db.execute("CREATE TABLE IF NOT EXISTS factory_attempts("
                               "project TEXT,id TEXT,version INTEGER,PRIMARY KEY(project,id,version))")
                    inserted = db.execute("INSERT OR IGNORE INTO factory_attempts VALUES(?,?,?)",
                                          (project, run, version)).rowcount
                    if not inserted:
                        raise ValueError("BLOCKED: interrupted QA, reconcile before reopening")
                    r["attempt"] = uuid.uuid4().hex
                    db.execute("INSERT INTO runner_ids VALUES(?,?,?,?)", (project, run, version, r["attempt"]))
                    db.commit()
                try:
                    transition(r, action, task, data, files, now)
                    if action=="submit":
                        r["legacy_impact"]=maintenance.inspect(files,r["changes"],r["plan"].get("maintenance",{}),r["plan"].get("new_tests",[]),r["plan"].get("conventions"))
                    elif action in ("reopen","repair","plan"):
                        r.pop("legacy_impact",None)
                except (KeyError, IndexError, TypeError, AttributeError, ValidationError) as exc:
                    raise ValueError("Invalid phase payload: " + str(exc)[:500]) from None
            if action=="qa":
                db.execute("BEGIN IMMEDIATE")
                stored=self.get(db,project,run)
                require(stored["version"]==version and stored["package"]==r["package"],"Stale QA")
                peer_check(self,db,stored)
            if action == "qa" and r["qa"]["verdict"] == "PASS":
                try:
                    verify_results(r)
                except (ValueError,KeyError,TypeError,AttributeError) as error:
                    r["qa"].update(verdict="BLOCKED",reason="Invalid case evidence: "+str(error)[:200])
            if action=="qa" and r["qa"]["verdict"]=="PASS":
                calls = ledger_rows(self.path.parent.parent, project, run)
                r["qa"]["ledger"] = digest(calls)
                reconcile_calls(r, calls)
            if action == "qa":
                tasks = r["tasks"]
                if r["qa"]["verdict"] == "PASS":
                    r["receipt"] = receipt(r)
                    if r["plan"]["review_policy"] == "independent":
                        r["qa"].update(verdict="BLOCKED", reason="Independent identity unavailable")
                    for key in sandbox.AUDITS[1:]:
                        if key in r["plan"]["audit_na"]:
                            r["qa"]["audits"][key] = "N/A " + r["plan"]["audit_na"][key]
                        else:
                            item = r["qa"].get("checks", {}).get(key, {})
                            if not (item.get("status") == "PASS" and item.get("log", "").strip()
                                    and item.get("candidate") == r["candidate"]):
                                r["qa"].update(verdict="BLOCKED", reason="Unverified audit: " + key)
                if r["qa"]["verdict"] != "PASS":
                    r["state"] = "blocked"
                    for t in tasks.values():
                        t["state"] = "blocked"
            if action in ("approve", "qa", "review", "reconcile"):
                if snapshot(self.folder)[0] != manifest:
                    require(action == "qa", "Baseline changed during confirmation")
                    r["qa"].update(verdict="BLOCKED", reason="Baseline changed during QA")
                    r["state"] = "blocked"
            if action == "review" and r.get("review") == "APPROVED":
                require(r["qa"]["ledger"] == digest(ledger_rows(self.path.parent.parent, project, run)),
                        "Dispatch ledger changed since QA")
            if r.get("qa", {}).get("verdict") == "BLOCKED":
                for row in r["qa"]["results"].values():
                    if row["status"] == "PASS":
                        row.update(status="BLOCKED", reason=r["qa"].get("reason"))
            r.update(version=version+1, updated=int(time.time()))
            out = self.exports / project / run
            require(out.resolve() == out, "Unsafe report directory")
            out.mkdir(mode=0o700, parents=True, exist_ok=True)
            path = Path(tempfile.mkdtemp(prefix=f'v{r["version"]}-', dir=out))
            r["reports"] = str(path)
            for name, text in documents(r, files).items():
                with (path / name).open("x", encoding="utf8", newline="") as stream:
                    stream.write(text)
            r.pop("legacy_impact",None)
            for sha, encoded in r.get("qa", {}).get("artifacts", {}).items():
                with (path / (sha + ".jpg")).open("xb") as stream:
                    stream.write(base64.b64decode(encoded, validate=True))
            if action in ("start", "reopen"):
                with (path / "baseline.json").open("x") as stream:
                    json.dump(manifest, stream)
                r["manifest"] = str(path / "baseline.json")
                with (path / "source-sizes.json").open("x") as stream:
                    json.dump(dict(bytes=files.sizes, excluded=files.skipped,
                                   generated=list(files.rules)), stream)
            if "qa" in r:
                r["evidence"] = {f.name: digest(f.read_bytes()) for f in path.iterdir()}
            body = json.dumps(r, ensure_ascii=False)
            db.execute("INSERT INTO factory_versions VALUES(?,?,?,?)",
                       (project, run, r["version"], body))
            db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?)", (project, run, now, body))
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
                       (project, run, r["version"], now, actor, action, task, clean(summary)))
            result = view(r, db, project, 1, task if action == "claim" else "")
            self.record(db, project, step(r), action, request, result)
            return result
