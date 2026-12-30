"""Economical coding. A cheap model drafts exact replacements before Gate 2, the human approves them,
then build submits the approved text locally without another model call."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import re
import time

from app.safety import clean
from app.workflow.engine import live, require
from . import factory, lifecycle, maintenance, ruleset, scope
from .core import CODERS, Hub
from .gateway import check_budget, invoke
from .snapshot import digest, snapshot

CONTEXT, HEAD, TRIES, LIMIT = 60, 30, 2, 64000
BLOCK = re.compile(r"(?m)^@@@ (\S+):(\d+)[ \t]*\n(.*?)^@@@ end[ \t]*$", re.S)


def register(commands):
    part = commands.add_parser("draft")
    part.add_argument("run")
    part.add_argument("--file", type=Path, required=True)
    commands.add_parser("build").add_argument("run")


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS drafts(call_id INTEGER PRIMARY KEY, project TEXT, run TEXT,
        task TEXT, edits TEXT, request TEXT, response TEXT)""")


def source(task, prior, files):
    """Approved regions plus nearby lines, never whole large files."""
    parts = []
    for path, raw in task["regions"].items():
        windows = scope.ranges(raw)
        if path not in files:
            parts.append(f"NEW FILE {path}\nREPLACE {path}:1 with the complete file.")
            continue
        lines = prior.get(path, files[path][0].decode()).splitlines()
        shown = set(range(1, min(HEAD, len(lines))+1))
        for a, b in windows:
            shown.update(range(max(1, a-CONTEXT), min(len(lines), b+CONTEXT)+1))
        text, last = [], 0
        for i in sorted(shown):
            if i != last+1:
                text.append("[lines omitted]")
            text.append(lines[i-1])
            last = i
        parts.append(f"CONTEXT {path}, read only\n" + "\n".join(text))
        for a, b in windows:
            parts.append(f"REPLACE {path}:{a} (lines {a} to {b}). Current text:\n" + "\n".join(lines[a-1:b]))
    return "\n\n".join(parts)


def prompt(plan, task, prior, files):
    contract = {k: plan[k] for k in ("intent", "rules", "contracts", "reuse", "preserve", "prohibited", "allowed_behavior")}
    contract.update(goal=task["goal"], acceptance={k: plan["ac"][k] for k in task["criteria"]},
                    permissions={p: v for p, v in plan["maintenance"].items() if p in task["regions"]})
    own = ruleset.relevant(getattr(files, "project", None), task["regions"])["rules"]
    if own:
        contract["project_rules"] = [r["id"] + " " + r["text"] for r in own]
    text = clean("\n\n".join([
        maintenance.BRIEF,
        "Implement the goal by rewriting only the regions marked REPLACE. Answer with one block per region and nothing else. "
        "Copy the path and first line number exactly, keep the indentation, write complete lines, no Markdown fences:\n"
        "@@@ path/to/file:LINE\nnew text of that region\n@@@ end",
        "CONTRACT " + json.dumps(contract, ensure_ascii=False), source(task, prior, files)]))
    require(len(text) <= LIMIT, "Task too large to delegate. Split it or narrow its regions")
    return text


def parse(answer, task, files):
    """Read tagged blocks. Reasoning text and code fences around them are ignored."""
    answer = re.sub(r"(?s)<think>.*?</think>", "", answer.replace("\r\n", "\n"))
    edits = {}
    for path, line, text in BLOCK.findall(answer):
        fenced = re.fullmatch(r"(?s)\s*```[\w+-]*\n(.*?)```\s*", text)
        text = fenced[1] if fenced else text
        if path in files and b"\r\n" in files[path][0]:
            text = text.replace("\n", "\r\n")
        require(line not in edits.setdefault(path, {}), "Duplicate block")
        edits[path][line] = text
    wanted = {p: {str(a) for a, _ in scope.ranges(raw)} for p, raw in task["regions"].items()}
    require({p: set(v) for p, v in edits.items()} == wanted,
            "Answer with exactly these blocks: " + ", ".join(f"{p}:{a}" for p, v in wanted.items() for a in sorted(v, key=int)))
    return edits


