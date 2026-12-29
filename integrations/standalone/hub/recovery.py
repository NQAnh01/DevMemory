"""Local context intake and two-root verification. No approval from imported notes."""
import json
from contextlib import closing
import os
from pathlib import Path
import stat
import uuid

from app.safety import clean
from app.workflow.engine import require
from .snapshot import FLAGS, digest, snapshot, visible


def identity(root):
    return digest(os.fsencode(root))


def doctor(root):
    manifest, files = snapshot(root)
    groups = {}
    for name, size in files.sizes.items():
        group = name.split("/", 1)[0] if "/" in name else "(root)"
        counts = groups.setdefault(group, dict(files=0, bytes=0))
        counts["files"] += 1
        counts["bytes"] += size
    return dict(baseline=digest(manifest), files=len(files), bytes=sum(files.sizes.values()),
                groups=groups, skipped_entries=files.skipped, profile=str(files.profile),
                exclusions=list(files.rules), materialization_mib=64)


def read_notes(path):
    path = path.absolute()
    require(path.resolve() == path and path.suffix.lower() == ".md"
            and all(visible(part) or part in {".gemini", ".config", ".local"} for part in path.parts[1:]), "Select regular non-private Markdown")
    with os.fdopen(os.open(path, FLAGS), "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= 262144,
                "Unsafe or oversized context")
        data = stream.read(262145)
        require(len(data) == info.st_size and os.fstat(stream.fileno()).st_ctime_ns == info.st_ctime_ns
                and data.strip(), "Empty or changing context")
    return dict(sha256=digest(data), notes=clean(data.decode()), provenance="unapproved")


def revision(root):
    if not (root / ".git").exists():
        return None
    from .local import client
    raw = client(root)(["status", "--porcelain=v2", "--branch", "--no-ahead-behind",
                        "--ignore-submodules=all", "--no-renames", "-z"])
    headers = {}
    for item in raw.split(b"\0"):
        for key in ("oid", "head"):
            prefix = ("# branch." + key + " ").encode()
            if item.startswith(prefix):
                headers[key] = clean(item[len(prefix):].decode())
    require(headers.keys() == {"oid", "head"}, "Missing local branch evidence")
    return dict(**headers, status_sha256=digest(raw))


def recover(engine, state, args):
    from .factory import Factory
    roots = [engine.folder]
    if args.peer:
        peer = args.peer.absolute()
        require(peer.resolve() == peer and peer.is_dir() and
                all(p.lower() != ".git" for p in peer.parts) and
                all(not p.is_relative_to(peer) and not peer.is_relative_to(p)
                    for p in (engine.folder, state)), "Separate regular peer required")
        roots.append(peer)
    context = read_notes(args.context)
    members = {str(p): uuid.uuid4().hex for p in roots}
    recovery = dict(context=context, members=members,
                    revisions={str(p): revision(p) for p in roots})
    for p in roots:
        snapshot(p)
    for p in roots:
        Factory(state, p).apply(identity(p), "local-agent", "start", summary=args.title,
                                data=dict(mode="dev", recovery=recovery))
    return dict(runs=members, revisions=recovery["revisions"], context_sha256=context["sha256"], phase=1, approved=False)


def validate_pair(r, other, final=False):
    from .factory import package, verify_receipt
    require(r["recovery"] == other.get("recovery") and r["id"] != other["id"]
            and {r["id"], other["id"]} == set(r["recovery"]["members"].values()),
            "Wrong peer or context")
    for row in (r, other):
        require(row.get("gate1") and row.get("plan") and row["package"] == package(row)
                and row["state"] not in ("cancelled", "paused"), "Peer plan not locked")
        if final:
            require(row["state"] == "completed" and row.get("review") == "APPROVED"
                    and row.get("approval") == row["package"]
                    and row["candidate"] == digest([row["package"], row["changes"]]),
                    "Both reviews required")
            verify_receipt(row)
    a, b = r["plan"], other["plan"]
    shared = a["ac"].keys() & b["ac"].keys()
    def contract(value):
        def unique(pairs):
            require(len(dict(pairs))==len(pairs),"Duplicate contract key")
            return dict(pairs)
        require(value.strip(),"Missing contract")
        if value.lstrip().startswith(("{","[")):
            obj=json.loads(value,object_pairs_hook=unique)
            require(obj,"Empty contract")
            return digest(obj)
        return digest(value.strip().encode())
    require(contract(a["contracts"])==contract(b["contracts"]) and shared
            and bool(a.get("suites"))==bool(b.get("suites")), "Shared contract or acceptance mismatch")
    business=a.get("shared_business",{})
    require(business==b.get("shared_business",{}) and business.keys()<=shared,
            "Shared business contract mismatch")
    for key in shared:
        left,right=a["ac"][key],b["ac"][key]
        require(all(isinstance(ac.get(k),str) and ac[k].strip()
                    for ac in (left,right) for k in ("given","when","then"))
                and left.get("coverage") and left["coverage"]==right.get("coverage"),
                "Incomplete shared acceptance or coverage mismatch")
        if key in business:
            actions=[{tc["action"] for suite in plan["suites"] for tc in suite["cases"] if tc["ac"]==key}
                     for plan in (a,b)]
            require(all(actions) and business[key]["coverage"]==left["coverage"],
                    "Missing shared observation")
            require({frozenset(v) for v in actions}=={frozenset(["phpunit"]),frozenset(["vue"])}
                    and all(business[key].get(next(iter(action)))==criterion
                            for action,criterion in zip(actions,(left,right))),
                    "Cross-adapter observation mismatch")
            continue
        require(left==right,"Shared acceptance mismatch: "+key)
    for key in r["decisions"].keys() & other["decisions"].keys():
        require(all(r["decisions"][key].get(field)==other["decisions"][key].get(field)
                    for field in ("topic","question","answer")),
                "Conflicting shared decision")


def peer_check(engine, db, r, final=False, approving=False):
    members = r.get("recovery", {}).get("members", {})
    if len(members) < 2:
        return
    require(members.get(str(engine.folder)) == r["id"], "Wrong project")
    for path, run in members.items():
        folder = Path(path)
        require(folder.resolve() == folder, "Root moved")
        row = engine.get(db, identity(folder), run)
        if run != r["id"]:
            validate_pair(r, row, final)
            if approving:
                r["peer_plan"] = row["package"]
            else:
                require(r.get("peer_plan") == row["package"] and row.get("peer_plan") == r["package"]
                        and row.get("approval") == row["package"], "Both current approvals required")
        current = snapshot(folder)[0]
        if digest(current) != row["baseline"]:
            require(final, "Peer drift")
            expected = json.loads(Path(row["manifest"]).read_text())
            require(digest(expected) == row["baseline"], "Manifest changed")
            for name, value in row["changes"].items():
                expected[name] = [digest(value.encode()), expected.get(name, [None, 0o644])[1]]
            require(current == expected, "Pair candidate drift")


def pair(engine, project, run):
    with closing(engine.connect()) as db:
        r = engine.get(db, project, run)
        require(len(r.get("recovery", {}).get("members", {})) == 2, "Paired run required")
        peer_check(engine, db, r, True)
        return dict(status="BOTH_REVIEWED", runs=r["recovery"]["members"],
                    contract=digest(r["plan"]["contracts"]), integration="NOT RUN")
