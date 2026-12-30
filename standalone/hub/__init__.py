import json
import sys
import time
from contextlib import closing

from app.safety import clean
from app.workflow.engine import live, require

from .core import CODERS, ROLES, Hub, difficulty
from .gateway import invoke


def register(commands):
    p = commands.add_parser("hub")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("ui").add_argument("--port", type=int, default=0)
    sub.add_parser("status")
    sub.add_parser("config")
    for command in ("route", "work"):
        c = sub.add_parser(command)
        c.add_argument("role", choices=ROLES)
        c.add_argument("--run", required=True)
        c.add_argument("--task", default="")
        c.add_argument("--model", default="")
        c.add_argument("--difficulty", choices=["auto", "easy", "hard"], default="auto")
        c.add_argument("--free-only", action="store_true")


def consent(state, mid, model, role, task, prompt):
    """Approve one exact egress at the terminal, including metadata and fallbacks."""
    from .snapshot import digest
    require(model.get("free") is True and all(type(model.get(k)) in (int,float) and model[k]==0
            for k in ("input","output")),
            "Only confirmed zero-cost routes are eligible")
    grant = dict(run=state["id"], version=state["version"], role=role, task=task,
                 endpoint=model["base"], registry=mid, model=model["model"], content=prompt)
    with open("/dev/tty", "r", encoding="utf8") as reader, open("/dev/tty", "w") as writer:
        token = "share " + digest(grant)
        print(json.dumps(grant, ensure_ascii=True), file=writer)
        print("Confirm permitted data and direct free API access:", token, file=writer, flush=True)
        require(reader.readline().strip() == token, "No sharing consent")


