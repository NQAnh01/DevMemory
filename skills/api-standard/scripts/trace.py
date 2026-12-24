#!/usr/bin/env python3
"""Find definitions and callers in Laravel and Vue projects. Read-only. Requires Python 3.8+ and uses only the standard library."""

import argparse
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

SKIP = {
    ".git", "vendor", "node_modules", "storage", "public", "dist", "build",
    ".scratch", ".agents", ".claude", "coverage", ".idea", ".vscode",
}
EXTENSIONS = (".php", ".vue", ".js", ".ts", ".jsx", ".tsx")
LAYERS = [
    ("Route", r"(^|/)routes/"),
    ("Tests", r"(^|/)tests?/|\.(spec|test)\.[jt]sx?$"),
    ("Migrations and seeders", r"(^|/)database/"),
    ("Controller", r"/Controllers/"),
    ("Request validation", r"/Requests/"),
    ("Middleware and authorization", r"/(Middleware|Policies)/"),
    ("Response data", r"/(Resources|Transformers)/[^.]*\.php$"),
    ("Services and repositories", r"/(Services?|Repositor(y|ies)|Actions)/"),
    ("Job, Event, Command", r"/(Jobs|Events|Listeners|Observers|Console|Notifications|Mail)/"),
    ("Blade", r"\.blade\.php$"),
    ("Vue and JavaScript", r"\.(vue|jsx?|tsx?)$"),
    ("Model", r"/Models?/|(^|/)app/[^/]+\.php$"),
    ("Other PHP", r"\.php$"),
]
FUNCTION = re.compile(r"\bfunction\s+&?(\w+)\s*\(")


def files(root):
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP)
        for name in sorted(names):
            path = Path(folder) / name
            if (
                name.endswith(EXTENSIONS)
                and not name.endswith(".min.js")
                and not path.is_symlink()
                and path.stat().st_size < 1_000_000
            ):
                yield path


def layer(path):
    return next(name for name, pattern in LAYERS if re.search(pattern, path))


def snake(name):
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def singular(word):
    if word.endswith("ies"):
        return word[:-3] + "y"
    return re.sub(r"(?<=ss|sh|ch|.x)es$|(?<!s)s$", "", word)


