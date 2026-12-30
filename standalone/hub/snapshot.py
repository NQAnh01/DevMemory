"""Only ordinary files. Never follow a link or read repository metadata."""
from collections import ChainMap, Counter
from collections.abc import Mapping
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import re

from app.workflow.engine import require, safe_path
from . import ruleset


def digest(data):
    if not isinstance(data, bytes):
        data = json.dumps(data, ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def visible(part):
    name = part.casefold()
    return not (
        name.startswith((".", "id_rsa", "id_ed25519", "credentials", "secrets", "secret.", "private_key"))
        or name in {"node_modules", "__pycache__", "vendor", "venv", "auth.json", "logs", "log", "passwords", "tokens.json"}
        or re.search(r"\.log(?:\.|$)", name)
        or name.endswith((".pem", ".key", ".pfx", ".p12", ".jks", ".env", ".kdbx"))
    )


def permitted(path):
    safe_path(path)
    require(all(visible(p) and p.isprintable() for p in path.split("/")),
            "Private or excluded path")


FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
LIMIT = 64 << 20


def profile(root):
    identity = digest(os.fsencode(Path(root).absolute()))
    path = Path.home() / ".devagent/projects" / identity / "profile.json"
    require(path.resolve() == path, "Unsafe profile link")
    if not path.exists():
        return path, {}
    with os.fdopen(os.open(path, FLAGS), "rb") as stream:
        st = os.fstat(stream.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1 and st.st_size <= 16384,
                "Unsafe profile")
        rules = json.loads(stream.read(16385))
    require(isinstance(rules, dict), "Expected generated directory to justification map")
    for name, reason in rules.items():
        permitted(name)
        require(name in {"public/build", "public/dist", "storage/framework/cache",
                         "storage/framework/views", "bootstrap/cache", "coverage"}
                and isinstance(reason, str) and len(reason.strip()) >= 12,
                "Only reviewed generated directories with rationale")
    return path, rules


class Sources(Mapping):
    def __init__(self, root):
        self.root = root
        self.profile, self.rules = profile(root)
        self.entries, self.sizes, self.skipped = {}, {}, Counter()

    def __iter__(self):
        return iter(self.entries)

    def __len__(self):
        return len(self.entries)

    def __contains__(self, path):
        return path in self.entries

    def copy(self):
        return ChainMap({}, self)

    def allowed(self, path):
        require(not any(path == p or path.startswith(p + "/") for p in self.rules),
                "Excluded generated path")

    def __getitem__(self, path):
        expected, mode = self.entries[path]
        require(self.sizes[path] <= LIMIT, "File exceeds materialization budget")
        fd = os.open(self.root, FLAGS | os.O_DIRECTORY)
        try:
            parts = path.split("/")
            for part in parts[:-1]:
                child = os.open(part, FLAGS | os.O_DIRECTORY, dir_fd=fd)
                os.close(fd)
                fd = child
            st = os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
            require(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "Unsafe source")
            with os.fdopen(os.open(parts[-1], FLAGS, dir_fd=fd), "rb") as stream:
                before = os.fstat(stream.fileno())
                require(os.path.samestat(st, before) and before.st_nlink == 1
                        and stat.S_IMODE(before.st_mode) == mode, "Source replaced")
                data = stream.read(self.sizes[path] + 1)
                require(os.fstat(stream.fileno()).st_ctime_ns == before.st_ctime_ns
                        and digest(data) == expected, "Source drift")
                return data, mode
        finally:
            os.close(fd)


def payload(files, paths):
    result = {}
    remaining = LIMIT
    for path in paths:
        content, mode = files[path]
        remaining -= len(content)
        require(remaining >= 0 and len(result) < 20000, "QA payload exceeds budget")
        result[path] = content, mode
    return result


def snapshot(root):
    require(os.name == "posix", "BLOCKED: descriptor isolation unavailable")
    files = Sources(root)
    files.integrity = {}
    files.project = ruleset.active(root)
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK

    def config_tree(fd,prefix):
        require(prefix.count("/") < 64, "Configuration directory too deep")
        for name in os.listdir(fd):
            if not visible(name):
                continue
            info=os.stat(name,dir_fd=fd,follow_symlinks=False)
            files.integrity[digest(os.fsencode(prefix+name))]=[info.st_ino,info.st_ctime_ns,info.st_size,info.st_mode]
            if stat.S_ISDIR(info.st_mode):
                child=os.open(name,flags | os.O_DIRECTORY,dir_fd=fd)
                try:
                    config_tree(child,prefix+name+"/")
                finally:
                    os.close(child)

    def walk(fd, prefix):
        require(prefix.count("/") < 64, "Directory too deep")
        for part in sorted(os.listdir(fd)):
            if part.startswith(".") and part not in (".git",".env",".ssh",".aws",".devagent",".venv",".cache") and not part.startswith(".env."):
                info = os.stat(part, dir_fd=fd, follow_symlinks=False)
                key = digest(os.fsencode(prefix+part))
                files.integrity[key] = [info.st_ino,info.st_ctime_ns,info.st_size,info.st_mode]
                if part == ".github" and stat.S_ISDIR(info.st_mode):
                    child = os.open(part,flags | os.O_DIRECTORY,dir_fd=fd)
                    try:
                        config_tree(child,prefix+part+"/")
                    finally:
                        os.close(child)
            if not visible(part):
                files.skipped["private/runtime"] += 1
                continue
            path = prefix + part
            try:
                permitted(path)
            except ValueError as error:
                raise ValueError(f"Unsafe snapshot path {path!r}: {error}. Review manually; no automatic exclusion") from None
            info = os.stat(part, dir_fd=fd, follow_symlinks=False)
            folder = stat.S_ISDIR(info.st_mode)
            require(folder or (stat.S_ISREG(info.st_mode) and info.st_nlink == 1),
                    f"Unsafe link or special file: {path}")
            if path in files.rules:
                require(folder, "Expected generated directory")
                files.skipped[path] += 1
                continue
            child = os.open(part, flags | (os.O_DIRECTORY if folder else 0), dir_fd=fd)
            try:
                before = os.fstat(child)
                require(os.path.samestat(before, info), "Concurrent file replacement")
                if folder:
                    walk(child, path + "/")
                    continue
                require(before.st_nlink == 1 and stat.S_ISREG(before.st_mode), "Unsafe file")
                with os.fdopen(child, "rb", closefd=False) as stream:
                    sha = (digest(stream.read(before.st_size + 1)) if before.st_size <= 65536
                           else hashlib.file_digest(stream, "sha256").hexdigest())
                require(os.fstat(child).st_ctime_ns == before.st_ctime_ns, "File drift")
                files.sizes[path] = before.st_size
                files.entries[path] = [sha, stat.S_IMODE(before.st_mode)]
            finally:
                os.close(child)

    fd = os.open(root, flags | os.O_DIRECTORY)
    try:
        walk(fd, "")
    finally:
        os.close(fd)
    manifest = dict(files.entries)
    if files.rules:
        manifest[".devagent-profile"] = [digest(files.rules), 0]
    return manifest, files


def guard_behavior(path, prior, replacement):
    if not prior:
        return
    # Conservative structural tripwire. Semantic equivalence still requires tests.
    def spacing(line):
        return [(m.group(), line[m.start()-1:m.start()] if m.start() else "",
                 line[m.end():m.end()+1]) for m in re.finditer(r"\s+", line)]
    def layout(line):
        return [(space, re.sub(r"\w", "_", a), re.sub(r"\w", "_", b))
                for space, a, b in spacing(line)]
    def arguments(text):
        return re.findall(r"[\w$.>:-]+\s*\([^()\n]*\)", text)
    require(arguments(prior) == arguments(replacement), "Call arguments require review")
    flags = r"\b(?:true|false|null|none)\b"
    require(re.findall(flags, prior, re.I) == re.findall(flags, replacement, re.I),
            "Flag or null change requires review")
    control = r"\b(?:return|throw|raise|break|continue|yield|exit|die|goto|if|elif|else|unless|while|for|foreach|switch|case|catch|finally|await|and|or)\b|&&|\|\||\?|;|[{}]"
    calls = r"[\w$.>:-]+\s*(?=\()"
    def shape(text):
        return (re.findall(control, text), re.findall(calls, text),
                [s.strip() for s in text.splitlines() if re.search(
                    r"\b(?:if|elif|while|for|foreach|switch|case|catch|unless)\b|&&|\|\||\?", s)])
    require(shape(prior) == shape(replacement), "Control flow or call change needs separate review")
    old, new = prior.splitlines(), replacement.splitlines()
    for a, b in zip(old, new):
        if a != b and a.strip() and b.strip():
            require(layout(a) == layout(b),
                    "Mixed formatting edit requires review")
    if path.endswith(".py"):
        import textwrap
        def structure(text):
            try:
                tree = ast.parse(textwrap.dedent(text))
            except SyntaxError:
                return None
            return [(type(n).__name__, ast.dump(n.func) if isinstance(n, ast.Call) else "")
                    for n in ast.walk(tree) if isinstance(n, (ast.stmt, ast.Call))]
        require(structure(prior) == structure(replacement), "Control structure change")


def candidate(files, regions, changes, edits=None):
    """Only construct approved replacements. Never apply them on the host."""
    require(isinstance(changes, dict) and changes and changes.keys() <= regions.keys(),
            "Outside approved scope")
    result = files.copy()
    for path, value in changes.items():
        permitted(path)
        if isinstance(files, Sources):
            files.allowed(path)
        require(isinstance(value, str) and "\x00" not in value, "Text only")
        start, end = regions[path]
        original, mode = files.get(path, (b"", 0o644))
        lines = original.decode().splitlines(True)
        left, right = "".join(lines[:start-1]), "".join(lines[end:])
        require(value.startswith(left) and value.endswith(right)
                and len(value) >= len(left) + len(right), "Outside approved region")
        replacement = value[len(left):len(value)-len(right)]
        prior = "".join(lines[start-1:end])
        require(not right or replacement.endswith("\n"), "Outside approved region boundary")
        if prior and right:
            require(not replacement.rstrip().endswith("\\"), "Line continuation outside region")
        if prior and right and path.endswith((".js", ".ts", ".jsx", ".tsx", ".vue", ".php", ".css", ".html")):
            for left_mark, right_mark in (("/*", "*/"), ("<!--", "-->"), ("{", "}"),
                                          ("(", ")"), ("[", "]")):
                require(prior.count(left_mark) - prior.count(right_mark) ==
                        replacement.count(left_mark) - replacement.count(right_mark),
                        "Unbalanced region delimiter")
            for quote in ("'", '"', "`"):
                require(prior.count(quote) % 2 == replacement.count(quote) % 2,
                        "Unbalanced region quotes")
        if path.endswith(".py"):
            check_python(original.decode(), value, start, end, replacement.count("\n"))

        require(replacement.strip() and prior.split() != replacement.split()
                and "".join(prior.split()) != "".join(replacement.split()),
                "Empty or format-only edit")
        eol = "\r\n" if "\r\n" in original.decode() else "\n"
        require("\r" not in value.replace(eol, "") and "\n" not in value.replace(eol, "")
                and (not original or value.endswith("\n") == original.endswith(b"\n")),
                "Line endings changed")
        if prior:
            from difflib import SequenceMatcher
            old, new = prior.splitlines(), replacement.splitlines()
            require([i for i, line in enumerate(old) if not line.strip()] ==
                    [i for i, line in enumerate(new) if not line.strip()],
                    "Unrelated blank-line formatting edit")
            for op, a, b, c, d in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
                if op == "insert":
                    require(all(line.strip() for line in new[c:d]), "Blank formatting edit")
                if op == "delete":
                    require(all(line.strip() for line in old[a:b]), "Blank formatting edit")
                if op == "replace":
                    for x, y in zip(old[a:b], new[c:d]):
                        if path.endswith((".py",".php",".js",".ts",".jsx",".tsx",".vue")):
                            pattern=r"\w+|[^\w\s]"
                            old_shape,new_shape=(re.sub(r"\w+","_",line) for line in (x,y))
                            if re.findall(pattern,old_shape)==re.findall(pattern,new_shape):
                                require(old_shape==new_shape,"R11 mixed formatting requires a minimal edit")
                        require(x == y or "".join(x.split()) != "".join(y.split()),
                                "Unrelated formatting edit")
        if prior and right:
            for name in re.findall(r"(?m)^\s*(?:let |const |var )?(\$?\w+)\s*=(?!=)", prior):
                if re.search(r"(?<!\w)" + re.escape(name) + r"\b", right):
                    pattern = r"(?m)^\s*(?:let |const |var )?" + re.escape(name) + r"\s*=(?!=).*"
                    require(re.findall(pattern, prior) == re.findall(pattern, replacement),
                            "Assignment feeds a protected legacy statement")
        exact = (edits or {}).get(path, {}).get(str(start))
        if exact is None:
            if prior:
                changed=[x for x in SequenceMatcher(None,old,new,autojunk=False).get_opcodes() if x[0]!="equal"]
                require(len(changed)==1 and max(changed[0][2]-changed[0][1],changed[0][4]-changed[0][3])<=1,
                        "R09 R10 split distinct edits into separate regions or approve exact replacements")
                if path.endswith((".php",".js",".ts",".jsx",".tsx",".vue")):
                    _,a,b,c,d=changed[0]
                    require(not any(line.count(";")>1 for line in old[a:b]+new[c:d]),
                            "R27 bind multiple statements to an exact replacement")
            guard_behavior(path, prior, replacement)
        else:
            require(exact == replacement, "Different from approved replacement")
        result[path] = value.encode(), mode
    return result

def check_python(before, after, start, end, added):
    """Keep the enclosing structure of every statement outside the edit."""
    def protected(text, last):
        result = []
        def walk(node, ancestors):
            if isinstance(node, ast.stmt):
                if node.end_lineno < start or node.lineno > last:
                    result.append((ancestors, ast.dump(node)))
                    return
                if node.lineno < start or node.end_lineno > last:
                    # Include control expressions and signatures of enclosing scopes.
                    header = [(name, ast.dump(value)) for name, value in ast.iter_fields(node)
                              if isinstance(value, ast.AST)]
                    ancestors += ((type(node).__name__, getattr(node, "name", ""), header),)
            for field, children in ast.iter_fields(node):
                if isinstance(children, list):
                    for child in children:
                        if isinstance(child, ast.AST):
                            walk(child, ancestors + (field,))
                elif isinstance(children, ast.AST):
                    walk(children, ancestors + (field,))
        try:
            walk(ast.parse(text), ())
        except (SyntaxError, RecursionError) as exc:
            raise ValueError("Cannot verify Python region") from exc
        return result
    if before and end < len(before.splitlines()):
        require(protected(before, end) == protected(after, start+added-1),
                "Python structure changed outside region")
    else:
        require(protected(before, end) == protected(after, len(after.splitlines())),
                "Python structure changed outside region")
