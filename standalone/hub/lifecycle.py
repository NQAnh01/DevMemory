"""User-only transitions and local diagnostics for existing Standalone runs."""
from contextlib import closing, ExitStack
from copy import deepcopy
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time

from app.safety import clean
from app.workflow.engine import require
from . import factory, recovery, scope, suites, maintenance
from .snapshot import FLAGS, digest, snapshot, visible

MAX_INPUT = 16 << 20
CHECKS = ("gate-check", "plan-check", "qa-check", "native-check")
ACTIONS = ("promote", "link", "revise", "refresh", "native", "native-close", "managed")


def register(commands):
    for name in CHECKS + ACTIONS:
        part = commands.add_parser(name)
        part.add_argument("run")
        if name in ACTIONS:
            part.add_argument("version", type=int)
        if name in ("native","native-close","managed"):
            part.add_argument("--peer-version", type=int)
            if name != "managed":
                part.add_argument("--peer-file", type=Path)
        if name == "link":
            part.add_argument("peer", type=Path)
            part.add_argument("peer_run")
            part.add_argument("peer_version", type=int)
        if name in ("native", "plan-check", "native-check", "native-close"):
            part.add_argument("--file", type=Path, required=name == "native")


def external(path, folder):
    path = path.absolute()
    require(path.resolve() == path and not path.is_relative_to(folder)
            and all(visible(p) for p in path.parts[1:]) and path.suffix == ".json",
            "Select a regular external JSON file")
    with os.fdopen(os.open(path, FLAGS), "rb") as stream:
        st = os.fstat(stream.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= MAX_INPUT,
                "Unsafe or oversized JSON")
        raw = stream.read(MAX_INPUT+1)
        require(len(raw) == st.st_size and os.fstat(stream.fileno()).st_ctime_ns == st.st_ctime_ns,
                "Input drift")
        return raw


def read_body(path, folder):
    if isinstance(path,list):
        blocks = bytearray()
        for item in path:
            blocks.extend(external(item,folder))
            require(len(blocks) <= MAX_INPUT, "JSON exceeds 16 MiB")
        raw = bytes(blocks)
    else:
        raw = external(path, folder) if path else sys.stdin.buffer.read(MAX_INPUT+1)
    require(len(raw) <= MAX_INPUT, "JSON exceeds 16 MiB")
    body = json.loads(raw.decode())
    require(isinstance(body, dict), "Object required")
    clean(json.dumps(body, ensure_ascii=False, allow_nan=False))
    return body


def manifest(row):
    path = Path(row["manifest"])
    require(path.resolve() == path, "Unsafe manifest")
    old = json.loads(path.read_text())
    require(digest(old) == row["baseline"], "Corrupt baseline")
    return old


def drift(row, current):
    old = manifest(row)
    return sorted(p for p in current.keys() | old.keys() if current.get(p) != old.get(p))