def worker(hub, engine, args, body=None):
    state = engine.read(hub.project, args.run)
    require(state["state"] == "active", "Inactive run")
    coding = args.role in CODERS
    if coding and state.get("factory"):
        require(args.difficulty == "auto" and not args.model,
                "Automatic V3 routing cannot override approved risk")
        require(state["plan"]["dispatch"].get(args.task) == args.role,
                "Unplanned coding dispatch")
    if coding:
        require(
            args.task in state["tasks"] and state["step"] == "execute",
            "Execution task required",
        )
    if not coding:
        require(
            args.difficulty == "auto" and not args.model,
            "Fixed role cannot be overridden",
        )
    reasons = difficulty(state, args.task) if coding else []
    if coding and getattr(args, "linked", False):
        reasons.append("linked imports")
    hard = bool(reasons) if args.difficulty == "auto" else args.difficulty == "hard"
    mandatory_hard = hard and state.get("factory")
    options = hub.route(args.role, hard, args.model, args.free_only)
    report = dict(
        difficulty=("hard" if hard else "easy") if coding else "fixed",
        signals=reasons,
        models=[dict(id=i, name=m["model"], free=m["free"]) for i, m in options],
    )
    config = hub.state()
    policy = config["policy"]
    pair = policy["routes"].get(args.role, ["", ""])
    jev = policy.get("jev")
    use_jev = (
        coding
        and policy["enabled"]
        and jev
        and args.difficulty == "auto"
        and not args.model
        and all(pair)
        and pair[0] != pair[1]
        and not args.free_only
    )
    if args.action == "route":
        return dict(**report, jev_pending=bool(use_jev))
    if not options and not use_jev:
        if policy["enabled"] and any(pair) and (args.model or pair[int(hard)]):
            raise ValueError("Chosen tier blocked by pricing policy")
        return dict(native=True, reason="No authorized model")
    if body is None:
        body = json.loads(sys.stdin.read(70000))
    require(
        isinstance(body, dict)
        and isinstance(body.get("brief"), str)
        and 0 < len(body["brief"]) <= 64000,
        "Supply sanitized brief",
    )
    brief = clean(body["brief"])

    def private_snapshot():
        with closing(engine.connect()) as db:
            row = engine.get(db, hub.project, args.run)
            if coding and row.get("recovery"):
                from .recovery import peer_check
                peer_check(engine, db, row)
            return row

    def send(mid, model, role, content):
        if state.get("factory"):
            from .factory import check_role
            from .snapshot import digest, snapshot
            require(state.get("protocol") == 6, "Legacy work disabled")
            check_role(state, args.role)
            consent(state, mid, model, role, args.task, content)
            latest = private_snapshot()
            require(latest["version"] == state["version"] and
                    digest(snapshot(engine.folder)[0]) == latest["baseline"], "Stale grant")
            if coding:
                require(live(latest["tasks"][args.task], time.time()), "Expired lease")
        return invoke(hub, mid, model, role, content, args.run, args.task)

    if coding:
        t = private_snapshot()["tasks"][args.task]
        require(
            live(t, time.time())
            and body.get("lease") == t.get("lease")
            and t.get("lease"),
            "Live lease required",
        )
        require(t["lease"] not in brief, "Lease in worker brief")
        if use_jev:
            metadata = dict(
                goal=t["goal"],
                criteria=t["criteria"],
                path_count=len(t["paths"]),
                signals=reasons,
                risk=state["risk"],
            )
            try:
                decision = send(jev, config["models"][jev], "jev",
                                json.dumps(metadata, ensure_ascii=False))
                report["jev"] = dict(
                    choice=decision["answer"], confidence=decision["confidence"]
                )
                if not mandatory_hard and decision["confidence"] >= 0.7 and not {
                    "risk",
                    "repair",
                }.intersection(reasons):
                    hard = decision["answer"] == "hard"
            except ValueError as exc:
                report["jev"] = dict(error=str(exc))
            report["difficulty"] = "hard" if hard else "easy"
            options = hub.route(args.role, hard)
            report["models"] = [
                dict(id=i, name=m["model"], free=m["free"]) for i, m in options
            ]
            require(options, "Chosen tier blocked by pricing policy")
        from .maintenance import BRIEF
        brief = (
            BRIEF+"\n"+
            json.dumps(
                {k: t[k] for k in ("paths", "goal", "criteria")}, ensure_ascii=False
            )
            + (
                '\nReturn only JSON with complete replacement text for each changed file: {"files":{"path":"text"}}.\n'
                if args.action == "sandbox" or state.get("factory")
                else "\nPropose a unified diff confined to the listed paths.\n"
            )
            + brief
        )
    errors = []
    for mid, m in options:

        def check():
            r = private_snapshot()
            require(
                r["state"] == "active" and r["version"] == state["version"]
                and (
                    not coding
                    or (
                        args.task in r["tasks"]
                        and live(r["tasks"][args.task], time.time())
                        and r["tasks"][args.task].get("lease") == body["lease"]
                    )
                ),
                "Run changed or lease expired",
            )

        check()
        try:
            result = send(mid, m, args.role, brief)
        except ValueError as exc:
            if str(exc) not in {"Local RPM limit", "HTTP 429", "Provider cooling down"}:
                raise
            errors.append(str(exc))
            continue
        check()
        if coding and state.get("factory"):
            from .snapshot import digest
            proposal = json.loads(result["answer"])
            require(isinstance(proposal, dict) and isinstance(proposal.get("files"), dict)
                    and set(proposal["files"]) == set(t["paths"]), "Invalid coding proposal")
            with hub.db() as ledger:
                ledger.execute("INSERT INTO proposals VALUES(?,?,?,?,?,?)",
                    (result["call_id"], state["package"], digest(body["lease"]), digest(brief),
                     digest(result["answer"]), digest(proposal["files"])))
        return dict(**result, **report, fallback=errors)
    raise ValueError("API unavailable. " + ", ".join(errors))


def dispatch(root, engine, project, folder, args):
    hub = Hub(root, project)
    if args.action == "ui":
        from .web import serve

        return serve(hub, folder, args.port, engine)
    if args.action == "config":
        state = hub.state()
        p = state["policy"]
        data = dict(
            enabled=p["enabled"],
            jev=bool(p.get("jev")),
            roles={
                role: [
                    state["models"][mid]["model"] if mid else "native"
                    for mid in (pair if role in CODERS else pair[:1])
                ]
                for role, pair in p["routes"].items()
                if any(pair)
            },
        )
    else:
        data = hub.state() if args.action == "status" else worker(hub, engine, args)
    print(json.dumps(data, ensure_ascii=False))
