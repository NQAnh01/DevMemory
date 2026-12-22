"""Linux user hooks for Claude Code and Codex. Python 3.10+, standard library."""

import argparse
import getpass
import hashlib
import http.client
import json
import os
import re
import shlex
import sys
import tempfile
import unicodedata
from pathlib import Path

HOME = Path.home()
BASE = HOME / ".config/devmemory"
CONFIG = BASE / "config.json"
HELPER = BASE / "hooks.py"
SETTINGS = {
    "claude": Path(os.getenv("CLAUDE_CONFIG_DIR") or HOME / ".claude")
    / "settings.json",
    "codex": Path(os.getenv("CODEX_HOME") or HOME / ".codex") / "hooks.json",
}
EVENTS = {
    "SessionStart": "restore",
    "UserPromptSubmit": "prompt",
    "PreToolUse": "before",
    "PostToolUse": "after",
    "PostModelRequest": "usage",
}
BUDGET = {"prompt": 600, "restore": 180, "before": 320, "after": 180}
EDITORS = {
    "claude": ["Edit", "MultiEdit", "Write", "NotebookEdit"],
    "codex": ["apply_patch"],
}
IGNORE = {
    "the",
    "how",
    "for",
    "and",
    "use",
    "this",
    "fix",
    "help",
    "with",
    "from",
    "please",
    "check",
    "bug",
    "file",
    "api",
    "client",
    "shared",
    "sua",
    "loi",
    "giup",
    "toi",
    "cho",
    "cua",
    "trong",
    "voi",
    "nay",
    "khi",
    "thi",
    "hay",
    "kiem",
    "tra",
    "lai",
    "them",
    "dung",
    "lam",
    "cac",
    "mot",
    "va",
    "co",
    "la",
    "de",
    "duoc",
    "chua",
    "nhung",
    "nao",
    "khong",
    "vui",
    "long",
    "ban",
    "minh",
}


def request(cfg, data):
    conn = http.client.HTTPConnection("127.0.0.1", cfg["port"], timeout=1.4)
    try:
        conn.request(
            "POST",
            "/hooks",
            json.dumps(data),
            {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + cfg["token"],
            },
        )
        resp = conn.getresponse()
        if resp.status != 200:
            raise ValueError(f"DevMemory HTTP {resp.status}")
        return json.loads(resp.read(4_000_000))
    finally:
        conn.close()


def fold(s):
    s = unicodedata.normalize("NFD", s.casefold().replace("đ", "d"))
    return "".join(c for c in s if not unicodedata.combining(c))


def user_text(prompt):
    """Remove editor attachments before matching paths, features or terms."""
    prompt = re.split(r"(?im)^#{1,4}\s+My request for Codex:\s*", prompt)[-1]
    prompt = re.sub(
        r"(?is)<(ide_opened_file|ide_selection|system-reminder)\b[^>]*>.*?</\1>",
        " ",
        prompt,
    )
    return prompt.strip()[:16000]


def task_terms(prompt, known):
    """Choose one coherent query before applying the five-word limit."""
    fallback = []
    for clause in re.split(r"\n|(?<=[.?!;])\s+", prompt):
        tokens = re.findall(r"[^\W_]+", clause)
        hits = {}
        for token in tokens:
            key = fold(token)
            if key not in known or key in IGNORE:
                continue
            # Preserve explicit abbreviations, but only from the published vocabulary.
            acronym = token.isascii() and token.isupper() and 2 <= len(token) <= 8
            hits.setdefault(key, key.upper() if acronym else key)
        if not hits:
            continue
        if len(hits) == 1:
            if next(iter(hits.values())).isupper() and not fallback:
                return list(hits.values())
            if not fallback:
                fallback = list(hits.values())
            continue
        chosen = sorted(hits, key=lambda k: (not hits[k].isupper(), known[k], -len(k)))[
            :5
        ]
        return [v for k, v in hits.items() if k in chosen]
    return fallback