def diagnose(engine, project, run, draft=None, qa=False):
    with closing(engine.connect()) as db:
        r = engine.get(db, project, run)
        require(r.get("protocol") == 6, "Unsupported history")
        problems = []
        gate = bool(r.get("gate1") and r["gate1"] == digest(
            [r["baseline"],r["context"],r["decisions"]]))
        result = dict(id=run, version=r["version"], mode=r["mode"], state=r["state"],
                      execution=r.get("execution","managed"), decisions=len(r["decisions"]),
                      frontier=list(r["frontier"]), gate1=gate, plan=bool(r.get("plan")),
                      paired=len(r.get("recovery",{}).get("members",{})) == 2,
                      approval=bool(r.get("approval") and r.get("approval") == r.get("package")),
                      blockers=problems)
        if r.get("plan") and not factory.current_rules(r["plan"]):
            result["approval"]=False
            problems.append("Legacy plan: reopen Phase 1 before execution")
        try:
            current, files = snapshot(engine.folder)
            if r.get("native") and r.get("integrity")!=digest(files.integrity):
                problems.append("Hidden configuration drift or missing integrity baseline")
            result["changed"] = drift(r, current)
            result["baseline"] = r["baseline"]
            result["current"] = digest(current)
            if result["changed"]:
                problems.append("Baseline drift")
        except (ValueError,OSError) as error:
            problems.append(str(error))
            return result
        if r["state"] == "native_closed":
            if digest(current)==r["native_report"]["candidate"] and "Baseline drift" in problems:
                problems.remove("Baseline drift")
            result["report"] = str(Path(r["reports"])/"NATIVE_REPORT.json")
            result["verdict"] = r["native_report"]["verdict"]
            problems.append("Native closed: inspect report or reconcile with managed")
            return result
        if r.get("execution") == "native":
            problems.append("Native mode: use native-check")
            return result
        if r["state"] in ("paused","cancelled","blocked","completed"):
            problems.append("Run state: "+r["state"])
        if r["mode"] not in ("guided","dev","quick","fix","refactor"):
            problems.append("Read-only mode: promote before planning")
        if r.get("frontier") or r.get("pending_topics"):
            problems.append("Open decisions")
        if draft:
            try:
                r = deepcopy(r)
                if "context" in draft:
                    factory.close_discovery(r, draft["context"], files)
                proposed = draft.get("plan",draft)
                if draft.get("action") == "plan":
                    require(draft["version"] == r["version"], "Stale draft")
                    proposed = draft["data"]
                factory.prepare(r, proposed, files)
                result["draft"] = "VALIDATED ONLY"
            except (ValueError, KeyError, TypeError) as error:
                problems.append(str(error)[:1500])
                return result
        if not r.get("gate1") or (not gate and not draft):
            problems.append("Gate 1 context required")
        if not r.get("plan"):
            problems.append("No implementation plan")
        else:
            if r.get("package") != factory.package(r):
                problems.append("Package changed")
            if not draft and r["state"] != "awaiting_approval" and not result["approval"]:
                problems.append("No pending approval")
            try:
                recovery.peer_check(engine, db, r, approving=not result["approval"])
            except (OSError,ValueError) as error:
                problems.append(str(error))
            if qa:
                problems.extend(suites.preflight(r["plan"], files))
                result["execution_evidence"] = "NOT RUN by preflight"
        return result


def fresh(r):
    require(r["index"] == 0 and r["state"] in ("active","paused","awaiting_approval")
            and not r.get("approval") and not r["changes"] and not r.get("native"),
            "Requires unimplemented Phase 1")
    for key in ("plan","package","plan_version","peer_plan","sharing","held"):
        r.pop(key,None)
    r.update(tasks={}, state="active", execution="managed")


def save(engine, db, project, r, action, current):
    now = int(time.time())
    run = r["id"]
    r.update(version=r["version"]+1, updated=now)
    out = engine.exports / project / run
    require(out.resolve() == out and out.is_dir(), "Unsafe report directory")
    path = Path(tempfile.mkdtemp(prefix=f'v{r["version"]}-', dir=out))
    r["reports"] = str(path)
    if action in ("refresh","managed"):
        (path / "baseline.json").write_text(json.dumps(current))
        r["manifest"] = str(path / "baseline.json")
    for name, text in factory.documents(r, {}).items():
        (path / name).write_text(text)
    if "native_report" in r:
        (path / "NATIVE_REPORT.json").write_text(json.dumps(r["native_report"],ensure_ascii=False,indent=2))
    body = json.dumps(r,ensure_ascii=False)
    db.execute("INSERT INTO factory_versions VALUES(?,?,?,?)",(project,run,r["version"],body))
    db.execute("UPDATE runs SET updated=?, body=? WHERE project=? AND id=?",(now,body,project,run))
    db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?)",
               (project,run,r["version"],now,"local-human",action,"",action))


