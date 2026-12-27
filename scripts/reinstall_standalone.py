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
# Generated from 3c65644, 2bdd461 and 70d4ea5, respectively.
OLD_RELEASES = {
    "dev": [
        "b6892003be13fc67ff8b7b0f65da221a89f45d85fe59ce11a15aac0a4cec5966",
        "4a4259552a1b7f12b5c9cc53f3e781ad800228ab91ba62e22e6976d8fd7bcd38",
        "a9c9f02de915ede652349c7a7b8661eb673a4633b5d359df68da7fa779fa1512",
    ],
    "run.py": [
        "dabe2009902be005c23f7dd358156264529e071ddeda6e01051b0bba49749956",
        "28b1957ff5da667a07a0b3375c16e6dc62c61e7ab027f9388db992c9607c2d4b",
        "11547c2cbd63c22a377ec380cfc86adc7310cd3a2deeb6096352abec511468fe",
    ],
    "dev.md": [
        "fbce07515733536ee0596f68c1815294e526f7842c1d11257bc4013f8b1ca59e",
        "5d7efdb20873a71c9d5ab8492da474a88755170526f8a5be674a4bf920210ee4",
        "a4bc58e8bfdcab111f37b489ad98a7a9a137bd58b4db0cba2244762606ca08d7",
    ],
    "hub": ["b29c4806b316218249c23c0727449e5ec8685618a527979203c8211323ff40b5"],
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
    if hub.CLAUDE != hub.HOME / ".claude" or hub.CODEX != hub.HOME / ".codex":
        raise ValueError(
            "Chỉ hỗ trợ đường dẫn mặc định. Dùng env -u CODEX_HOME -u CLAUDE_CONFIG_DIR để dọn các thư mục mặc định."
        )
    manifest = hub.load()
    standalone = {dst: src for src, dst in hub.items("standalone")}
    legacy = {dst: src for agent in hub.DEFAULT_AGENTS for src, dst in hub.items(agent)}
    if set(standalone) & set(legacy):
        raise ValueError("Trùng đường dẫn cấu hình.")
    changes = {}
    for dst, src in legacy.items():
        if not dst.exists() and not dst.is_symlink():
            continue
        check_path(dst)
        if matches(dst, src, manifest):
            changes[dst] = None
            manifest.pop(str(dst), None)
        else:
            print(f"Giữ nguyên mục tùy chỉnh: {dst}")
    for agent in hub.DEFAULT_AGENTS:
        path = hub.AGENTS[agent].get("rules_file")
        if path and path.is_file():
            check_path(path)
            text = path.read_bytes().decode("utf-8")
            before, block, after = hub.split(text, path)
            if block:
                changes[path] = (before + after).encode("utf-8")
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


def reinstall(dry_run):
    if sys.version_info < (3, 11) or os.name != "posix":
        raise ValueError("Cần Python 3.11+ trên Linux/macOS.")
    changes = plan()
    for dst, src in changes.items():
        if src is None:
            print(f"Gỡ bản AI Hub: {dst}")
        elif isinstance(src, bytes) and dst != hub.MANIFEST:
            print(f"Gỡ khối rules AI Hub: {dst}")
    print(f"Cài lại Standalone tại {hub.LOCAL} và hai thư mục workflow global.")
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
    print("Đã cài lại. Mở phiên Antigravity mới và thử /dev.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Chỉ liệt kê thay đổi")
    os.umask(0o077)
    try:
        reinstall(parser.parse_args().dry_run)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