def select(prompt, index):
    """Never transmit free text. Match only the server's vocabulary."""
    prompt = user_text(prompt)
    folded = fold(prompt)
    terms = task_terms(prompt, index["terms"])
    paths = {
        s.rstrip(".") for s in re.findall(r"(?<![\w/])/?[\w.-]+(?:/[\w.-]+)*", prompt)
    }
    refs = index["refs"]
    files = sorted(
        p for p in paths if p in refs and "/" in p and not p.startswith("/")
    )[:8]
    # Match a class name or basename only if it identifies a single indexed file.
    names = {fold(s) for s in paths if "/" not in s and len(s) >= 4}
    symbols = {}
    for path in refs:
        if "/" not in path or path.startswith("/"):
            continue
        name = path.rsplit("/", 1)[-1]
        for alias in {fold(name), fold(name.rsplit(".", 1)[0])} & names:
            symbols.setdefault(alias, set()).add(path)
    files = sorted(
        set(files) | {next(iter(v)) for v in symbols.values() if len(v) == 1}
    )[:8]
    routes = {
        refs[p][0]
        for p in paths
        if p.startswith("/") and p in refs and len(refs[p]) == 1
    }
    codes = set()
    for code, name in index["features"].items():
        for word in (code, name):
            if len(word) >= 2 and re.search(
                r"(?<![\w-])" + re.escape(fold(word)) + r"(?![\w-])", folded
            ):
                codes.add(code)
    choices = routes or codes
    feature = next(iter(choices)) if len(choices) == 1 else None
    if terms or files or feature:
        return {"terms": terms, "files": files, "feature": feature}


def relative(root, module, path):
    path = path.resolve()
    if not path.is_relative_to(root) or path == root:
        return None
    parts = path.relative_to(root).parts
    if any(
        p.startswith(".") or p in {"node_modules", "vendor", "__pycache__"}
        for p in parts
    ):
        return None
    if re.search(
        r"(?i)(?:\.env|secret|credential|password|id_rsa|\.key$|\.p(?:em|12|fx)$)",
        str(path.relative_to(root)),
    ):
        return None
    name = module + "/" + path.relative_to(root).as_posix()
    if len(name) <= 350 and re.fullmatch(r"[\w./ @()+\[\]-]+", name):
        return name


def edits(payload, agent, root, module, cwd):
    tool = payload.get("tool_name")
    if tool not in EDITORS[agent]:
        return {}
    data = payload["tool_input"]
    if tool == "apply_patch":
        patch = (
            data
            if isinstance(data, str)
            else data.get("command") or data.get("patch") or data.get("input", "")
        )
        names = re.findall(
            r"(?m)^\*\*\* (?:Add File|Delete File|Update File|Move to): (.+)$", patch
        )
    else:
        names = [data.get("file_path") or data.get("notebook_path")]
    paths = {}
    for name in names:
        if not name or ".." in Path(name).parts:
            continue
        path = cwd / name
        key = relative(root, module, path)
        if key:
            paths[key] = path.resolve()
        if len(paths) == 16:
            break
    return paths


def references(path, root, module, refs):
    """Bounded hints only. Never send file contents or unrecognized references."""
    if not path.exists():
        return []
    if (
        path.suffix not in (".js", ".jsx", ".ts", ".tsx", ".vue", ".php", ".mjs")
        or not path.is_file()
    ):
        return None
    with path.open("rb") as source:
        raw = source.read(262145)
    if len(raw) > 262144 or b"\0" in raw:
        return None
    text = raw.decode("utf-8", "replace")
    targets = set(
        re.findall(r"""(?:fetch|axios(?:\.\w+)?)\s*\(\s*["'](/[\w/.-]+)["']""", text)
    )
    for item in re.findall(r"(?m)^\s*use\s+App\\([\w\\]+)\s*;", text):
        targets.add(module + "/app/" + item.replace("\\", "/") + ".php")
    for item in re.findall(
        r"""(?:\bfrom\s+|\b(?:import|require)\s*\(?\s*)["'](\.[\w./-]+)["']""", text
    )[:80]:
        ref = relative(root, module, path.parent / item)
        if ref:
            matches = {
                ref + s
                for s in (
                    "",
                    ".js",
                    ".jsx",
                    ".ts",
                    ".tsx",
                    ".vue",
                    "/index.js",
                    "/index.ts",
                )
            } & refs.keys()
            if len(matches) == 1:
                targets.update(matches)
    return sorted(targets & refs.keys())[:32]


