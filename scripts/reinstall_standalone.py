#!/usr/bin/env python3
"""Backup managed AI Hub files, retire legacy integrations and reinstall Standalone."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import ai_hub as hub

BACKUPS = hub.STATE / "backups"
VENV = hub.LOCAL / "venv"
# ai_hub.digest fingerprints for unmodified Standalone releases with a lost manifest.
# Generated from the original Standalone releases through 17afb2c.
OLD_RELEASES = {
    "dev-status.md": [
        "8e683d0df31669738022c57aeb534fa3e1ea605939f6fdf89be9f547c539ff7d"
    ],
    "devagent": ["26a49e16f1c570aaf669a3098628e4c2e3c6d7f8118a40e5c71c7cd716c1d93b"],
    "dev": [
        "39f0f56fda0ac37ffb467a227e274b86fa8c7176b6d4c965305475e4ac82f25b",
        "b6892003be13fc67ff8b7b0f65da221a89f45d85fe59ce11a15aac0a4cec5966",
        "4a4259552a1b7f12b5c9cc53f3e781ad800228ab91ba62e22e6976d8fd7bcd38",
        "a9c9f02de915ede652349c7a7b8661eb673a4633b5d359df68da7fa779fa1512",
    ],
    "run.py": [
        "1905d9a56e89694478fc99c2f2a661766639e38092d58749bb9df5bb3bf6e0fd",
        "dabe2009902be005c23f7dd358156264529e071ddeda6e01051b0bba49749956",
        "28b1957ff5da667a07a0b3375c16e6dc62c61e7ab027f9388db992c9607c2d4b",
        "11547c2cbd63c22a377ec380cfc86adc7310cd3a2deeb6096352abec511468fe",
    ],
    "dev.md": [
        "a074722cd1344c76873cc1fabb230dea240510332eed8e03e2e0ce2440e2c895",
        "fbce07515733536ee0596f68c1815294e526f7842c1d11257bc4013f8b1ca59e",
        "5d7efdb20873a71c9d5ab8492da474a88755170526f8a5be674a4bf920210ee4",
        "a4bc58e8bfdcab111f37b489ad98a7a9a137bd58b4db0cba2244762606ca08d7",
    ],
    "hub": [
        "1edc6f6194dbb4d123e79fc93e92f24433cb0a36e0ff643868237230655b02aa",
        "b29c4806b316218249c23c0727449e5ec8685618a527979203c8211323ff40b5",
    ],
}


RETIRED = {
    "dev-analyze.md": "278e9a87eebe6db8a88c3ecbbdebefd918c938101ecd09ef3a28e67138ac5b0c",
    "dev-audit.md": "1bb384425b03ca95547c24e0d9c76e59fca328646578005fb52fdcb7ff3be5de",
    "dev-auto.md": "db8459c00aa980f0f3fd2cd5839d8c99704e28152b7f030ad7d734e38a091516",
    "dev-dashboard.md": "c48c3e08345609657cf89d44352435ed82e657020eaea55fba951b46bc489fc2",
    "dev-discover.md": "3742baf308c1c67806b1676acd61a9f531101530c3967288bb63e1edf8f3c9cc",
    "dev-fix.md": "d0c62d442c4f8b7c109beb4fa612852fe0d3ff8719ee61ed3fc70f8e716b7ee8",
    "dev-guided.md": "4ac58ae0d44c950e470c188b84870ba0cc92fc54ac38e915019d2849af20c492",
    "dev-help.md": "1295279fd2ade24d095161fcc09f334417bde8d08837c2269e09c0411675960c",
    "dev-history.md": "60165b855bede9509712a5df9e8b29b7b98c0a5f871300935d5f99936a50a2a5",
    "dev-hub.md": "149188c2618fd6970977865e12895266bb00f4de8e59d1ae87c8195782f46067",
    "dev-impact.md": "c7609f0073b24f79b869564cbb41f8230b5af78f71ddb40853cc6d864f68fdc4",
    "dev-pause.md": "2bd0c2d55a3ce75ea650d9aacc3e107dbb3cf20dcba6d222838c18ef2a0a8fa4",
    "dev-quick.md": "ed3b2868e8007261cb82d33adbe4dcac2c81cfac8312b46d8ef843221e8bb272",
    "dev-refactor.md": "5abb4b7e19629a0f609bc8a103bde1efcac7bcc88afb75ff86490e55af2959cf",
    "dev-resume.md": "232691a2800caf2d9ac70b41f87ad52aa376ee0d0fdd9976d25b64845e1e1841",
    "dev-sandbox.md": "8ebd2e85fae5d683800e97505fd66b619c3c6abb63c90e2b5a37c93fbec372e6",
    "dev-stop.md": "9d16689b2bdfdf44d2a4c53f109c11a31c3f930465b302b553ac5ec18a5ad1b6",
    "dev-test.md": "83aaee8d9742cf2d882b266f4596e452984148f0dadf99ecc244110ffa6ba590",
    "dev-usage.md": "94efe1d4a85bfd1f24a22ccea0c216c0e2dfa4158a16d65d73c2cbb857c42163",
    "dev-verify.md": "302227e10d58d962e25cd01723fe7d4a561bb891c6e14944f3e697994028614a",
}


def check_path(path):
    if not path.is_relative_to(hub.HOME) or path.resolve() != path:
        raise ValueError(f"Đường dẫn ngoài HOME hoặc có liên kết tượng trưng: {path}")
    if path.exists() and not (path.is_dir() or path.is_file()):
        raise ValueError(f"Không phải file hoặc thư mục thông thường: {path}")


def matches(path, source, manifest):
    if path.is_dir() and any(p.is_symlink() for p in path.rglob("*")):
        return False
    actual = hub.digest(path)
    if actual in (manifest.get(str(path)), hub.digest(source)):
        return True
    return actual in OLD_RELEASES.get(path.name, ())


def plan():
    for path in (hub.MANIFEST, BACKUPS, VENV):
        check_path(path)
    if VENV.exists() and not (VENV / "pyvenv.cfg").is_file():
        raise ValueError(f"Không nhận diện được venv: {VENV}")
    if Path(sys.executable).is_relative_to(VENV):
        raise ValueError("Dùng Python 3.12 ngoài ~/.devagent/venv.")
    agents = list(hub.DEFAULT_AGENTS)
    for agent, path in (("claude", hub.CLAUDE), ("codex", hub.CODEX)):
        if path != hub.HOME / ("." + agent):
            print(f"Giữ cấu hình tùy chỉnh: {path}")
            agents.remove(agent)
    manifest = hub.load()
    standalone = {dst: src for src, dst in hub.items("standalone")}
    if hub.HOME not in hub.CLAUDE_SKILLS.parents:
        print(f"Bỏ qua skill Claude Code vì cấu hình nằm ngoài HOME: {hub.CLAUDE}")
    legacy = {dst: src for agent in agents for src, dst in hub.items(agent)}
    if (set(standalone) & set(legacy)) - set(hub.SERVER_DEV):
        raise ValueError("Trùng đường dẫn cấu hình.")
    changes = {}
    for dst, src in legacy.items():
        if not dst.exists() and not dst.is_symlink():
            continue
        check_path(dst)
        if matches(dst, src, manifest):
            if dst in standalone:
                continue
            changes[dst] = None
            manifest.pop(str(dst), None)
        else:
            print(f"Giữ nguyên mục tùy chỉnh: {dst}")
    for agent in agents:
        path = hub.AGENTS[agent].get("rules_file")
        if path and path.is_file():
            check_path(path)
            text = path.read_bytes().decode("utf-8")
            before, block, after = hub.split(text, path)
            if block:
                changes[path] = (before + after).encode("utf-8")
    for folder in (
        hub.GEMINI / "antigravity/global_workflows",
        hub.GEMINI / "config/workflows",
    ):
        for name, expected in RETIRED.items():
            path = folder / name
            if not path.is_file():
                continue
            check_path(path)
            actual = hub.digest(path)
            if actual in (expected, manifest.get(str(path))):
                changes[path] = None
                manifest.pop(str(path), None)
            else:
                print(f"Giữ workflow riêng: {path}")
    for dst, src in standalone.items():
        check_path(dst)
        if dst.exists() and not matches(dst, src, manifest):
            raise ValueError(
                f"Xung đột với file riêng, hãy đổi tên trước khi cài: {dst}"
            )
        changes[dst] = src
        manifest[str(dst)] = hub.digest(src)
    changes[hub.MANIFEST] = json.dumps(manifest, indent=2, sort_keys=True).encode()
    return changes


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(
            src,
            dst,
            symlinks=True,
            ignore=None
            if src.name == "venv"
            else shutil.ignore_patterns("__pycache__"),
        )
    else:
        shutil.copy2(src, dst)


def snapshot(paths):
    BACKUPS.mkdir(parents=True, exist_ok=True)
    folder = Path(
        tempfile.mkdtemp(prefix=datetime.now().strftime("%Y%m%d-%H%M%S-"), dir=BACKUPS)
    )
    print(f"Backup: {folder}", flush=True)
    relative = [str(p.relative_to(hub.HOME)) for p in paths]
    for path, name in zip(paths, relative):
        if path.exists():
            copy(path, folder / "home" / name)
    (folder / "paths.json").write_text(json.dumps(relative, indent=2))
    return folder


def replace(dst, source):
    if dst.exists() or dst.is_symlink():
        hub.remove(dst)
    if isinstance(source, bytes):
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(source)
    elif source is not None:
        copy(source, dst)


def setup_cli(changes):
    # Keep the checkout location outside the install manifest for explicit updates.
    origin = hub.LOCAL / "source-path"
    check_path(origin)
    if origin.exists() and not origin.is_file():
        raise ValueError("Invalid source-path")
    changes[origin] = os.fsencode(hub.HUB)
    shell = Path(os.getenv("SHELL", "bash")).name
    if shell not in ("bash", "zsh"):
        print("Thêm ~/.devagent/bin vào PATH hoặc dùng ~/.devagent/bin/devagent.")
        return
    profile = hub.HOME / (".zshrc" if shell == "zsh" else ".bashrc")
    check_path(profile)
    old = profile.read_bytes() if profile.exists() else b""
    if not any(
        b".devagent/bin" in line
        and b"PATH=" in line
        and not line.lstrip().startswith(b"#")
        for line in old.splitlines()
    ):
        changes[profile] = (
            old + b'\n# DevAgent Standalone\nexport PATH="$PATH:$HOME/.devagent/bin"\n'
        )
        print(f"Thêm DevAgent vào PATH trong {profile}")


def reinstall(dry_run, compact=False):
    if sys.version_info < (3, 11) or os.name != "posix":
        raise ValueError("Cần Python 3.11+ trên Linux/macOS.")
    changes = plan()
    if compact:
        setup_cli(changes)
    for dst, src in changes.items():
        if src is None:
            print(f"Gỡ bản AI Hub: {dst}")
        elif isinstance(src, bytes) and dst.name in ("AGENTS.md", "GEMINI.md"):
            print(f"Gỡ khối rules AI Hub: {dst}")
    print(f"Cài lại Standalone tại {hub.LOCAL}, hai thư mục workflow global và skill Codex, Claude Code.")
    if dry_run:
        print("Chỉ xem trước. Chưa thay đổi dữ liệu.")
        return
    backup = snapshot([VENV, *changes])
    touched = []
    try:
        # Prepare a fresh runtime before removing any legacy skills.
        touched.append(VENV)
        replace(VENV, None)
        hub.standalone_runtime("install")
        for dst, src in changes.items():
            touched.append(dst)
            replace(dst, src)
        if hub.status(["standalone"]):
            raise ValueError("Kiểm tra sau cài đặt thất bại")
        subprocess.run(
            [str(hub.LOCAL / "bin/devagent"), "--help"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    except BaseException:
        print(f"Đang khôi phục từ {backup}", file=sys.stderr)
        failures = []
        for dst in reversed(touched):
            old = backup / "home" / dst.relative_to(hub.HOME)
            try:
                replace(dst, old if old.exists() else None)
            except OSError as error:
                failures.append(str(error))
        if failures:
            raise RuntimeError(f"Khôi phục chưa đầy đủ. Xem {backup}: {failures}")
        raise
    print("Đã cài lại. Mở phiên mới rồi thử /dev (Antigravity, Claude Code) hoặc $dev (Codex).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Chỉ liệt kê thay đổi")
    parser.add_argument("--compact", action="store_true")
    os.umask(0o077)
    try:
        args = parser.parse_args()
        reinstall(args.dry_run, args.compact)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