def check(plan, done, task, prior, files, edits, profile):
    """The same region and maintenance checks that the final candidate must pass."""
    pinned = dict(task, replacements=edits, paths=list(task["regions"]))
    text = scope.expand(files, pinned, prior, edits)
    scope.submit(files, {**done, task["id"]: pinned}, pinned, prior, text)
    proposed = {p: (body.encode(), 0o644) for p, body in {**prior, **text}.items()}
    maintenance.protect({k: v for k, v in plan["invariants"].items() if v["file"] in proposed}, files, proposed)
    maintenance.inspect(files, text, plan["maintenance"], plan["new_tests"], profile)
    return pinned, text


def consent(route, role, task, text):
    """The human approves this exact text for these exact destinations."""
    token = "send " + digest([[(k, m["base"], m["model"]) for k, m in route], role, task, text])[:8]
    with open("/dev/tty", encoding="utf8") as reader, open("/dev/tty", "w", encoding="utf8") as writer:
        # Escape control characters so that source text cannot rewrite the terminal.
        print("".join(c if c.isprintable() or c in "\n\t" else "?" for c in text), file=writer)
        print("\nTask", task, "· gửi tối đa", TRIES, "lần cho mỗi model, kèm lý do bị từ chối nếu phải thử lại:", file=writer)
        for _, m in route:
            print(" -", ascii(m["name"]), m["model"], m["base"], file=writer)
        print("Gõ", token, "để đồng ý:", file=writer, flush=True)
        require(reader.readline().strip() == token, "Cancelled")


def routes(hub, role, risk, linked):
    state = hub.state()
    require(state["policy"]["enabled"], "No coding model assigned. Run devagent ui, tab Provider")
    pair = state["policy"]["routes"].get(role) or ["", ""]
    # Risky work goes to the stronger model only. Other work may fall back to it.
    ids = [k for k in ([pair[1]] if risk != "low" or linked else pair) if k]
    require(ids, "No model assigned for " + role + (" hard" if risk != "low" or linked else "") + ". Run devagent ui, tab Provider")
    result = [(k, state["models"][k]) for k in dict.fromkeys(ids)]
    for _, m in result:
        require(m["free"], "Only confirmed zero-cost routes are eligible")
        check_budget(state["policy"], m)
    return result


def draft(engine, hub, project, args):
    body = lifecycle.read_body(args.file, engine.folder)
    body = body.get("data", body) if body.get("action") == "plan" else body
    if isinstance(body.get("suites"), list) and body["suites"]:
        body.setdefault("image", body["suites"][0].get("image"))
    plan = factory.Plan.model_validate(body).model_dump()
    require(plan["offload"] and plan["dispatch"], "Set offload true and dispatch {task: role} in the plan")
    r = engine.read(project, args.run)
    require(r.get("protocol") == 6 and r.get("execution", "managed") == "managed" and r["state"] == "active"
            and r["index"] == 0 and r.get("gate1"), "Draft needs an active Phase 1 run with context submitted")
    manifest, files = snapshot(engine.folder)
    require(digest(manifest) == r["baseline"], "Baseline drift. Reopen Phase 1")
    if not r.get("sharing"):
        r = engine.apply(project, "local-human", "share", args.run, r["version"], "share")
    # Find planning mistakes before spending any model call. Exact text is still missing here.
    factory.prepare(deepcopy(r), dict(plan, maintenance={}, tasks=[dict(t, replacements={}) for t in plan["tasks"]]), files)
    profile = maintenance.plan_profile(files, set(plan["inputs"]) - factory.inventory_files(files),
                                       {p for t in plan["tasks"] for p in t["regions"]})
    done, prior, saved, report = {}, {}, [], []
    for task in plan["tasks"]:
        role = plan["dispatch"].get(task["id"])
        if not role:
            require(all(str(a) in task["replacements"].get(p, {}) for p, raw in task["regions"].items()
                        for a, _ in scope.ranges(raw)), "Pin replacements or dispatch task " + task["id"])
            done[task["id"]], text = check(plan, done, task, prior, files, task["replacements"], profile)
            prior.update(text)
            continue
        require(role in CODERS, "Coding role required")
        linked = bool(task["needs"]) or any(task["id"] in t["needs"] for t in plan["tasks"])
        route = routes(hub, role, plan["risk"], linked)
        request = prompt(plan, task, prior, files)
        consent(route, role, task["id"], request)
        problems, answer = [], None
        for mid, model in route:
            extra = ""
            for _ in range(TRIES):
                try:
                    result = invoke(hub, mid, model, role, request + extra, args.run, task["id"])
                except ValueError as exc:
                    problems.append(model["model"] + ": " + str(exc))
                    break
                try:
                    edits = parse(result["answer"], task, files)
                    pinned, text = check(plan, done, task, prior, files, edits, profile)
                    answer = result
                    break
                except (ValueError, SyntaxError) as exc:
                    problems.append(model["model"] + ": " + str(exc)[:300])
                    extra = "\n\nYour previous answer was rejected: " + str(exc)[:300] + "\nCorrect it and answer in the same format."
            if answer:
                break
        require(answer, "No usable draft for task " + task["id"] + ". " + " | ".join(problems))
        done[task["id"]] = pinned
        prior.update(text)
        task["replacements"] = edits
        saved.append((answer["call_id"], project, args.run, task["id"], digest(edits), digest(request), digest(answer["answer"])))
        report.append(dict(task=task["id"], model=answer["model"], sent=answer["input"], received=answer["output"], retries=len(problems)))
    result = engine.apply(project, "local-agent", "plan", args.run, r["version"], "plan with drafted code", data=plan, compact=True)
    with hub.db() as db:
        init(db)
        db.executemany("INSERT INTO drafts VALUES(?,?,?,?,?,?,?)", saved)
    return dict(id=args.run, version=result["version"], state=result["state"], drafted=report, reports=result["reports"],
                next=f"Read PHASE.md, then devagent approve {args.run} {result['version']}")


