"""Local CLI admission. Reserve under Hub.db() (BEGIN IMMEDIATE), never across inference."""
from contextlib import contextmanager
import json
import os
import re
import stat
import time

from app.workflow.engine import require


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS cli_history(
        project TEXT,run TEXT,task TEXT,job TEXT,at INTEGER,event TEXT,reason TEXT,holder TEXT)""")


def event(db,project,run,task,job,state,reason="",holder=""):
    db.execute("INSERT INTO cli_history VALUES(?,?,?,?,?,?,?,?)",
               (project,run,task,job,int(time.time()),state,reason,holder))


def history(hub,run):
    with hub.db() as db:
        init(db)
        return [dict(row) for row in db.execute("""
            SELECT at,task,job,event,reason,holder FROM cli_history
            WHERE project=? AND run=? ORDER BY rowid DESC LIMIT 100""",(hub.project,run))]


@contextmanager
def lock(hub,key,blocking=False):
    require(os.name=="posix" and re.fullmatch("[0-9a-f]{32}|[0-9a-f]{64}",key),"Invalid lock")
    import fcntl
    path=hub.path.parent/("dispatch-"+key+".lock")
    fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        info=os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid==os.getuid()
                and not info.st_mode&0o077,"Unsafe lock")
        try:
            fcntl.flock(fd,fcntl.LOCK_EX | (0 if blocking else fcntl.LOCK_NB))
        except BlockingIOError:
            raise ValueError("Worker still active") from None
        yield
    finally:
        os.close(fd)


def owner(hub,job):
    try:
        with lock(hub,job):
            return "RECONCILE_REQUIRED"
    except ValueError as exc:
        if str(exc)=="Worker still active":
            return "ACTIVE"
        raise


def wave(db,project,run,changed):
    from .factory import check_overlaps
    if changed or run["state"]!="active" or run.get("index")!=1 or not run.get("approval") or run.get("approval")!=run.get("package"):
        return []
    tasks=run["tasks"]
    now=time.time()
    taken=[t for t in tasks.values() if t["state"]=="working" and t["until"]>now]
    limit=2 if run["mode"] in ("dev","quick","fix","refactor") else 1
    result=[]
    for key,t in tasks.items():
        if len(taken)>=limit:
            break
        if not (t["state"]=="todo" or (t["state"]=="working" and t["until"]<=now)):
            continue
        if any(tasks[dep]["state"]!="testing" for dep in t["needs"]):
            continue
        if any(set(t["paths"]).intersection(other["paths"]) or
               overlaps(t.get("resources",{}),other.get("resources",{})) for other in taken):
            continue
        try:
            check_overlaps(db,project,run["id"],t["paths"])
        except ValueError:
            continue
        result.append(key)
        taken.append(t)
    return result


def derive(plan,tasks,files,edges):
    from .navigation import resources
    previous={}
    for item in plan.tasks:
        task=tasks[item.id]
        footprint=set(item.regions)
        todo=list(footprint)
        while todo:
            path=todo.pop()
            for dep in edges.get(path,()):
                if dep not in footprint:
                    footprint.add(dep)
                    todo.append(dep)
        for path in footprint:
            if path.endswith(".php") and path in files and getattr(files,"sizes",{}).get(path,0)<=512000:
                item.resources.update(resources(path,files[path][0].decode(errors="replace")))
        for path,edits in item.replacements.items():
            item.resources.update(resources(path,"\n".join(edits.values())))
        require(len(item.resources)<=64,"Split task with too many shared resources")
        task["resources"]=dict(item.resources)
        for other,reach in previous.items():
            linked=footprint.intersection(tasks[other]["paths"]) or reach.intersection(task["paths"])
            if linked or overlaps(tasks[other]["resources"],item.resources):
                require(other in item.needs,"Add dependency "+other+" to "+item.id+" for shared source or resource")
        previous[item.id]=footprint


def overlaps(left,right):
    return any("write" in (left[k],right[k]) for k in left.keys() & right.keys())


def conflict(db,g,pool):
    rows=db.execute("""SELECT j.id,j.project,j.run,j.task,j.body,a.pool FROM cli_jobs j
        LEFT JOIN cli_attempts a ON j.id=a.job AND a.result='pending'
        WHERE j.state='RUNNING' ORDER BY j.updated""").fetchall()
    if len(rows)>=2:
        return "Two workers active",rows[0]["id"]
    for row in rows:
        if not row["pool"] or row["pool"]==pool:
            return "Quota pool busy",row["id"]
        body=json.loads(row["body"])
        if overlaps(body.get("resources",{}),g.get("resources",{})):
            return "Shared resource busy",row["id"]
        other=body.get("paths")
        if not other or not g.get("paths") or set(other).intersection(g["paths"]):
            return "File reservation busy",row["id"]
        if (row["project"],row["run"],row["task"])==(g["project"],g["run"],g["task"]):
            return "Task busy",row["id"]
    return None


def compatible(db,project,r,task,version):
    # Never carry a grant across pause/resume, repair, approval or a new lease on its task.
    if version==r["version"]:
        return True
    if task not in r["tasks"] or not 0<version<r["version"]:
        return False
    events=db.execute("""SELECT action,task FROM events WHERE project=? AND id=?
        AND version>? AND version<=?""",(project,r["id"],version,r["version"])).fetchall()
    t=r["tasks"][task]
    return len(events)==r["version"]-version and all(
        action in ("claim","submit") and other in r["tasks"] and other!=task
        and other not in t["needs"] and task not in r["tasks"][other]["needs"]
        and not overlaps(t.get("resources",{}),r["tasks"][other].get("resources",{}))
        and set(t["paths"]).isdisjoint(r["tasks"][other]["paths"])
        for action,other in events)