def run(agent, payload):
    name = payload["hook_event_name"]
    event = EVENTS[name]
    cwd = Path(payload["cwd"])
    if not cwd.is_absolute() or payload.get("agent_id") or payload.get("agent_type"):
        return {}
    cfg = json.loads(CONFIG.read_text())
    cwd = cwd.resolve()
    matches = [
        (Path(p), info) for p, info in cfg["roots"].items() if cwd.is_relative_to(p)
    ]
    if len(matches) != 1:
        return {}
    root, info = matches[0]
    model = payload.get("model") or "unknown"
    if not re.fullmatch(r"[\w.:/-]{1,100}", model, re.ASCII):
        model = "unknown"
    data = {"project": info["project"], "agent": agent, "model": model}
    session = payload.get("session_id")
    if not session:
        return {}
    data["session"] = hashlib.sha256((agent + ":" + session).encode()).hexdigest()
    data["event"] = event
    if event == "usage":
        usage = payload.get("token_usage")
        if (
            agent == "codex"
            and cfg.get("usage")
            and payload.get("status") == "completed"
            and usage
        ):
            request(
                cfg,
                dict(
                    data, inputs=usage["input_tokens"], outputs=usage["output_tokens"]
                ),
            )
        return {}
    data["budget"] = BUDGET[event]
    if event == "prompt":
        picked = select(payload["prompt"], request(cfg, dict(data, event="lookup")))
        if not picked:
            return {}
        data.update(picked)
    elif event in ("before", "after"):
        response = payload.get("tool_response")
        if payload.get("is_error") or (
            isinstance(response, dict)
            and (
                response.get("error")
                or response.get("is_error")
                or response.get("success") is False
                or response.get("exit_code", 0)
            )
        ):
            return {}
        paths = edits(payload, agent, root, info["module"], cwd)
        if not paths:
            return {}
        data["files"] = list(paths)
        if event == "after" and info.get("scan"):
            try:
                refs = request(cfg, dict(data, event="lookup"))["refs"]
                data["links"] = {
                    k: found
                    for k, path in paths.items()
                    if k in refs
                    and (found := references(path, root, info["module"], refs))
                    is not None
                }
            except (
                ValueError,
                OSError,
                KeyError,
                RuntimeError,
                http.client.HTTPException,
            ):
                data.pop("links", None)
    context = request(cfg, data).get("context")
    if context:
        return {
            "hookSpecificOutput": {"hookEventName": name, "additionalContext": context}
        }
    return {}


def command(agent):
    return shlex.join(["/usr/bin/python3", "-I", "-B", str(HELPER), "run", agent])


def merge(settings, agent, enabled, usage):
    hooks = settings.setdefault("hooks", {})
    if not isinstance(hooks, dict):
        raise TypeError("Invalid hooks object")
    for event, kind in EVENTS.items():
        groups = hooks.get(event, [])
        if not isinstance(groups, list):
            raise TypeError(f"Invalid {event} settings")
        for group in groups[:]:
            handlers = group["hooks"]
            owned = [
                h
                for h in handlers
                if h.get("type") == "command" and h.get("command") == command(agent)
            ]
            for handler in owned:
                handlers.remove(handler)
            if owned and not handlers:
                groups.remove(group)
        if enabled and (kind != "usage" or (agent == "codex" and usage)):
            entry = {
                "hooks": [{"type": "command", "command": command(agent), "timeout": 5}]
            }
            if kind in ("before", "after"):
                entry["matcher"] = "^(" + "|".join(EDITORS[agent]) + ")$"
            groups.append(entry)
        if groups:
            hooks[event] = groups
        else:
            hooks.pop(event, None)
    if not hooks:
        settings.pop("hooks", None)
    return settings


def atomic(path, content):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(content)
    try:
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def encode(data):
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode()