def matcher(term):
    """Return (kind, check). Given a line, file contents, and path, check returns the match confidence."""
    pair = re.fullmatch(r"(?:[\w\\]*\\)?(\w+)(?:::|@|->)(\w+)", term)
    if pair:
        cls, method = pair.groups()
        names = {method}
        if method.startswith("scope") and method[5:6].isupper():
            names.add(method[5].lower() + method[6:])
        attribute = re.fullmatch(r"[gs]et([A-Z]\w*)Attribute", method)
        choice = "|".join(map(re.escape, names))
        call = re.compile(r"(?:->|::|@)(?:%s)\b" % choice)
        quoted = re.compile(r"['\"](?:%s)['\"]" % choice)
        prop = re.compile(r"->%s\b" % re.escape(snake(attribute[1]))) if attribute else None
        cls_word = re.compile(r"\b%s\b" % re.escape(cls))
        instance = re.compile(r"\b%s\b" % re.escape(cls), re.I)

        def check(line, text, path):
            if Path(path).stem == cls and re.search(r"function\s+&?%s\s*\(" % re.escape(method), line):
                return "definition"
            if layer(path) == "Route":
                if cls_word.search(line):
                    if call.search(line) or quoted.search(line):
                        return "confirmed"
                    return "needs verification" if re.search(r"resources?\(|controller\(", line, re.I) else None
                other = re.search(r"\w+Controller\b", line)
                return "likely" if quoted.search(line) and not other and cls_word.search(text) else None
            if quoted.search(line) and cls_word.search(line):
                return "confirmed"
            if call.search(line) or (prop and prop.search(line)):
                own = Path(path).stem == cls and re.search(r"(\$this->|self::|static::)", line)
                return "confirmed" if own or cls_word.search(line) else (
                    "likely" if instance.search(text) else "needs verification"
                )
            return None

        return f"method {cls}::{method}", check

    if "/" in term and "\\" not in term:
        parts = [p for p in term.split("?")[0].strip("/").split("/") if p]
        if len(parts) > 1 and parts[0] == "api":
            parts = parts[1:]
        if not parts:
            sys.exit("The API path is empty.")
        gap = r"(?:\{[^}/]+\}|\$\{[^}]+\}|:\w+|['\"]\s*[+.]\s*[^'\"]+?\s*[+.]\s*['\"]|[^/'\"`\s]+)"
        dynamic = re.compile(r"^(\{.*\}|\$\{.*\}|:\w+|\d+)$")
        body = "/".join(gap if dynamic.match(p) else re.escape(p) for p in parts)
        full = re.compile(r"(?<![\w-])%s(?![\w-])" % body)
        static = [p for p in parts if not dynamic.match(p)]
        last = re.compile(r"['\"/]%s(?![\w-])" % re.escape(static[-1])) if static else None

        def check(line, text, path):
            if full.search(line):
                return "confirmed"
            if layer(path) == "Route" and last and last.search(line):
                return "needs verification"
            return None

        return f"API path {term}", check

    word = term.split("\\")[-1]
    if not re.fullmatch(r"[\w-]+", word):
        sys.exit("Enter Class::method, /api/path, or a name.")
    exact = re.compile(r"(?<![\w-])%s(?![\w-])" % re.escape(word))
    model = None
    if re.fullmatch(r"[a-z]+(_[a-z]+)*", word) and singular(word) != word:
        name = "".join(p.capitalize() for p in singular(word).split("_"))
        model = re.compile(r"\b%s\b" % name)

    def check(line, text, path):
        if re.search(r"\b(class|interface|trait|enum|function)\s+&?%s\b" % re.escape(word), line):
            return "definition"
        if exact.search(line):
            return "confirmed"
        if model and model.search(line) and not line.lstrip().startswith("use "):
            return "needs verification"
        return None

    return f"name {word}", check


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("term", help="StockController::receive, /api/stock/{id}, stock_items or a name")
    parser.add_argument("--root", action="append", help="Directory to search. Repeat for each repository.")
    parser.add_argument("--limit", type=int, default=150)
    args = parser.parse_args()
    kind, check = matcher(args.term)
    found, scanned = defaultdict(list), 0
    for base in args.root or ["."]:
        root = Path(base).resolve()
        if not root.is_dir():
            sys.exit(f"Directory not found: {base}")
        for path in files(root):
            scanned += 1
            text = path.read_text(encoding="utf-8", errors="replace")
            relative = path.relative_to(root).as_posix()
            inside = ""
            for number, line in enumerate(text.splitlines(), 1):
                here = FUNCTION.search(line)
                if here:
                    inside = here[1]
                level = check(line, text, "/" + relative)
                if level:
                    found[layer("/" + relative)].append(
                        (root.name, relative, number, level, inside if not here else "", line.strip()[:160])
                    )
    total = sum(map(len, found.values()))
    print(f"# Results for {kind}\nFiles scanned: {scanned}. Matches found: {total}.")
    shown = 0
    for name, _ in LAYERS:
        rows = found.get(name, [])
        if not rows or shown >= args.limit:
            continue
        print(f"\n## {name} ({len(rows)})")
        for repo, path, number, level, inside, line in rows[: args.limit - shown]:
            scope = f", in {inside}()" if inside else ""
            print(f"- {repo}/{path}:{number} [{level}{scope}]\n  {line}")
            shown += 1
    if shown < total:
        print(f"\nAdditional matches: {total - shown}. Narrow the search or increase --limit.")
    if not total:
        print("No matches. Try a shorter name and check that --root includes all relevant repositories.")


if __name__ == "__main__":
    main()
