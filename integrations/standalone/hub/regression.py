"""Local regression attempts. Never issue approvals or mutate workflow runs."""
import base64
from collections import ChainMap
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import re
import time
import uuid

from app.safety import clean
from app.workflow.engine import require
from . import factory, lifecycle, navigation, sandbox, suites
from .snapshot import digest, snapshot


def register(commands):
    part = commands.add_parser("test")
    part.add_argument("target", nargs="?")
    selection = part.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--affected", action="store_true")
    mode = part.add_mutually_exclusive_group()
    mode.add_argument("--original", action="store_true")
    mode.add_argument("--current", action="store_true")
    part.add_argument("--failed", action="store_true")
    part.add_argument("--path", action="append", default=[])
    commands.add_parser("today")
    mem = commands.add_parser("memory")
    mem.add_argument("--feature")
    mem.add_argument("--path")
    mem.add_argument("--learn",metavar="RUN")
    mem.add_argument("--case")
    mem.add_argument("--cause")
    mem.add_argument("--prevent")


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS regression_attempts(
        project TEXT, run TEXT, attempt TEXT PRIMARY KEY, started REAL, mode TEXT,
        partial INTEGER, verdict TEXT, body TEXT, hash TEXT)""")


def history(db, project, since=0):
    rows = []
    for run,attempt,at,mode,partial,status,body,sha in db.execute(
            """SELECT run,attempt,started,mode,partial,verdict,body,hash
            FROM regression_attempts WHERE project=? AND started>=? ORDER BY started DESC""",
            (project,since)):
        summary = dict(run=run,attempt=attempt,started=at,mode=mode,partial=bool(partial),verdict=status)
        if body:
            summary.update(json.loads(body))
            path = Path(summary["report"])
            if path.resolve()!=path or not path.is_file() or digest(path.read_bytes())!=sha:
                summary.update(verdict="BLOCKED",reason="Missing or modified retest report")
        rows.append(summary)
    return rows


def registered(db, project):
    for body, in db.execute("""SELECT body FROM runs WHERE project=? AND
            json_extract(body,'$.state')='completed' AND json_extract(body,'$.review')='APPROVED'
            ORDER BY updated DESC""", (project,)):
        yield json.loads(body)


def verified(r):
    require(r.get("factory")==3 and r["state"]=="completed" and r.get("review")=="APPROVED"
            and r["approval"]==r["package"]==factory.package(r)
            and r["candidate"]==digest([r["package"],r["changes"]])
            and r["cases"] and r["suite"]==digest(r["cases"]), "Reviewed Managed suite required")
    factory.verify_receipt(r,replay=True)
    expected = lifecycle.manifest(r)
    for p,text in r["changes"].items():
        expected[p] = [digest(text.encode()),expected.get(p,[None,0o644])[1]]
    return expected


def replay(r, current, files, original, failed, attempt):
    expected = verified(r)
    plan = r["plan"]
    locked = set(plan["regression_files"]) | set(plan.get("new_tests",[]))
    overlay = {}
    for path in plan["inputs"]:
        require(path in expected, "Unbound input")
        files.allowed(path)
        if original and path in r["changes"]:
            overlay[path] = (r["changes"][path].encode(),expected[path][1])
        else:
            require(path in files, "Missing input: "+path)
            if original or path in locked or factory.test_file(path):
                require(current[path]==expected[path], "Frozen input changed: "+path)
            clean(files[path][0].decode())
    actual = ChainMap(overlay,files)
    fingerprint = digest({p:expected[p] if original else current[p] for p in plan["inputs"]})
    cases = [case for case in r["cases"] if failed is None or case["id"] in failed]
    require(cases and (failed is None or {c["id"] for c in cases}==failed), "No matching failed cases")
    if plan.get("suites"):
        groups = []
        for group in plan["suites"]:
            selected = [c for c in group["cases"] if failed is None or c["id"] in failed]
            if selected:
                groups.append(dict(group,cases=selected))
        plan = dict(plan,suites=groups)
    job = dict(r,plan=plan,candidate=fingerprint,cases=cases,suite=digest(cases),attempt=attempt)
    report = suites.execute(job,actual,None) if plan.get("suites") else sandbox.run_suite(job,actual)
    require(report["nonce"]==attempt and report["candidate"]==fingerprint
            and report["suite"]==job["suite"] and report["stdout_hash"]==digest(report["stdout"].encode())
            and set(report["results"])=={tc["id"] for tc in cases}, "Unbound regression evidence")
    if report["verdict"]=="PASS":
        require(report["leftovers"]==0 and all(row["status"]=="PASS" for row in report["results"].values()),
                "Incomplete regression evidence")
    return report


def record(engine, db, project, r, args, current, files):
    run = r["id"]
    attempt = uuid.uuid4().hex
    mode = "original" if args.original else "current"
    started = time.time()
    db.execute("INSERT INTO regression_attempts VALUES(?,?,?,?,?,?,?,NULL,NULL)",
               (project,run,attempt,started,mode,args.failed,"INCOMPLETE"))
    db.commit()
    folder = engine.exports / project / run / "retests" / attempt
    require(folder.resolve()==folder,"Unsafe report directory")
    folder.mkdir(parents=True,mode=0o700)
    report = {}
    try:
        failed = None
        if args.failed:
            prior = next((h for h in history(db,project) if h["run"]==run and h["mode"]==mode
                          and h["attempt"]!=attempt and not h["partial"]),None)
            require(prior and prior["verdict"]=="FAIL" and prior["failed"], "No previous full failure in this mode")
            failed = set(prior["failed"])
        report = replay(r,current,files,args.original,failed,attempt)
        require(snapshot(engine.folder)[0]==current,"Workspace changed during retest")
        for sha,encoded in report.get("artifacts",{}).items():
            data = base64.b64decode(encoded,validate=True)
            require(digest(data)==sha,"Artifact hash mismatch")
            (folder/(sha+".jpg")).write_bytes(data)
    except (OSError,ValueError,KeyError,TypeError,IndexError) as exc:
        report.update(verdict="BLOCKED",reason=str(exc)[:500])
    report.update(run=run,attempt=attempt,mode=mode,source_candidate=r.get("candidate"),
                  checkout=digest(current),partial=args.failed,approval=False,
                  integration="NOT RUN",finished_at=time.time())
    output = folder/"RETEST.json"
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
    cases = report.get("results",{})
    lines = ["# Kết quả kiểm thử lại", "", f"Run `{run}` · {mode} · {report['verdict']}",
             "Phạm vi: " + ("chỉ case lỗi" if args.failed else "suite đã đăng ký"),
             "Không cấp approval. Tích hợp liên dự án chưa chạy.", report.get("reason","")]
    for case,row in cases.items():
        lines.append(f"- {case} / {row['ac']} · {row['status']} · expected {json.dumps(row['expected'],ensure_ascii=False)} · actual {json.dumps(row['actual'],ensure_ascii=False)}")
    (folder/"RETEST.md").write_text("\n".join(lines)+"\n")

    summary = dict(report=str(output),reason=report.get("reason",""),
                   failed=[k for k,v in cases.items() if v["status"]=="FAIL"],
                   cases={k:v["status"] for k,v in cases.items()})
    db.execute("UPDATE regression_attempts SET verdict=?,body=?,hash=? WHERE attempt=?",
               (report["verdict"],json.dumps(summary),digest(output.read_bytes()),attempt))
    db.commit()
    return dict(summary,run=run,attempt=attempt,mode=mode,partial=args.failed,verdict=report["verdict"])


def impacted(r, current, files, paths):
    try:
        expected = verified(r)
        roots = set(r["plan"]["inputs"]) | set(r["context"]["roots"])
        changes = set(paths) | {p for p in current.keys()|expected.keys() if current.get(p)!=expected.get(p)}
        if len(r.get("recovery",{}).get("members",{}))==2:
            return True
        if not changes:
            return False
        if roots & changes or any(p not in files or not p.endswith(navigation.EXT) for p in changes):
            return True
        connected,unknown = navigation.affected(files,roots)
        return bool(unknown or connected & changes or r.get("recovery"))
    except (OSError,ValueError,KeyError):
        return True


def memory(db, project, current, args, *, files, graph, roots=None, title=""):
    from . import intelligence
    items=[]
    recent={}
    for row in history(db,project):
        if row["mode"]=="current" and not row["partial"]:
            recent.setdefault(row["run"],row)
    for r in registered(db,project):
        paths=set(r["context"]["roots"])
        evidence={f["file"] for f in r["context"]["facts"]}
        linked,unknown=navigation.affected(files,paths,graph=graph)
        scope=linked|evidence|set(r["plan"]["inputs"])
        if roots is not None:
            if not roots.intersection(scope) and title.casefold()!=r["title"].casefold():
                continue
        elif (args.path and args.path not in scope) or (args.feature and
                args.feature.casefold() not in (r["title"]+" "+" ".join(paths)).casefold()):
            continue
        try:
            expected=verified(r)
        except (OSError,ValueError,KeyError):
            continue
        scope.update(d["source"]["file"] for d in r["decisions"].values() if d.get("source"))
        changed=sorted(p for p in scope if current.get(p)!=expected.get(p))
        footprint=r["plan"].get("dependency_set")
        drift=(footprint!=digest(sorted(linked)) if footprint else
               any(path.endswith(navigation.EXT) and path not in current for path in expected))
        stale=bool(changed or unknown or drift or current.get(".devagent-profile")!=expected.get(".devagent-profile"))
        facts=[f for f in r["context"]["facts"] if f["file"] not in r["changes"]
               and f["file"] in current and current[f["file"]]==expected.get(f["file"])]
        decisions={}
        if not stale:
            for key,d in r["decisions"].items():
                source=d.get("source")
                if not source:
                    continue
                if source["file"] in r["changes"]:
                    lines=r["changes"][source["file"]].splitlines()
                    if source["line"]>len(lines) or lines[source["line"]-1].strip()!=source["quote"]:
                        continue
                decisions[key]=[d["topic"],d["answer"]]
            while True:
                invalid={key for key in decisions if set(r["decisions"][key].get("depends",[]))-decisions.keys()}
                if not invalid:
                    break
                for key in invalid:
                    del decisions[key]
        lessons=intelligence.learning(db,project,r,intelligence.failures(db,project,r))
        prior=recent.get(r["id"])
        if prior and prior["verdict"]=="FAIL":
            lessons.extend(dict(case=k,state="retest failed",attempt=prior["attempt"]) for k in prior["failed"])
        feature=dict(id=r["id"],title=r["title"],roots=sorted(paths),changed=changed,
            stale=stale,dependency_drift=drift,unresolved=sorted(unknown)[:12],facts=facts[:8],more_facts=len(facts)>8,
            tests=len(r["cases"]),contracts=r["plan"]["contracts"] if not stale else None,
            decisions=decisions,lessons=lessons,
            regressions=[c["id"] for c in r["cases"] if c["category"]=="regression"])
        if prior:
            feature["last_retest"]={k:prior.get(k) for k in ("attempt","started","verdict","failed")}
        if roots is not None:
            feature["facts"]=[{k:v for k,v in f.items() if k!="quote"} for f in facts[:2]]
            if stale:
                feature["lessons"]=[{k:v for k,v in x.items() if k not in ("cause","prevention")} for x in lessons]
            feature["lessons"]=feature["lessons"][:3]
        items.append(feature)
    if roots is not None:
        items.sort(key=lambda item:(not item["lessons"],item["stale"]))
        items=items[:3]
    return dict(features=items,notice="Historical hints only. Verify dependencies. No decision or approval inherited.")


def execute(engine,project,args):
    with closing(engine.connect()) as db:
        init(db)
        if args.command=="today":
            start = datetime.now().replace(hour=0,minute=0,second=0,microsecond=0).timestamp()
            tasks = [dict(id=i,title=t,state=s,qa=q) for i,t,s,q in db.execute(
                """SELECT id,json_extract(body,'$.title'),json_extract(body,'$.state'),
                json_extract(body,'$.qa.verdict') FROM runs WHERE project=? AND updated>=?
                ORDER BY updated DESC""",(project,start))]
            tokens = db.execute("""SELECT coalesce(sum(request_tokens+response_tokens),0)
                FROM workflow_usage WHERE project=? AND measured_at>=?""",(project,start)).fetchone()[0]
            from .core import Hub
            hub = Hub(engine.path.parent.parent,project)
            with hub.db() as ledger:
                calls,usd = ledger.execute("SELECT count(*),coalesce(sum(cost),0) FROM calls WHERE project=? AND at>=?",
                                           (project,start)).fetchone()
            return dict(tasks=tasks,retests=history(db,project,start),workflow_json_tokens=tokens,
                        recorded_model_calls=calls,recorded_usd=usd,subscription_usage="UNKNOWN")
        if args.command=="test" and args.target=="history":
            return dict(history=history(db,project))
        current, files = snapshot(engine.folder)
        if args.command=="memory":
            from . import intelligence
            with db:
                if args.learn:
                    require(args.case and args.cause and args.prevent and not args.path and not args.feature,
                            "Use --learn RUN --case TC --cause TEXT --prevent TEXT")
                    r=engine.get(db,project,args.learn)
                    verified(r)
                    rows=intelligence.failures(db,project,r)
                    intelligence.learning(db,project,r,rows,args)
                    return dict(run=r["id"],case=args.case,stored=True,approval=False)
                require(not any((args.case,args.cause,args.prevent)),"Missing --learn RUN")
                _,graph=intelligence.index(db,project,files)
                return memory(db,project,current,args,files=files,graph=graph)
        require(bool(args.target) != (args.all or args.affected), "Choose ID, --all or --affected")
        require(not args.path or args.affected, "--path requires --affected")
        require(not (args.affected and args.original), "Affected uses current source")
        if args.target:
            exact = db.execute("SELECT body FROM runs WHERE project=? AND id=?",(project,args.target)).fetchone()
            rows = [json.loads(exact[0])] if exact else [r for r in registered(db,project)
                if re.search(r"(?<!\w)"+re.escape(args.target)+r"(?!\w)",r["title"])]
            require(len(rows)==1, "Unknown or ambiguous task. Supply an exact run ID")
        else:
            rows = registered(db,project)
        results = [record(engine,db,project,r,args,current,files) for r in rows
                   if not args.affected or impacted(r,current,files,args.path)]
        verdicts = {row["verdict"] for row in results}
        verdict = ("NOT RUN" if not results else "FAIL" if "FAIL" in verdicts else
                   "BLOCKED" if verdicts!={"PASS"} else "PASS")
        if verdict=="PASS" and args.failed:
            verdict="PARTIAL"
        return dict(verdict=verdict,attempts=results,approval=False,scope="failed cases only" if args.failed else "registered tests only")