def configure(args):
    install = args.action == "install"
    if BASE.is_symlink() or CONFIG.is_symlink() or HELPER.is_symlink():
        raise ValueError("Refusing symlink in DevMemory configuration")
    cfg = json.loads(CONFIG.read_text()) if CONFIG.exists() else {"roots": {}}
    if install:
        if not re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", args.project):
            raise ValueError("Invalid project ID")
        cfg["roots"] = {
            p: i for p, i in cfg["roots"].items() if i["project"] != args.project
        }
        for value in args.root:
            mod, _, raw = value.partition("=")
            root = Path(raw).expanduser()
            if (
                not root.is_absolute()
                or not root.is_dir()
                or not re.fullmatch("[a-z0-9][a-z0-9_-]{0,63}", mod)
            ):
                raise ValueError("Expected module=/absolute/directory")
            root = root.resolve()
            if HOME.resolve().is_relative_to(root) or any(
                root.is_relative_to(p) or Path(p).is_relative_to(root)
                for p in cfg["roots"]
            ):
                raise ValueError("Home, duplicate or overlapping roots are unsafe")
            cfg["roots"][str(root)] = {
                "module": mod,
                "project": args.project,
                "scan": args.scan_links,
            }
        cfg.update(port=args.port, usage=args.codex_usage)
    targets = [BASE, HELPER, CONFIG, *SETTINGS.values()]
    for target in targets:
        if (
            not target.is_absolute()
            or target.is_symlink()
            or any(target.resolve().is_relative_to(p) for p in cfg["roots"])
        ):
            raise ValueError("Unsafe user settings path")
    updates = {}
    for agent, path in SETTINGS.items():
        if path.exists() or install:
            before = json.loads(path.read_text()) if path.exists() else {}
            after = merge(
                json.loads(json.dumps(before)), agent, install, cfg.get("usage")
            )
            if before != after:
                updates[path] = encode(after)
    if install:
        token = (
            os.environ.get("DEVMEMORY_TOKEN")
            or cfg.get("token")
            or getpass.getpass("DevMemory MCP token: ")
        )
        if not token or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError("Invalid token")
        cfg["token"] = token
        for project in {v["project"] for v in cfg["roots"].values()}:
            request(cfg, {"project": project, "event": "lookup", "agent": "codex"})[
                "terms"
            ]
        updates = {HELPER: Path(__file__).read_bytes(), CONFIG: encode(cfg), **updates}
    else:
        updates.update({CONFIG: None, HELPER: None})
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    BASE.chmod(0o700)
    originals = {p: p.read_bytes() if p.exists() else None for p in updates}
    for agent, path in SETTINGS.items():
        if originals.get(path) is not None:
            atomic(BASE / (agent + ".previous.json"), originals[path])
    changed = []
    try:
        for path, content in updates.items():
            if content is None:
                path.unlink(missing_ok=True)
            else:
                atomic(path, content)
            changed.append(path)
    except Exception:
        for path in reversed(changed):
            if originals[path] is None:
                path.unlink(missing_ok=True)
            else:
                atomic(path, originals[path])
        raise
    print(
        "Installed. Review /hooks in both agents and start a new session."
        if install
        else "User hooks removed."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    setup = sub.add_parser("install")
    setup.add_argument("--project", required=True)
    setup.add_argument("--root", action="append", required=True)
    setup.add_argument("--port", type=int, default=8765)
    setup.add_argument("--scan-links", action="store_true")
    setup.add_argument("--codex-usage", action="store_true")
    sub.add_parser("uninstall")
    sub.add_parser("doctor")
    sub.add_parser("clear")
    sub.add_parser("run").add_argument("agent", choices=list(SETTINGS))
    args = parser.parse_args()
    if args.action == "run":
        try:
            result = run(args.agent, json.loads(sys.stdin.buffer.read(4_000_000)))
        except (
            ValueError,
            TypeError,
            OSError,
            RuntimeError,
            KeyError,
            AttributeError,
            http.client.HTTPException,
        ):
            result = {}
        print(json.dumps(result))
        return
    if args.action in ("install", "uninstall"):
        configure(args)
        return
    cfg = json.loads(CONFIG.read_text())
    for project in sorted({v["project"] for v in cfg["roots"].values()}):
        request(
            cfg,
            {
                "project": project,
                "agent": "codex",
                "event": "lookup" if args.action == "doctor" else "clear",
                "session": "0" * 64,
            },
        )
        print(
            project, "OK" if args.action == "doctor" else "automatic checkpoint cleared"
        )
    if args.action == "doctor":
        if not HELPER.is_file() or CONFIG.stat().st_mode & 0o077:
            raise ValueError("Check helper and private config permissions")
        if HELPER.read_bytes() != Path(__file__).read_bytes():
            raise ValueError(
                "Installed hook differs from this version. Run install again."
            )
        for agent, path in SETTINGS.items():
            obj = json.loads(path.read_text())
            desired = merge(json.loads(json.dumps(obj)), agent, True, cfg["usage"])
            if obj != desired:
                raise ValueError(f"Check {agent} registration")
            print(agent, "registered (verify trust in /hooks)")


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        OSError,
        KeyError,
        TypeError,
        AttributeError,
        http.client.HTTPException,
    ) as exc:
        sys.exit(f"DevMemory: {exc}")
