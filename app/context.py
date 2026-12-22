"""Bounded, extractive MCP responses. Tasks and returned text are never logged here."""

import json
import re
import time
import unicodedata
from functools import lru_cache

import tiktoken

from .features import TAXONOMY, InvalidFeature, catalog, restrict
from .store import clean

DEFAULT_BUDGET = 1200
MIN_BUDGET = 128
MAX_BUDGET = 8000
TTL = 7 * 86400


@lru_cache(maxsize=1)
def encoding():
    # The wheel includes the hash-checked vocabulary, including in offline Docker.
    return tiktoken.get_encoding("cl100k_base_offline")


def count(text):
    return len(encoding().encode_ordinary(text))


def clip(text, limit):
    if limit <= 0:
        return ""
    enc = encoding()
    tokens = enc.encode_ordinary(text)
    if len(tokens) <= limit:
        return text
    end = limit - 1
    while end > 0:
        short = enc.decode(tokens[:end], errors="ignore").rstrip() + "…"
        if count(short) <= limit:
            return short
        end -= 1
    return "…"


def words(text):
    text = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return set(re.findall(r"[^\W_]+", text))


def passages(note, terms):
    """Keep exact sentences, favouring query hits and recorded bug fixes."""
    chunks = []
    for line in note["body"].splitlines():
        line = line.strip()
        if not line or line.startswith("## "):
            continue
        if note["kind"] == "architecture":
            # A setting, its default and how to change it often span adjacent sentences.
            parts = [line]
        else:
            parts = re.split(r"(?<=[.!?])\s+", line)
        for part in parts:
            for pos in range(0, len(part), 420):
                fragment = part[pos : pos + 420]
                score = len(terms & words(fragment))
                chunks.append((score, fragment))
    best = max(chunks, default=(0, ""), key=lambda p: p[0])[1]
    fix = re.search(r"(?im)^## (?:Cách sửa|Fix)\s*\n([^\n]+)", note["body"])
    cause = re.search(r"(?im)^## (?:Nguyên nhân|Root cause)\s*\n([^\n]+)", note["body"])
    facts = []
    if fix:
        facts.append("Fix: " + fix[1])
    if cause:
        facts.append("Cause: " + cause[1])
    seen = {m[1] for m in (fix, cause) if m}
    if chunks and note["kind"] == "rule":
        facts.append(chunks[0][1])
        seen.add(chunks[0][1])
    if note["evidence"] and fix:
        facts.append("Tests: " + " ".join(note["evidence"].split()))
    if best and best not in seen:
        facts.append(best)
        seen.add(best)
    if note["evidence"] and not fix:
        facts.append("Evidence: " + " ".join(note["evidence"].split()))
    # Prefer a passage covering a missing term over a second mention of
    # the same word. Break ties by the original paragraph order.
    missing = terms - words(" ".join(facts))

    def gain(pair):
        return (len(missing & words(pair[1])) if missing else 0, pair[0])

    for score, fragment in sorted(chunks, key=gain, reverse=True):
        if note["kind"] == "architecture" and len(facts) >= 2:
            break
        if score and fragment not in seen and len(facts) < 5:
            facts.append(fragment)
            seen.add(fragment)
    return facts


