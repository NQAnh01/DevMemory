#!/usr/bin/env python3
"""Cài rules và skills của AI Hub cho Claude Code, Codex và Antigravity trên máy này. Python 3.8+."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HUB = Path(__file__).resolve().parent.parent
HOME = Path.home()
STATE = HOME / ".config" / "ai-hub"
MANIFEST = STATE / "manifest.json"
START = "<!-- AI-HUB:BAT-DAU. Phần này do ai_hub.py quản lý, đừng sửa tay. -->"
END = "<!-- AI-HUB:KET-THUC -->"
CLAUDE = Path(os.getenv("CLAUDE_CONFIG_DIR") or HOME / ".claude")
CODEX = Path(os.getenv("CODEX_HOME") or HOME / ".codex")
GEMINI = HOME / ".gemini"
SHARED = HOME / ".agents" / "skills"
CLAUDE_SKILLS = CLAUDE / "skills"
AGENTS = {
    "claude": {"rules_dir": CLAUDE / "rules" / "ai-hub", "skills": [CLAUDE_SKILLS]},
    "codex": {"rules_file": CODEX / "AGENTS.md", "skills": [SHARED]},
    "antigravity": {
        "rules_file": GEMINI / "GEMINI.md",
        "skills": [SHARED, GEMINI / "config" / "skills"],
    },
}


LOCAL = HOME / ".devagent"
BUNDLE = HUB / "standalone"
DEFAULT_AGENTS = list(AGENTS)
# Server-mode $dev skills (with references/) that Standalone must not overwrite.
SERVER_DEV = (SHARED / "dev", CLAUDE_SKILLS / "dev")
AGENTS["standalone"] = {"skills": [LOCAL / "skills"]}


def standalone_runtime(command):
    python = LOCAL / "venv" / "bin" / "python"
    if command == "install":
        if sys.version_info < (3, 11) or os.name != "posix":
            sys.exit("Standalone requires Python 3.11+ on Linux/macOS")
        LOCAL.mkdir(mode=0o700, parents=True, exist_ok=True)
        uv = shutil.which("uv")
        if not python.exists():
            create = [uv, "venv", "--python", sys.executable] if uv else [sys.executable, "-m", "venv"]
            subprocess.run([*create, str(LOCAL / "venv")], check=True)
        pip = [uv, "pip", "install", "--python", str(python)] if uv else [str(python), "-m", "pip", "install"]
        subprocess.run([*pip, "-r", str(BUNDLE / "requirements.txt")], check=True)
    if not python.exists():
        sys.exit("Missing Standalone runtime")
    subprocess.run([str(python), "-I", "-c", "import yaml,pydantic,tiktoken; tiktoken.get_encoding('cl100k_base_offline')"], check=True)


def digest(path):
    total = hashlib.sha256()
    for item in [path] if path.is_file() else sorted(path.rglob("*")):
        if item.is_file() and "__pycache__" not in item.parts:
            total.update(item.relative_to(path.parent).as_posix().encode())
            total.update(item.read_bytes())
    return total.hexdigest()


def load():
    try:
        return json.loads(MANIFEST.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        sys.exit(f"Tệp {MANIFEST} bị hỏng. Kiểm tra trước khi chạy lại.")


def save(manifest):
    STATE.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")


def rules():
    return sorted((HUB / "rules").glob("*.md"))


def block():
    body = "\n\n".join(p.read_text(encoding="utf-8").strip() for p in rules())
    return f"{START}\n\n{body}\n\n{END}"


def split(text, path):
    """Tách phần của người dùng khỏi phần do script quản lý."""
    if text.count(START) != text.count(END) or text.count(START) > 1:
        sys.exit(f"Dấu đánh dấu AI-HUB trong {path} bị thiếu hoặc lặp. Sửa tay rồi chạy lại.")
    if START not in text:
        return text, None, ""
    before, rest = text.split(START, 1)
    inside, after = rest.split(END, 1)
    return before, START + inside + END, after


def write_block(path, new):
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    before, old, after = split(text, path)
    if old == new or (old is None and not new):
        return False
    if path.exists():
        backup = STATE / "backup"
        backup.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        shutil.copy2(path, backup / f"{path.parent.name.strip('.')}-{path.name}-{stamp}")
    parts = [before.strip(), new, after.strip()]
    result = "\n\n".join(p for p in parts if p)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result + "\n" if result else "", encoding="utf-8")
    return True


def remove(path):
    shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink()


def items(agent):
    target = AGENTS[agent]
    if agent == "standalone":
        for folder in (GEMINI / "antigravity" / "global_workflows", GEMINI / "config" / "workflows"):
            yield BUNDLE / "dev.md", folder / "dev.md"
            for alias in sorted((BUNDLE / "aliases").glob("dev-*.md")):
                yield alias, folder / alias.name
        for skill in sorted((BUNDLE / "codex").glob("*/SKILL.md")):
            yield skill.parent, SHARED / skill.parent.name
        # Claude Code (CLI and VS Code extension) reads skills only from its config dir.
        # The reinstaller only writes inside HOME, so a config dir elsewhere is skipped.
        if HOME in CLAUDE_SKILLS.parents:
            for skill in sorted((BUNDLE / "claude").glob("*/SKILL.md")):
                yield skill.parent, CLAUDE_SKILLS / skill.parent.name
        for source in sorted((HUB / "rules" / "projects").glob("*.yaml")):
            yield source, LOCAL / "rules" / source.name
        yield BUNDLE / "devagent", LOCAL / "bin" / "devagent"
        yield BUNDLE / "run.py", LOCAL / "runtime" / "run.py"
        yield BUNDLE / "hub", LOCAL / "runtime" / "hub"
        for name in ("__init__.py", "safety.py", "tokens.py", "workflow/__init__.py", "workflow/engine.py", "workflow/flows.yaml"):
            yield HUB / "app" / name, LOCAL / "runtime" / "app" / name
    if "rules_dir" in target:
        for source in rules():
            yield source, target["rules_dir"] / source.name
    for source in sorted((HUB / "skills").iterdir()):
        if (source / "SKILL.md").is_file():
            for folder in target["skills"]:
                yield source, folder / source.name


def unsafe_skill(target):
    return target.parent in (SHARED, CLAUDE_SKILLS) and (
        target.parent.resolve() != target.parent or target.is_symlink()
        or any(p.is_symlink() for p in target.rglob("*"))
    )


def install(agents):
    manifest, skipped, changed = load(), [], 0
    wanted = {str(d): s for a in agents for s, d in items(a)}
    others = {str(d) for a in AGENTS if a not in agents for _, d in items(a)}
    for name, source in wanted.items():
        target = Path(name)
        if unsafe_skill(target):
            skipped.append(name)
            continue
        if target.exists() or target.is_symlink():
            current = None if target.is_symlink() else digest(target)
            if current == digest(source):
                manifest[name] = current
                continue
            # The server and Standalone share the explicit $dev trigger.
            if target in SERVER_DEV and (
                    (target / "references").is_dir() != (source / "references").is_dir()):
                skipped.append(name)
                continue
            if manifest.get(name) != current or current is None:
                skipped.append(name)
                continue
            remove(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(source, target)
        manifest[name] = digest(target)
        changed += 1
    sources = {p.name for p in rules()} | {p.name for p in (HUB / "skills").iterdir()}
    for name in [n for n in manifest if n not in wanted and n not in others]:
        target = Path(name)
        if target.name not in sources and target.exists() and digest(target) == manifest[name]:
            remove(target)
            changed += 1
            del manifest[name]
        elif not target.exists():
            del manifest[name]
    save(manifest)
    for agent in agents:
        path = AGENTS[agent].get("rules_file")
        if path and write_block(path, block()):
            changed += 1
    print(f"Đã cập nhật {changed} mục cho: {', '.join(agents)}.")
    override = CODEX / "AGENTS.override.md"
    if "codex" in agents and override.exists() and override.read_text(encoding="utf-8").strip():
        print(f"Lưu ý: Codex đang ưu tiên {override} nên sẽ bỏ qua rules trong AGENTS.md.")
    if skipped:
        print("\nGiữ nguyên các mục sau vì bạn đã có sẵn hoặc đã tự sửa:")
        print("\n".join(f"- {s}" for s in skipped))
        print("Đổi tên hoặc xóa chúng rồi chạy lại nếu muốn dùng bản của AI Hub.")
    print("\nMở phiên mới trong từng công cụ để áp dụng.")
    return bool(skipped)


def status(agents):
    problem = False
    for agent in agents:
        pairs = list(items(agent))
        bad = [d for s, d in pairs if unsafe_skill(d) or not d.exists() or digest(d) != digest(s)]
        path = AGENTS[agent].get("rules_file")
        if path:
            text = path.read_text(encoding="utf-8") if path.exists() else ""
            if split(text, path)[1] != block():
                bad.append(path)
        print(f"{agent}: " + ("đã đủ và mới nhất" if not bad else "chưa khớp"))
        for item in bad:
            print(f"  - {item}")
        problem |= bool(bad)
    if problem:
        print("\nChạy lệnh install để cập nhật.")
    return problem


def uninstall(standalone_only=False):
    manifest, kept = load(), []
    managed = {str(d) for _, d in items("standalone")}
    for name, known in list(manifest.items()):
        target = Path(name)
        if unsafe_skill(target) or (standalone_only and (
                name not in managed or (target in SERVER_DEV and (target / "references").is_dir()))):
            continue
        del manifest[name]
        if target.exists() and not target.is_symlink() and digest(target) == known:
            remove(target)
        elif target.exists():
            kept.append(name)
    if standalone_only:
        save(manifest)
        print("Đã gỡ Standalone. Giữ lại dữ liệu, môi trường Python và file tự sửa.")
        return
    for agent in AGENTS.values():
        if agent.get("rules_file") and agent["rules_file"].exists():
            write_block(agent["rules_file"], "")
    MANIFEST.unlink(missing_ok=True)
    print("Đã gỡ AI Hub. Nội dung bạn tự viết được giữ nguyên.")
    if kept:
        print("Không xóa các mục bạn đã sửa:\n" + "\n".join(f"- {k}" for k in kept))


def playwright(command):
    """Keep the locked browser runtime separate from all managed skill copies."""
    skill = HUB / "skills" / "playwright-skill"
    node = shutil.which("node")
    version_check = "process.exit(Number(process.versions.node.split('.')[0]) < 20 ? 1 : 0)"
    if not node or subprocess.run([node, "-e", version_check]).returncode:
        sys.exit("Playwright requires Node.js 20 or later.")
    lock = json.loads((skill / "package-lock.json").read_text(encoding="utf-8"))
    version = lock["packages"]["node_modules/playwright"]["version"]
    runtime = HOME / ".cache" / "ai-hub" / "playwright" / version
    if command == "install":
        npm = shutil.which("npm")
        if not npm:
            sys.exit("Install npm to set up Playwright.")
        runtime.mkdir(mode=0o700, parents=True, exist_ok=True)
        cli = runtime / "node_modules" / "playwright" / "cli.js"
        manifests = ("package.json", "package-lock.json")
        if not cli.is_file() or any(
            not (runtime / name).is_file() or (runtime / name).read_bytes() != (skill / name).read_bytes()
            for name in manifests
        ):
            for name in manifests:
                shutil.copy2(skill / name, runtime / name)
            subprocess.run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=runtime, check=True)
        if not os.environ.get("PW_EXECUTABLE_PATH"):
            subprocess.run([node, str(cli), "install", "chromium"], cwd=runtime, check=True)
    subprocess.run([node, str(skill / "run.js"), "--check"], cwd=skill, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["install", "status", "uninstall"])
    parser.add_argument("--agent", nargs="+", choices=list(AGENTS), default=DEFAULT_AGENTS)
    parser.add_argument(
        "--with-playwright",
        action="store_true",
        help="Install or check the shared Playwright and Chromium runtime.",
    )
    args = parser.parse_args()
    if "standalone" in args.agent and len(args.agent) != 1:
        parser.error("Manage standalone separately")
    if args.with_playwright and args.command == "uninstall":
        parser.error("--with-playwright supports install and status only")
    if args.command == "uninstall":
        uninstall(args.agent == ["standalone"])
        return
    if "standalone" in args.agent:
        standalone_runtime(args.command)
    problem = (install if args.command == "install" else status)(args.agent)
    if "standalone" in args.agent and not problem:
        subprocess.run([str(LOCAL / "bin" / "devagent"), "--help"], check=True, stdout=subprocess.DEVNULL)
    if args.with_playwright:
        try:
            playwright(args.command)
        except (OSError, subprocess.CalledProcessError) as exc:
            sys.exit(f"Playwright setup or check failed. {exc}")
    sys.exit(int(problem))


if __name__ == "__main__":
    main()