def begin_native(r, files, data):
    fresh(r)
    require(not r["frontier"] and not r.get("pending_topics"), "Resolve decisions first")
    require(not r.get("context",{}).get("unknowns"), "Resolve open questions before Native")
    require(set(data) <= {"regions","intent","cases","preserve","replacements","maintenance"} and
            all(isinstance(data.get(k),str) and data[k].strip() for k in ("intent","preserve"))
            and isinstance(data.get("regions"),dict) and isinstance(data.get("cases"),dict)
            and data["cases"] and all(k.startswith("TC-") and isinstance(v,str) and v.strip()
                                     for k,v in data["cases"].items()), "Native scope and expected cases required")
    regions = data["regions"]
    require(all(isinstance(value,list) and value and all(isinstance(pair,list)
                for pair in scope.ranges(value)) for value in regions.values()), "Malformed native regions")
    maintenance.authorize(files,regions,data.get("replacements",{}),data.get("maintenance",{}))
    scope.validate(files, regions, data.get("replacements",{}))
    require(not regions.keys() & factory.inventory_files(files), "Existing tests are read-only")
    require(sum(files.sizes.get(p,0) for p in regions) <= MAX_INPUT, "Native scope too large")
    originals = {p:clean(files[p][0].decode()) for p in regions if p in files}
    r.update(execution="native",state="native",native=data,integrity=digest(files.integrity))
    return originals


def native_check(r, current, files, evidence):
    require(r.get("native") and r["state"] == "native", "No active Native session")
    data = r["native"]
    changes = drift(r,current)
    old = manifest(r)
    originals = {}
    original_path = Path(r["reports"]) / "native-originals.json"
    require(original_path.resolve() == original_path, "Unsafe originals")
    baseline = json.loads(original_path.read_text())
    require(baseline.keys() == data["regions"].keys() & old.keys(), "Missing native originals")
    for path, body in baseline.items():
        require(digest(body.encode()) == old[path][0], "Corrupt original")
        originals[path] = (body.encode(),old[path][1])
    problems = []
    impact = {}
    try:
        require(r.get("integrity")==digest(files.integrity),"Hidden configuration drift or missing integrity baseline")
        require(changes and set(changes) <= data["regions"].keys(), "Empty or outside approved scope")
        require(all(p in files and current[p][1] == old.get(p,[None,0o644])[1] for p in changes),
                "Deletion or mode change")
        edited={p:clean(files[p][0].decode()) for p in changes}
        scope.check(originals,data["regions"],edited,data.get("replacements"))
        impact=maintenance.inspect(originals,edited,data.get("maintenance",{}),profile=maintenance.plan_profile(originals,originals,data["regions"]))
    except (ValueError, OSError) as error:
        problems.append(str(error))
    cases = {k:dict(expected=v,status="NOT RUN") for k,v in data["cases"].items()}
    if evidence:
        require(evidence.get("candidate") == digest(current) and isinstance(evidence.get("cases"),dict) and
                set(evidence["cases"]) == cases.keys(), "Stale or missing evidence")
        for key, row in evidence["cases"].items():
            require(isinstance(row,dict) and isinstance(row.get("stdout"),str) and row["stdout"].strip()
                    and isinstance(row.get("argv"),list) and row["argv"] and all(
                        isinstance(token,str) and token for token in row["argv"])
                    and isinstance(row.get("actual"),str) and row["actual"].strip()
                    and type(row.get("exit")) is int, "Incomplete external evidence")
            cases[key].update(actual=row["actual"], evidence_hash=digest(row),
                status="UNVERIFIED" if row["exit"] == 0 and row["actual"] == cases[key]["expected"] else "FAIL")
    return dict(mode="native",impact=impact,changed=changes,candidate=digest(current),scope_errors=problems,
                cases=cases,verdict="BLOCKED" if problems else "MANUAL REVIEW REQUIRED",
                managed_approval=False, evidence=evidence)


