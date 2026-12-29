"""Project-scoped advisory metadata. Never read by approval or execution gates."""
import json
from pathlib import Path
import time

from app.safety import clean
from app.workflow.engine import require
from . import navigation
from .snapshot import digest


def project_map(engine,project,path):
    from contextlib import closing
    from collections import Counter
    manifest,files=navigation.snapshot(engine.folder)
    require(path is None or (path in files and path.endswith(navigation.EXT)),"Expected visible source path")
    stats=dict(reused=0,parsed=0,removed=0)
    with closing(engine.connect()) as db,db:
        records,graph=index(db,project,files,stats)
    modules=Counter(p.split("/")[0] if "/" in p else "(root)" for p in records)
    selected={path} if path else set(records)
    if path:
        selected,_=navigation.affected(files,selected,graph=graph)
    signals=Counter(signal for p in selected for signal in (records.get(p) or {}).get("signals",[]))
    result=dict(baseline=digest(manifest),sources=len(records),index=stats,modules=modules.most_common(20),
                signals=dict(signals),unknown=len(selected.intersection(graph[1])),advisory=True)
    if path:
        result.update(impact=neighborhood(graph,{path}),scope_files=len(selected))
    return result


def index(db,project,files,stats=None):
    db.execute("""CREATE TABLE IF NOT EXISTS source_index(
        project TEXT,path TEXT,version TEXT,body TEXT,PRIMARY KEY(project,path))""")
    cached={p:(v,b) for p,v,b in db.execute(
        "SELECT path,version,body FROM source_index WHERE project=?",(project,))}
    records={}
    for path in sorted(files):
        if not path.endswith(navigation.EXT):
            continue
        version=digest(["3.9.5",files.entries[path]])
        old=cached.pop(path,None)
        if old and old[0]==version:
            if stats is not None:
                stats["reused"]+=1
            records[path]=json.loads(old[1])
            continue
        if stats is not None:
            stats["parsed"]+=1
        item=navigation.describe(path,files)
        if item:
            item["resources"]={digest(key):mode for key,mode in item["resources"].items()}
            for kind in ("routes","calls"):
                item[kind]=[[verb,digest(uri)] for verb,uri in item[kind]]
            try:
                clean(json.dumps(item,ensure_ascii=False))
            except ValueError:
                item=None
        records[path]=item
        db.execute("INSERT OR REPLACE INTO source_index VALUES(?,?,?,?)",
                   (project,path,version,json.dumps(item)))
    if stats is not None:
        stats["removed"]=len(cached)
    db.executemany("DELETE FROM source_index WHERE project=? AND path=?",
                   [(project,p) for p in cached])
    return records,navigation.resolve(records)


def neighborhood(graph,roots):
    edges,unknown=graph
    callers={p for p,targets in edges.items() if roots.intersection(targets)}
    dependencies={p for root in roots for p in edges.get(root,())}
    selected=roots|callers|dependencies
    reverse={}
    for caller,targets in edges.items():
        for target in targets:
            reverse.setdefault(target,set()).add(caller)
    def closure(graph):
        seen=set(roots)
        todo=list(roots)
        while todo:
            for target in graph.get(todo.pop(),()):
                if target not in seen:
                    seen.add(target)
                    todo.append(target)
        return seen-selected
    upstream=closure(reverse)
    downstream=closure(edges)
    selected.update(upstream,downstream)
    return dict(indirect_callers=sorted(upstream)[:8],indirect_dependencies=sorted(downstream)[:8],
                callers=sorted(callers)[:12],dependencies=sorted(dependencies)[:12],
                unresolved=sorted(selected.intersection(unknown))[:12],
                total=len(selected),partial=len(upstream)>8 or len(downstream)>8 or len(callers)>12 or len(dependencies)>12 or
                len(selected.intersection(unknown))>12)