def cases(plan, task):
    if plan.get("suites"):
        return [tc for s in plan["suites"] for tc in s["cases"] if tc["ac"] in task["criteria"]]
    return [dict(id=f"TC-{ac}-{kind}", ac=ac, category=kind, input=plan["ac"][ac]["given"],
                 action=plan["ac"][ac]["when"], expected=plan["ac"][ac]["then"])
            for ac in task["criteria"] for kind in plan["ac"][ac]["coverage"]]


def build(engine, hub, project, args):
    """Submit text that Gate 2 already approved word for word, then run QA once."""
    r = engine.read(project, args.run)
    require(r.get("factory") == 3 and r["state"] == "active" and r["index"] == 1, "Approved plan required")
    submitted = []
    for key, task in r["tasks"].items():
        if task["state"] == "testing":
            continue
        require(not live(task, time.time()), "Task already claimed: " + key)
        edits = task.get("replacements") or {}
        missing = [f"{p}:{a}" for p, raw in task["regions"].items() for a, _ in scope.ranges(raw) if str(a) not in edits.get(p, {})]
        require(not missing, f"Task {key} has no approved text for {', '.join(missing[:10])}. Claim and submit edits instead")
        r = engine.apply(project, "local-agent", "claim", args.run, r["version"], "claim", key)
        lease = r["tasks"][key]["lease"]
        with closing(engine.connect()) as db:
            row = engine.get(db, project, args.run)
        _, files = snapshot(engine.folder)
        text = scope.expand(files, row["tasks"][key], row["changes"], edits)
        with hub.db() as db:
            init(db)
            found = db.execute("""SELECT * FROM drafts WHERE project=? AND run=? AND task=? AND edits=?
                ORDER BY call_id DESC LIMIT 1""", (project, args.run, key, digest(edits))).fetchone()
            if found:
                # Bind the recorded call to the lease and package that finally used its text.
                db.execute("INSERT OR REPLACE INTO proposals VALUES(?,?,?,?,?,?)", (found["call_id"], row["package"],
                           digest(lease), found["request"], found["response"], digest(text)))
        r = engine.apply(project, "local-agent", "submit", args.run, r["version"], "approved text", key,
                         dict(lease=lease, edits=edits, cases=cases(r["plan"], task)))
        submitted.append(key)
    if r["index"] == 2 and "qa" not in r:
        r = engine.apply(project, "qa-runner", "qa", args.run, r["version"], "QA")
    qa = r.get("qa") or {}
    return dict(id=args.run, version=r["version"], state=r["state"], submitted=submitted, reports=r["reports"],
                verdict=qa.get("verdict", "NOT RUN"), reason=qa.get("reason"),
                failed=[k for k, row in qa.get("results", {}).items() if row["status"] != "PASS"])


def execute(engine, root, project, args):
    return dict(draft=draft, build=build)[args.command](engine, Hub(root, project), project, args)
