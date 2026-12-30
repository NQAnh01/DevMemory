"""Ranges refer to immutable baseline line numbers. No last-writer-wins merges."""
from difflib import SequenceMatcher
from app.safety import clean
from app.workflow.engine import require
from .snapshot import candidate, permitted


def ranges(value):
    return value if value and isinstance(value[0], list) else [value]


def validate(files, regions, edits):
    require(regions and edits.keys() <= regions.keys(), "Specify scope for every edit")
    for path, raw in regions.items():
        permitted(path)
        if hasattr(files, "allowed"):
            files.allowed(path)
        windows = ranges(raw)
        count = len(files[path][0].decode().splitlines()) if path in files else None
        last = 0
        for pair in windows:
            require(len(pair) == 2 and all(type(n) is int for n in pair), "Invalid region")
            a, b = pair
            if count is None:
                require(windows == [[1, 0]], "New files require [1,0]")
            else:
                require(last < a <= b <= count, "Invalid existing region or overlapping ranges")
            last = b
        require(set(edits.get(path, {})) <= {str(a) for a, b in windows},
                "Replacement outside approved scope")


def pinned(tasks):
    """True when Gate 2 already holds the exact text of every region."""
    return bool(tasks) and all(
        str(a) in (t.get("replacements") or {}).get(path, {})
        for t in tasks.values() for path, raw in t.get("regions", {"": [0, 0]}).items() for a, _ in ranges(raw))


def expand(files, task, prior, edits):
    """Build complete texts from replacements of approved regions. Every later check still runs on the full text."""
    require(isinstance(edits, dict) and set(edits) == set(task["paths"]), "Expected exact approved files")
    result = {}
    for path, parts in edits.items():
        windows = {str(a): (a, b) for a, b in ranges(task["regions"][path])}
        require(isinstance(parts, dict) and parts and parts.keys() <= windows.keys()
                and all(isinstance(text, str) for text in parts.values()),
                "Key each edit by the first line of an approved region")
        lines = prior[path] if path in prior else files[path][0].decode() if path in files else ""
        lines = lines.splitlines(True)
        # Bottom up, so baseline line numbers of the remaining regions stay valid.
        for a, b in sorted((windows[key] for key in parts), reverse=True):
            lines[a-1:b] = [parts[str(a)]]
        result[path] = clean("".join(lines))
    return result


def combine(tasks):
    regions, edits = {}, {}
    for t in tasks.values():
        for path, raw in t["regions"].items():
            regions.setdefault(path, []).extend(ranges(raw))
            edits.setdefault(path, {}).update(t.get("replacements", {}).get(path, {}))
    return {p: sorted(v) for p,v in regions.items()}, edits


def check(files, regions, changes, edits=None):
    edits = edits or {}
    require(changes and changes.keys() <= regions.keys(), "Outside approved scope")
    result = files.copy()
    for path, value in changes.items():
        raw = regions[path]
        windows = ranges(raw)
        if len(windows) == 1:
            result[path] = candidate(files, {path: windows[0]}, {path:value}, edits)[path]
            continue
        original, mode = files[path]
        lines = original.decode().splitlines(True)
        updated = value.splitlines(True)
        changes_by_range = {}
        for op, a, b, c, d in SequenceMatcher(None, lines, updated, autojunk=False).get_opcodes():
            if op == "equal":
                continue
            owners = [(i,j) for i,j in windows if i-1 <= a and b <= j]
            require(len(owners) == 1, "Outside approved region or ambiguous insertion")
            changes_by_range.setdefault(owners[0], []).append((a,b,updated[c:d]))
        require(changes_by_range, "Empty edit")
        for pair, ops in changes_by_range.items():
            isolated = lines.copy()
            for a,b,part in reversed(ops):
                isolated[a:b] = part
            candidate(files, {path:list(pair)}, {path:"".join(isolated)}, edits)
        result[path] = value.encode(), mode
    return result


def submit(files, tasks, task, prior, changes):
    """Shared files are cumulative. Preserve all earlier approved edits exactly."""
    regions, edits = combine(tasks)
    result = check(files, regions, changes, edits)
    for path, value in changes.items():
        if len([t for t in tasks.values() if path in t["regions"]]) < 2:
            continue
        base = files[path][0].decode().splitlines(True)
        old = prior.get(path, "".join(base)).splitlines(True)
        new = value.splitlines(True)
        own = ranges(task["regions"][path])
        isolated = base.copy()
        for op,a,b,c,d in SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
            if op == "equal":
                continue
            require(b-a == d-c and any(i-1 <= a and b <= j for i,j in own),
                    "Shared file requires independent line-stable edits")
            isolated[a:b] = new[c:d]
        check(files, task["regions"], {path:"".join(isolated)}, task.get("replacements"))
    return result
