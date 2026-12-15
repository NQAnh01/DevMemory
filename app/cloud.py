"""Single-process Railway entry point. The Docker Compose command stays local."""

import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import uvicorn

from .auth import Auth, read_settings
from .store import projects


def snapshot(root):
    """One pre-upgrade copy of the authoritative files, not the disposable index."""
    target = root / "backups" / "before-team-v1.tar.gz"
    if target.exists() or (root / "data/team.db").exists():
        return
    dirs = [root / p for p in ("config", "vault") if (root / p).is_dir()]
    if not dirs:
        return
    size = sum(
        f.stat().st_size + 2048 for d in dirs for f in d.rglob("*") if f.is_file()
    )
    if shutil.disk_usage(root).free < size + 5_000_000:
        raise ValueError("Không đủ dung lượng cho bản sao trước nâng cấp.")
    target.parent.mkdir(exist_ok=True)
    tmp = target.with_suffix(".tmp")
    with tarfile.open(tmp, "w:gz") as archive:
        for d in dirs:
            archive.add(
                d,
                arcname=d.name,
                filter=lambda t: t if t.isfile() or t.isdir() else None,
            )
    with tarfile.open(tmp, "r:gz") as archive:
        archive.getmembers()
    tmp.replace(target)
    print("DevMemory pre-upgrade snapshot ready", flush=True)


def prepare(env):
    mount = env.get("RAILWAY_VOLUME_MOUNT_PATH", "")
    if not mount or not Path(mount).is_absolute() or not Path(mount).is_dir():
        raise ValueError(
            "Attach a persistent Railway volume at /storage before starting."
        )
    root = Path(mount).resolve()
    if root == Path("/") or root == Path(__file__).resolve().parents[1]:
        raise ValueError("Use a dedicated volume for DevMemory.")
    if not env.get("PUBLIC_ORIGIN"):
        domain = env.get("RAILWAY_PUBLIC_DOMAIN", "")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", domain):
            raise ValueError(
                "Generate a Railway domain or set PUBLIC_ORIGIN to the HTTPS origin."
            )
        env["PUBLIC_ORIGIN"] = "https://" + domain

    snapshot(root)
    config = root / "config"
    config.mkdir(exist_ok=True)
    dest = config / "projects.yaml"
    raw = env.get("DM_PROJECTS_JSON")
    if raw or not dest.exists():
        definitions = json.loads(raw) if raw else {"erp": {"name": "ERP", "roots": []}}
        if not isinstance(definitions, dict) or not definitions:
            raise ValueError(
                "DM_PROJECTS_JSON must be a non-empty object keyed by project ID"
            )
        temp = config / ".projects.tmp"
        temp.write_text(
            json.dumps({"projects": definitions}, ensure_ascii=False), encoding="utf8"
        )
        temp.replace(dest)
    projects(root)
    return root


def run():
    os.umask(0o077)
    root = prepare(os.environ)
    Auth(read_settings(root))
    if os.getenv("DM_DOWNLOAD_MODEL", "1") == "1":
        subprocess.run(
            [sys.executable, str(Path(__file__).with_name("download.py").resolve())],
            cwd=root,
            check=True,
        )
    # Running via python -m keeps /srv on sys.path after the directory change.
    os.chdir(root)
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8765")),
        workers=1,
        access_log=False,
        log_level="warning",
    )


if __name__ == "__main__":
    run()