def failures(db,project,r):
    lessons=[]
    for version,body in db.execute("""SELECT v.version,v.body FROM factory_versions v
            JOIN events e USING(project,id,version)
            WHERE v.project=? AND v.id=? AND e.action='qa'
            AND json_extract(v.body,'$.qa.verdict')='FAIL' ORDER BY v.version DESC""",(project,r["id"])):
        old=json.loads(body)
        qa=old["qa"]
        if old.get("package")!=r.get("package") or qa.get("candidate")!=old.get("candidate"):
            continue
        evidence=Path(old["reports"])/"QA_REPORT.md"
        if (evidence.resolve()!=evidence or not evidence.is_file() or
                digest(evidence.read_bytes())!=old.get("evidence",{}).get(evidence.name)):
            continue
        for tc in old["cases"]:
            key=tc["id"]
            if qa["results"].get(key,{}).get("status")!="FAIL" or tc not in r["cases"]:
                continue
            if any(row["case"]==key for row in lessons):
                continue
            repaired=(r.get("review")=="APPROVED" and r.get("qa",{}).get("verdict")=="PASS"
                      and r["qa"]["results"].get(key,{}).get("status")=="PASS"
                      and old["candidate"]!=r["candidate"])
            lessons.append(dict(case=key,ac=tc["ac"],category=tc["category"],version=version,
                state="repaired" if repaired else "failed",evidence=old["evidence"][evidence.name]))
    return lessons


def learning(db,project,r,lessons,args=None):
    db.execute("""CREATE TABLE IF NOT EXISTS failure_lessons(
        project TEXT,run TEXT,case_id TEXT,evidence TEXT,cause TEXT,prevention TEXT,expires INTEGER,
        PRIMARY KEY(project,run,case_id))""")
    if args:
        require(any(x["case"]==args.case and x["state"]=="repaired" for x in lessons),
                "Require matching failed and repaired approved case")
        notes=[clean(s.strip()) for s in (args.cause,args.prevent)]
        require(all(8<=len(s)<=240 and s.isprintable() for s in notes),"Use short technical descriptions")
        key=next(x["evidence"] for x in lessons if x["case"]==args.case)
        db.execute("INSERT OR IGNORE INTO failure_lessons VALUES(?,?,?,?,?,?,?)",
                   (project,r["id"],args.case,key,*notes,int(time.time())+90*86400))
        require(db.execute("SELECT changes()").fetchone()[0],"Lesson already recorded")
    notes={k:(sha,c,p,t) for k,sha,c,p,t in db.execute(
        "SELECT case_id,evidence,cause,prevention,expires FROM failure_lessons WHERE project=? AND run=?",
        (project,r["id"]))}
    for item in lessons:
        note=notes.get(item["case"])
        if note and note[0]==item["evidence"]:
            item["review_due"]=note[3]
            if note[3]>time.time():
                item.update(cause=note[1],prevention=note[2],source="user annotation")
            else:
                item["expired"]=True
    return lessons


def hints(db,project,r,current,files,details,args):
    from . import regression
    records,graph=index(db,project,files)
    roots=set((r.get("context") or {}).get("roots",[]))
    roots.update(x["path"] for x in details.get("excerpts",[]))
    if args.path:
        roots.add(args.path)
    if args.find:
        roots.update(p for p,v in records.items() if v and args.find in v["symbols"])
    result={}
    if roots:
        impact=neighborhood(graph,roots)
        if impact["callers"] or impact["dependencies"] or impact["unresolved"]:
            result["impact"]=impact
    if r.get("cases"):
        failed=failures(db,project,r)
        if failed:
            result["prior_failures"]=failed[:5]
    if r.get("index")==0 and r.get("execution","managed")=="managed":
        regression.init(db)
        recalled=regression.memory(db,project,current,args,files=files,graph=graph,roots=roots,title=r["title"])
        if recalled["features"]:
            result["history_hints"]=recalled["features"]
            result["notice"]=recalled["notice"]
    return result
