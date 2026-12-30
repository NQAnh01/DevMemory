"""Rule sets that belong to projects. The shared rules stay in maintenance.py."""
from difflib import SequenceMatcher
from fnmatch import fnmatch
import json
import os
from pathlib import Path
import re
import sys

import yaml

from app.workflow.engine import require

BUILTIN = {"access": ["R24", "R25"]}
ID = re.compile(r"[A-Z][A-Z0-9]{1,9}-\d{2}")
NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
FIELDS = {"id", "text", "paths", "forbid", "match", "must"}


def register(commands):
    part = commands.add_parser("ruleset")
    actions = part.add_subparsers(dest="action", required=True)
    actions.add_parser("list")
    actions.add_parser("show").add_argument("--path")
    for name in ("use", "unuse"):
        actions.add_parser(name).add_argument("name")


def home(root=None):
    return Path(root) if root else Path.home() / ".devagent"


def words(value, label):
    require(isinstance(value, list) and len(value) <= 100 and all(isinstance(x, str) and 0 < len(x) <= 300 for x in value),
            "Expected a list of text: " + label)
    return value


def parse(name, text):
    try:
        body = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ValueError(f"Rule set {name} is not valid YAML") from error
    require(isinstance(body, dict) and body.keys() <= {"name", "projects", "enable", "rules"}, f"Rule set {name} has unknown fields")
    enable = words(body.get("enable") or [], name + " enable")
    require(set(enable) <= BUILTIN.keys(), f"Rule set {name} enables an unknown check")
    rules, seen = body.get("rules") or [], set()
    require(isinstance(rules, list) and len(rules) <= 100, f"Rule set {name} needs a list of rules")
    for rule in rules:
        require(isinstance(rule, dict) and rule.keys() <= FIELDS and ID.fullmatch(str(rule.get("id")))
                and rule["id"] not in seen, f"Rule set {name} has an invalid or repeated rule ID")
        seen.add(rule["id"])
        require(isinstance(rule.get("text"), str) and 8 <= len(rule["text"]) <= 400, "Rule text needs 8 to 400 characters: " + rule["id"])
        words(rule.get("paths", []), rule["id"])
        require(("match" in rule) == ("must" in rule) and not ("forbid" in rule and "match" in rule),
                "Use forbid, or match together with must: " + rule["id"])
        for key in ("forbid", "match", "must"):
            if key in rule:
                try:
                    re.compile(rule[key])
                except (re.error, TypeError) as error:
                    raise ValueError(f"Invalid {key} pattern: {rule['id']}") from error
    return dict(id=name, name=str(body.get("name") or name)[:60], projects=words(body.get("projects") or [], name + " projects"),
                enable=enable, rules=rules)


def sets(root=None):
    folder = home(root) / "rules"
    result = {}
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else ():
        require(NAME.fullmatch(path.stem) and not path.is_symlink() and path.stat().st_size <= 65536, "Invalid rule set file: " + path.name)
        result[path.stem] = parse(path.stem, path.read_text(encoding="utf8"))
    return result


def links(root=None):
    """Projects attached or detached on this computer. Kept apart from the installed files."""
    path = home(root) / "data" / "rulesets.json"
    if not path.is_file() or path.is_symlink():
        return {}
    body = json.loads(path.read_text())
    require(isinstance(body, dict), "Invalid rulesets.json")
    return body


def attached(item, folder, local):
    folder = Path(folder)
    choice = local.get(item["id"], {}).get(str(folder))
    if choice is not None:
        return bool(choice)
    return any(folder == Path(p).expanduser() if "/" in p else folder.name.casefold() == p.casefold() for p in item["projects"])


def active(folder, root=None):
    """The merged rules of one project. A rule ID may come from one rule set only."""
    local = links(root)
    chosen = [item for item in sets(root).values() if attached(item, folder, local)]
    rules = [rule for item in chosen for rule in item["rules"]]
    require(len({r["id"] for r in rules}) == len(rules), "Two attached rule sets use the same rule ID")
    return dict(sets=[item["id"] for item in chosen], enable=sorted({e for item in chosen for e in item["enable"]}), rules=rules)


def fits(rule, path):
    name = path.rsplit("/", 1)[-1]
    return not rule.get("paths") or any(fnmatch(path if "/" in p else name, p) for p in rule["paths"])


def relevant(project, paths):
    rules = [r for r in (project or {}).get("rules", []) if any(fits(r, p) for p in paths)]
    return dict(sets=(project or {}).get("sets", []), enable=(project or {}).get("enable", []), rules=rules)


def broken(rules, path, before, after):
    """Rules broken by changed lines. Old code nobody touched is never reported."""
    checks = [r for r in rules if ("forbid" in r or "match" in r) and fits(r, path)]
    if not checks:
        return []
    new = after.splitlines()
    changed = {n for op, _, _, c, d in SequenceMatcher(None, before.splitlines(), new, autojunk=False).get_opcodes()
               if op != "equal" for n in range(c, d)}
    result = []
    for rule in checks:
        for found in re.finditer(rule.get("forbid") or rule["match"], after):
            first = after.count("\n", 0, found.start())
            last = first + found.group().count("\n")
            if changed.intersection(range(first, last+1)) and ("forbid" in rule or not re.search(rule["must"], found.group())):
                result.append(rule)
                break
    return result


def pointer(project):
    """One short line for the agent instead of the full text on every call."""
    return f"{', '.join(project['sets'])}. Read ruleset show --path FILE before planning" if project.get("sets") else None


def change(folder, name, on, root=None):
    items = sets(root)
    require(name in items, "Unknown rule set. Available: " + (", ".join(items) or "none"))
    local = links(root)
    local.setdefault(name, {})[str(folder)] = bool(on)
    path = home(root) / "data" / "rulesets.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".rulesets-{os.getpid()}")
    temporary.write_text(json.dumps(local, indent=2, sort_keys=True))
    temporary.replace(path)
    active(folder, root)
    return overview(folder, root)


def overview(folder, root=None):
    local = links(root)
    result = []
    for item in sets(root).values():
        places = [p for p, on in sorted(local.get(item["id"], {}).items()) if on]
        result.append(dict(id=item["id"], name=item["name"], active=attached(item, folder, local),
                           projects=sorted({*item["projects"], *places}), enable=item["enable"],
                           rules=[dict(id=r["id"], text=r["text"], paths=r.get("paths", []),
                                       checked="forbid" in r or "match" in r) for r in item["rules"]]))
    return result


def execute(folder, args, root=None):
    if args.action == "list":
        return overview(folder, root)
    if args.action == "show":
        project = active(folder, root)
        if args.path:
            project = relevant(project, [args.path])
        from .maintenance import RULES
        # Checked rules are included so that the agent avoids a rejected attempt.
        return dict(sets=project["sets"], rules={**{i: RULES[i][1] for e in project["enable"] for i in BUILTIN[e]},
                                                 **{r["id"]: r["text"] for r in project["rules"]}})
    if args.action == "unuse":
        # Dropping checks is a human decision, so an agent without a terminal cannot do it.
        require(sys.stdin.isatty(), "Manual terminal required")
        print("Confirm unuse " + args.name, file=sys.stderr)
        require(input() == "unuse " + args.name, "Cancelled")
    return change(folder, args.name, args.action == "use", root)