def render_note(note, terms, files, changed, budget):
    paths = sorted(
        note["files"], key=lambda path: (path not in changed, path not in files)
    )
    stale = bool(changed.intersection(paths))
    ref = f"{note['kind']}/{note['key']} {note['status']} {note['module']}"
    if stale:
        ref += " RECHECK"
    if note["revision"]:
        ref += " @" + note["revision"][:12]
    space = budget - count(ref) - 6
    if space < 16:
        return ""
    title = clip(" ".join(note["title"].split()), min(38, space // 4))
    lines = [ref + " | " + title]
    if paths and space > 44:
        lines.append(clip(", ".join(paths[:3]), min(65, space // 4)))
    remaining = budget - count("\n".join(lines)) - 1
    facts = passages(note, terms)
    if facts:
        portions = (
            min(3, len(facts))
            if remaining >= 54 and note["kind"] != "architecture"
            else 1
        )
        for i, fact in enumerate(facts):
            if remaining < 10:
                break
            part = clip(fact, min(160, remaining // max(1, portions - i)))
            lines.append(part)
            remaining -= count(part) + 1
    return clip("\n".join(lines), budget)


def resolve_feature(options, feature):
    if not feature or feature == "unclassified" or feature in options:
        return feature
    matches = [k for k, item in options.items() if feature in item["urls"]]
    if len(matches) != 1:
        raise InvalidFeature("Unknown or ambiguous feature. Supply a confirmed code.")
    return matches[0]


def topic_links(note):
    """Concrete file, feature and title identifiers shared by a workflow and a bug."""
    ids = set(re.findall(r"\b[A-Z][A-Z0-9]{2,11}\b", note["title"])) - {
        "API",
        "SQL",
        "PHP",
        "CSV",
        "URL",
        "HTTP",
    }
    return set(note["files"]), set(note.get("feature_codes", [])), ids


def candidates(
    store,
    project,
    task,
    feature,
    module,
    paths,
    semantic,
    bugs_only,
    *,
    automatic=False,
):
    """Bound each candidate source; exact paths work even outside search top-k."""
    kind = "bug" if bugs_only else ""
    extra, args = restrict(store.db, project, feature, module)
    where = "project=? AND key<>? AND (?='' OR kind=?)" + extra
    params = (project, TAXONOMY, kind, kind, *args)
    ranked = {}
    mode = "files"
    pending = 0
    if task or (feature and not paths):
        hits = store.search(
            project,
            task,
            kind,
            semantic,
            limit=36,
            feature=feature,
            module=module,
            min_similarity=0.84,
            prefer_all=not automatic,
        )
        mode = hits["mode"]
        pending = hits["pending"]
        ranked = {(r["kind"], r["key"]): i for i, r in enumerate(hits["items"])}
    predicates = []
    if ranked:
        predicates.append("json_array(kind,key) IN (SELECT value FROM json_each(?))")
        params += (json.dumps(list(ranked)),)
    if paths:
        predicates.append(
            "EXISTS (SELECT 1 FROM json_each(payload,'$.files') WHERE value IN (SELECT value FROM json_each(?)))"
        )
        params += (json.dumps(sorted(paths)),)
    if not predicates:
        return [], mode, pending
    rows = store.db.execute(
        "SELECT payload FROM notes WHERE "
        + where
        + " AND ("
        + " OR ".join(predicates)
        + ") ORDER BY updated DESC,id DESC LIMIT 80",
        params,
    )
    terms = words(task)
    acronyms = (
        {w.lower() for w in task.split() if w.isascii() and w.isupper()}
        if automatic
        else set()
    )
    primary = []
    secondary = []
    results = []
    for row in rows:
        note = json.loads(row["payload"])
        rank = ranked.get((note["kind"], note["key"]), 40)
        exact = bool(paths.intersection(note["files"]))
        # When only file paths are given, require a real path match.
        if paths and not task and not exact:
            continue
        score = 100 * exact + 18 / (rank + 2)
        title_hits = terms & words(note["title"] + " " + note["key"])
        score += 4 * len(title_hits)
        score += 7 * (note["status"] in ("verified", "fixed"))
        score += 3 * (note["kind"] == "bug")
        score += 4 * (feature in note.get("feature_codes", []))
        if automatic and terms and not exact:
            # FTS prefix matches are only candidates. Require whole words in
            # the note, not incidental prefixes, file names or status metadata.
            matches = title_hits | (
                terms & words(note["body"] + " " + note["evidence"])
            )
            anchor = bool(matches & acronyms)
            if not matches:
                continue
            score += 10 * len(matches) + 20 * anchor
            if anchor and len(matches) >= min(2, len(terms)):
                primary.append((score, note))
            else:
                secondary.append((score, note, len(matches), bool(title_hits)))
            continue
        results.append((score, note))
    results.extend(primary)
    # A regression can omit the requested abbreviation while referencing the
    # same workflow. Require corroboration before including a single-word hit.
    identifiers = [topic_links(n) for _, n in primary]
    for score, note, hits, in_title in secondary:
        enough = hits >= min(2, len(terms))
        if not primary and enough:
            results.append((score, note))
        elif primary and note["kind"] == "bug" and in_title:
            files, codes, ids = topic_links(note)
            if enough or any(
                files & f or codes & c or ids & i for f, c, i in identifiers
            ):
                results.append((score, note))
    results.sort(key=lambda item: -item[0])
    # Automatic prompt context should not promote a weak hit for type diversity.
    if automatic and terms:
        return [n for _, n in results], mode, pending
    # Cover several kinds before filling the rest of the pack.
    first, rest = [], []
    kinds = set()
    for score, n in results:
        if n["kind"] in kinds and score < 100:
            rest.append(n)
        else:
            first.append(n)
            kinds.add(n["kind"])
    return first + rest, mode, pending


def build_context(
    store,
    project,
    task="",
    feature=None,
    module=None,
    files=None,
    changed_files=None,
    max_tokens=DEFAULT_BUDGET,
    semantic=False,
    bugs_only=False,
    selected=None,
    automatic=False,
):
    if not MIN_BUDGET <= max_tokens <= MAX_BUDGET:
        raise ValueError("Invalid token budget")
    task = clean(task.strip())
    files = set(files or [])
    changed = set(changed_files or [])
    paths = files | changed
    if not (words(task) or feature or paths):
        raise ValueError("Provide task, feature or files")
    for path in paths:
        clean(path)
        if path.startswith("/") or ".." in path.split("/") or ".env" in path:
            raise ValueError("Use relative module-prefixed paths")
    with store.lock:
        if feature or not task:
            store.sync(project)
        options = catalog(store.db, project)["features"] if feature else {}
        feature = resolve_feature(options, feature)
        info = options.get(feature, {})
        notes, mode, pending = candidates(
            store,
            project,
            task,
            feature,
            module,
            paths,
            semantic,
            bugs_only,
            automatic=automatic,
        )
        issues = store.issues[project]
    # Keep encoding and extraction outside the DB lock.
    header = "Verify excerpts in code. " + mode
    if issues:
        header += f" | index issues={len(issues)}"
    if pending:
        header += " | E5 partial"
    if changed and any(changed.intersection(n["files"]) for n in notes):
        header += " | RECHECK=changed files"
    if feature:
        summary = [feature, info.get("name", ""), *info.get("urls", [])[:1]]
        if info.get("related"):
            summary.append("Related: " + ", ".join(info["related"]))
        summary.append(info.get("description", ""))
        header += "\n" + clip(
            " · ".join(filter(None, summary)), min(130, max_tokens // 5)
        )
    terms = words(task)
    blocks = []
    bugs = 0
    remaining = max_tokens - count(header) - 14
    for i, note in enumerate(notes[:12]):
        if remaining < 36:
            break
        share = remaining // min(max(1, 4 - i), len(notes) - i)
        block = render_note(
            note, terms, files, changed, min(360, remaining, max(60, share))
        )
        if not block:
            continue
        blocks.append(block)
        if selected is not None:
            selected.append(note)
        bugs += int(note["kind"] == "bug")
        remaining -= count(block) + 2
    delivered = bool(blocks)
    if not notes:
        blocks.append("No matches. Check scope or search source.")
    limited = len(notes) > len(blocks) or remaining < 0
    if limited:
        blocks.append("More matches omitted.")
    result = "\n\n".join([header, *blocks])
    limited = limited or count(result) > max_tokens or "…" in result
    result = clip(result, max_tokens)
    used = count(result)
    with store.lock, store.db:
        store.db.execute(
            """INSERT INTO context_stats VALUES (?,1,?,?,?,?)
        ON CONFLICT(project) DO UPDATE SET calls=calls+1,hits=hits+excluded.hits,
        tokens=tokens+excluded.tokens,clipped=clipped+excluded.clipped,bugs=bugs+excluded.bugs""",
            (project, int(delivered), used, int(limited), bugs),
        )
    return result


def checkpoint(store, project, owner, action, done="", next_step=""):
    """One explicitly saved handoff per account/project. No transcript or version history."""
    now = int(time.time())
    with store.lock, store.db:
        store.db.execute("DELETE FROM checkpoints WHERE expires<=?", (now,))
        if action == "save":
            if not done.strip() or not next_step.strip():
                raise ValueError("Both done and next_step are required")
            store.db.execute(
                "INSERT OR REPLACE INTO checkpoints VALUES(?,?,?,?,?)",
                (
                    project,
                    owner,
                    clean(done.strip()),
                    clean(next_step.strip()),
                    now + TTL,
                ),
            )
            return "Saved for seven days."
        if action == "clear":
            store.db.execute(
                "DELETE FROM checkpoints WHERE project=? AND owner=?", (project, owner)
            )
            return "Cleared."
        row = store.db.execute(
            "SELECT done,next_step FROM checkpoints WHERE project=? AND owner=?",
            (project, owner),
        ).fetchone()
    return ("Done: " + row[0] + "\nNext: " + row[1]) if row else "No checkpoint."