def execute(engine, project, args):
    action = args.command
    path = getattr(args,"file",None)
    data = read_body(path, engine.folder) if path and action not in ("native","native-close") else {}
    if action=="plan-check" and path:
        require(data,"Supply a nonempty plan with --file")
    if action in CHECKS[:-1]:
        return diagnose(engine, project, args.run, data, action != "gate-check")
    targets = [(engine.folder, args.run, getattr(args,"version",None))]
    if action == "link":
        peer = args.peer.absolute()
        require(peer.resolve() == peer and peer.is_dir() and ".git" not in peer.parts
                and args.peer_run != args.run and all(not peer.is_relative_to(p)
                and not p.is_relative_to(peer) for p in (engine.folder,engine.exports.parent)),
                "Separate regular peer required")
        targets.append((peer,args.peer_run,args.peer_version))
    with ExitStack() as locks, closing(engine.connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        if action in ("native","native-close","managed"):
            primary = engine.get(db,project,args.run)
            members = primary.get("recovery",{}).get("members",{})
            if len(members)>1:
                require(len(members)==2 and members.get(str(engine.folder))==args.run
                        and getattr(args,"peer_version",None) is not None, "Paired mode requires --peer-version")
                peer, rid = next((Path(k),v) for k,v in members.items() if k!=str(engine.folder))
                require(peer.resolve()==peer and peer.is_dir() and
                        engine.get(db,recovery.identity(peer),rid).get("recovery")==primary["recovery"],
                        "Wrong paired root")
                targets.append((peer,rid,args.peer_version))
            else:
                require(getattr(args,"peer_version",None) is None and not getattr(args,"peer_file",None),
                        "No paired root")
        if action in ("native","native-close","managed"):
            from .local import exclusive
            for folder,_,_ in sorted(targets):
                locks.enter_context(exclusive(folder))
        rows = []
        originals_by_root = {}
        for folder,run,version in targets:
            key = recovery.identity(folder)
            r = engine.get(db,key,run)
            require(r.get("protocol")==6 and r.get("factory")==3, "Legacy history only")
            current, files = snapshot(folder)
            if action == "native-check":
                return native_check(r,current,files,data)
            require(r["version"] == version, "Stale version")
            if action in ("native","native-close"):
                selected = path if folder==engine.folder else getattr(args,"peer_file",None)
                require(action!="native" or selected, "Paired Native requires --peer-file")
                require(not selected or all(not selected.absolute().is_relative_to(p) for p,_,_ in targets),
                        "Input must be outside both roots")
                data = read_body(selected,folder) if selected else {}
            if action not in ("refresh","native-close","managed"):
                require(digest(current)==r["baseline"], "Baseline drift")
            if action in ("managed","native-close") and r.get("native"):
                require(r.get("integrity")==digest(files.integrity),"Hidden configuration drift or missing integrity baseline")
            if action == "native":
                originals_by_root[folder] = begin_native(r,files,data)
                factory.check_overlaps(db,key,run,data["regions"])
            elif action == "managed":
                # A new baseline never inherits an approval, a QA result or a claim.
                if r["state"] == "native_closed":
                    require(r["native_report"]["candidate"]==digest(current)
                            and not r["native_report"]["scope_errors"], "Changed since Native close")
                elif r["state"]=="native":
                    require(digest(current)==r["baseline"], "Close Native with scope checks first")
                else:
                    require(len(targets)==2 and digest(current)==r["baseline"], "Expected Native session")
                    fresh(r)
                stale = set()
                for name,decision in r["decisions"].items():
                    if decision.get("source"):
                        try:
                            factory.check_fact(factory.Fact.model_validate(decision["source"]),files)
                        except ValueError:
                            stale.add(name)
                while True:
                    dependents = {k for k,v in r["decisions"].items() if stale.intersection(v.get("depends",[]))}
                    if dependents <= stale:
                        break
                    stale.update(dependents)
                for name in stale:
                    old = r["decisions"].pop(name)
                    r.setdefault("pending_topics",{})[name] = old["topic"]
                r["prior_reports"] = r["reports"]
                for field in ("native","native_report","gate1","context","approval","approval_type","qa","review",
                              "candidate","receipt","suite","attempt","reconciled","tasks_before_drift"):
                    r.pop(field,None)
                r.update(index=0,state="active",execution="managed",mode="dev",baseline=digest(current))
                fresh(r)
            elif action == "native-close":
                if folder!=engine.folder and r["state"]!="native":
                    # V3.4.1 could leave only one member in Native. Keep its peer untouched.
                    require(not selected, "Evidence requires an active Native peer")
                    if r["state"]=="native_closed":
                        require(r["native_report"]["candidate"]==digest(current),"Peer changed after close")
                    else:
                        require(digest(current)==r["baseline"],"Peer drift")
                        fresh(deepcopy(r))
                    continue
                if len(targets)==2 and r.get("state")=="native" and digest(current)==r["baseline"] and not data:
                    r["native_report"] = dict(candidate=r["baseline"],scope_errors=[],changed=[],
                        cases={k:dict(expected=v,status="NOT RUN") for k,v in r["native"]["cases"].items()},
                        verdict="UNCHANGED · NOT RUN",managed_approval=False)
                else:
                    r["native_report"] = native_check(r,current,files,data)
                require(not r["native_report"]["scope_errors"], "Resolve native scope violations")
                r.update(state="native_closed")
            else:
                if action == "promote" and r["state"] == "completed" and r["steps"] == ["discovery"]:
                    r.update(index=0,state="active",steps=["discovery","execute","verify"])
                if action in ("revise","refresh") and r["index"] == 1 and not r["changes"] and all(
                        t["state"] == "todo" and not t.get("locked_cases") for t in r["tasks"].values()):
                    r.pop("approval", None)
                    r.pop("approval_type", None)
                    r["index"] = 0
                fresh(r)
                if action == "refresh":
                    changes = drift(r,current)
                    require(changes, "No drift")
                    for decision in r["decisions"].values():
                        if decision.get("source"):
                            factory.check_fact(factory.Fact.model_validate(decision["source"]),files)
                    r["drift"] = changes
                    r["baseline"] = digest(current)
                    r.pop("gate1",None)
                if action in ("link","promote"):
                    r["mode"] = "dev"
            rows.append((folder,key,r,current))
        if action == "link":
            left,right = [entry[2] for entry in rows]
            for k in left["decisions"].keys() & right["decisions"].keys():
                require(left["decisions"][k]["answer"] == right["decisions"][k]["answer"],
                        "Conflicting shared decision " + k)
            shared = dict(members={str(p):r["id"] for p,_,r,_ in rows},contexts={})
            for _,_,row,_ in rows:
                require(len(row.get("recovery",{}).get("members",{})) <= 1, "Already paired")
                shared["contexts"][row["id"]] = row.get("recovery",{}).get("context")
                row["recovery"] = shared
        if action=="native-close":
            require(any(r["native_report"]["changed"] for _,_,r,_ in rows), "No edits to reconcile")
        if action=="managed":
            require(any(engine.get(db,key,r["id"]).get("execution")=="native"
                        for _,key,r,_ in rows), "Expected Native session")
        proposal = {str(p):r for p,_,r,_ in rows}
        factory.confirm(dict(id=digest(proposal), proposed=proposal), action)
        for folder,key,r,current in rows:
            latest,observed=snapshot(folder)
            require(latest == current and (not r.get("native") or digest(observed.integrity)==r.get("integrity")), "Drift during confirmation")
            save(engine,db,key,r,action,current)
            if action == "native":
                with (Path(r["reports"]) / "native-originals.json").open("x") as stream:
                    json.dump(originals_by_root[folder],stream)
        return {str(p):dict(id=r["id"],version=r["version"],state=r["state"],reports=r["reports"])
                for p,_,r,_ in rows}
