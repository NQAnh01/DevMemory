"""Persistent team access. All project grants use the stable vault key."""

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from threading import RLock
from urllib.parse import urlsplit

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .auth import Account
from .store import SLUG, projects, slug

ROLES = ("viewer", "developer", "admin")
USER = r"[a-zA-Z0-9_.@-]{1,80}"


class Marker(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: int = Field(ge=1, le=1)
    project: str = Field(pattern=SLUG)
    module: str = Field(pattern=SLUG)


def remote_key(raw):
    """Compare Git identifiers only. Never access a remote or save credentials."""
    raw = raw.strip()
    if len(raw) > 512 or any(c in raw for c in "?#\\%"):
        raise ValueError("Git remote không hợp lệ.")
    raw = re.sub(r"^git@([\w.-]+):", r"ssh://git@\1/", raw)
    u = urlsplit(raw if "://" in raw else "https://" + raw)
    if (
        u.scheme not in ("https", "ssh")
        or not u.hostname
        or u.password is not None
        or u.username not in (None, "git")
        or not re.fullmatch(r"[a-z0-9.-]+", u.hostname)
    ):
        raise ValueError("Dùng Git remote không chứa tài khoản hoặc token.")
    parts = u.path.rstrip("/").removesuffix(".git").split("/")[1:]
    if len(parts) < 2 or any(
        p in (".", "..") or not re.fullmatch(r"[\w.-]+", p) for p in parts
    ):
        raise ValueError("Cần tên miền, tổ chức và repository.")
    host = u.hostname
    if u.port and (u.scheme, u.port) not in {("ssh", 22), ("https", 443)}:
        host += f":{u.port}"
    path = "/".join(parts)
    return host + "/" + (path.lower() if u.hostname == "github.com" else path)


def password_hash(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def token_hash(value):
    return hashlib.sha256(value.encode()).digest()


def check(ok, message="Không có quyền thực hiện thao tác này.", code=403):
    if not ok:
        raise HTTPException(code, message)


class Team:
    def __init__(self, root, auth):
        self.auth = auth
        self.lock = RLock()
        self.base = projects(root)
        # Optional display overrides preserve configured roots and stable storage paths.
        for key, meta in json.loads(os.environ.get("DM_PROJECT_LABELS", "{}")).items():
            if key not in self.base:
                raise ValueError("Unknown project in DM_PROJECT_LABELS")
            self.base[key].update(id=slug(meta["id"]), name=meta["name"])
        self.db = sqlite3.connect(root / "data/team.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS people(
            user TEXT PRIMARY KEY, salt BLOB NOT NULL, digest BLOB NOT NULL, enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS spaces(id TEXT PRIMARY KEY, name TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS members(
            user TEXT, project TEXT, role TEXT NOT NULL, PRIMARY KEY(user,project));
        CREATE TABLE IF NOT EXISTS devices(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, label TEXT NOT NULL,
            project TEXT NOT NULL, access TEXT NOT NULL, digest BLOB UNIQUE NOT NULL,
            created INTEGER NOT NULL, expires INTEGER NOT NULL, used INTEGER);
        CREATE INDEX IF NOT EXISTS devices_user ON devices(user);
        CREATE TABLE IF NOT EXISTS remotes(
            remote TEXT PRIMARY KEY, project TEXT NOT NULL, module TEXT NOT NULL);
        """)
        if any(
            row[0] in auth.accounts
            for row in self.db.execute("SELECT user FROM people")
        ):
            raise ValueError("Trùng tài khoản .env và Web. Chọn tên khác.")
        self.reload()
        # Do not restore a departed ENV user's tokens if a new web user later takes the name.
        with self.db:
            for (name,) in self.db.execute(
                "SELECT DISTINCT user FROM devices"
            ).fetchall():
                if not self.account(name):
                    self.db.execute("DELETE FROM devices WHERE user=?", (name,))
        self.dummy_salt = secrets.token_bytes(16)
        if os.getenv("DM_PROJECT_LABELS"):
            print(
                "DevMemory project aliases loaded:",
                len(self.keys) - len(self.catalog),
                flush=True,
            )

    def reload(self):
        catalog = dict(self.base)
        for pid, name in self.db.execute("SELECT id,name FROM spaces"):
            if pid in catalog:
                raise ValueError("Trùng dự án cấu hình và dự án Web.")
            catalog[pid] = {"name": name, "roots": []}
        index = {}
        for pid, entry in catalog.items():
            for key in (pid, slug(entry.get("id", pid))):
                if index.setdefault(key, pid) != pid:
                    raise ValueError("ID dự án không duy nhất.")
        self.catalog = catalog
        self.keys = index

    def public(self, key):
        return self.catalog[key].get("id", key)

    def identify(self, workspace, marker, remote):
        matches = set()
        modules = set()
        if marker is not None:
            matches.add(self.keys.get(marker.project))
            modules.add(marker.module)
        if remote:
            with self.lock:
                row = self.db.execute(
                    "SELECT project,module FROM remotes WHERE remote=?",
                    (remote_key(remote),),
                ).fetchone()
            if row:
                matches.add(row[0])
                modules.add(row[1])
        if workspace:
            path = os.path.normpath(workspace)
            if os.path.isabs(path):
                found = [
                    (len(root.rstrip("/")), key)
                    for key, v in self.base.items()
                    for root in v.get("roots", [])
                    if os.path.commonpath([root, path]) == os.path.normpath(root)
                ]
                if found:
                    best = max(found)[0]
                    matches.update(key for score, key in found if score == best)
        if len(matches) != 1 or None in matches or len(modules) > 1:
            raise ValueError("Dự án chưa đăng ký hoặc thông tin nhận diện mâu thuẫn.")
        key = matches.pop()
        if key not in self.catalog:
            raise ValueError("Dự án chưa đăng ký.")
        return key, next(iter(modules), None)

    def account(self, user):
        with self.lock:
            env = self.auth.accounts.get(user)
            if env:
                return Account(
                    env.name,
                    env.root,
                    frozenset(self.keys.get(k, k) for k in env.projects),
                )
            if not self.db.execute(
                "SELECT 1 FROM people WHERE user=? AND enabled=1", (user,)
            ).fetchone():
                return None
            roles = dict(
                self.db.execute(
                    "SELECT project,role FROM members WHERE user=?", (user,)
                )
            )
            return Account(
                user,
                False,
                frozenset(roles),
                frozenset(p for p, r in roles.items() if r != "viewer"),
                frozenset(p for p, r in roles.items() if r == "admin"),
            )

    def authenticate(self, user, password):
        with self.lock:
            row = self.db.execute(
                "SELECT salt,digest,enabled FROM people WHERE user=?", (user,)
            ).fetchone()
        digest = password_hash(password, row[0] if row else self.dummy_salt)
        with self.lock:
            if (
                row
                and row[2]
                and hmac.compare_digest(row[1], digest)
                and self.db.execute(
                    "SELECT 1 FROM people WHERE user=? AND digest=? AND enabled=1",
                    (user, digest),
                ).fetchone()
            ):
                return self.account(user)

    def bearer(self, token):
        if not token.startswith("dm_"):
            return None
        now = int(time.time())
        with self.lock, self.db:
            row = self.db.execute(
                "SELECT * FROM devices WHERE digest=? AND expires>?",
                (token_hash(token), now),
            ).fetchone()
            if row:
                acc = self.account(row["user"])
                key = row["project"]
                if not acc or not acc.allows(key) or key not in self.catalog:
                    return None
                if not row["used"] or now - row["used"] >= 60:
                    self.db.execute(
                        "UPDATE devices SET used=? WHERE id=?", (now, row["id"])
                    )
                write = row["access"] == "write" and acc.writes(key)
                return Account(
                    acc.name,
                    False,
                    frozenset([key]),
                    frozenset([key] if write else []),
                    frozenset([key] if write and acc.manages(key) else []),
                )

    def view(self, actor):
        with self.lock:
            user = actor.name.casefold()
            visible = {
                k: {"id": self.public(k), "name": v["name"], "role": actor.role(k)}
                for k, v in self.catalog.items()
                if actor.allows(k)
            }
            managed = {k for k in visible if actor.manages(k)}
            devices = [
                dict(
                    r,
                    project=self.public(r["project"])
                    if r["project"] in visible
                    else "—",
                )
                for r in self.db.execute(
                    "SELECT id,label,project,access,created,expires,used FROM devices WHERE user=? ORDER BY id DESC",
                    (user,),
                )
            ]
            data = {
                "root": actor.root,
                "env": user in self.auth.accounts,
                "projects": list(visible.values()),
                "devices": devices,
                "people": [],
                "members": [],
                "remotes": [],
            }
            if actor.root:
                data["people"] = [
                    dict(r)
                    for r in self.db.execute(
                        "SELECT user,enabled FROM people ORDER BY user"
                    )
                ]
                data["remotes"] = [
                    dict(r, project=self.public(r["project"]))
                    for r in self.db.execute("SELECT * FROM remotes")
                    if r["project"] in visible
                ]
            if managed:
                data["members"] = [
                    dict(r, project=self.public(r["project"]))
                    for r in self.db.execute(
                        "SELECT * FROM members ORDER BY project,user"
                    )
                    if r["project"] in managed
                ]
                for name, acc in self.auth.accounts.items():
                    if not acc.root:
                        data["members"] += [
                            {"user": name, "project": self.public(k), "role": "env"}
                            for k in managed
                            if self.account(name).allows(k)
                        ]
            return data

    def modify(self, actor, action, data):
        user = actor.name.casefold()
        target = data.user.lower()
        stamp = None
        if action in ("create", "reset", "password"):
            if action == "password":
                target = user
                check(user not in self.auth.accounts)
                with self.lock:
                    stamp = self.db.execute(
                        "SELECT salt FROM people WHERE user=?", (user,)
                    ).fetchone()[0]
                check(
                    self.authenticate(user, data.current) is not None,
                    "Mật khẩu hiện tại không đúng.",
                )
            else:
                check(actor.root)
            check(
                bool(re.fullmatch(USER, target)) and target not in self.auth.accounts,
                "Tên không hợp lệ hoặc trùng tài khoản ENV.",
                400,
            )
            check(
                len(data.password) >= 12 and data.password.strip(),
                "Mật khẩu cần ít nhất 12 ký tự.",
                400,
            )
            salt = secrets.token_bytes(16)
            digest = password_hash(data.password, salt)
        with self.lock, self.db:
            if stamp is not None:
                check(
                    self.db.execute(
                        "SELECT 1 FROM people WHERE user=? AND salt=?", (user, stamp)
                    ).fetchone()
                )
            actor = self.account(user)
            check(actor)
            pid = self.keys.get(data.project)
            if action == "project":
                check(actor.root)
                slug(data.project)
                check(
                    not pid and data.label.strip(), "Mã đã tồn tại hoặc thiếu tên.", 409
                )
                self.db.execute(
                    "INSERT INTO spaces VALUES(?,?)", (data.project, data.label.strip())
                )
                self.reload()
            elif action in ("remote", "unlink"):
                check(actor.root and pid)
                remote = remote_key(data.remote)
                if action == "remote":
                    slug(data.module)
                    check(
                        not self.db.execute(
                            "SELECT 1 FROM remotes WHERE remote=?", (remote,)
                        ).fetchone(),
                        "Remote đã liên kết.",
                        409,
                    )
                    self.db.execute(
                        "INSERT INTO remotes VALUES(?,?,?)", (remote, pid, data.module)
                    )
                else:
                    self.db.execute(
                        "DELETE FROM remotes WHERE remote=? AND project=?",
                        (remote, pid),
                    )
            elif action == "create":
                check(actor.root and pid and data.role in ROLES)
                check(
                    not self.db.execute(
                        "SELECT 1 FROM people WHERE user=?", (target,)
                    ).fetchone(),
                    "Tên đã tồn tại.",
                    409,
                )
                self.db.execute(
                    "INSERT INTO people(user,salt,digest) VALUES(?,?,?)",
                    (target, salt, digest),
                )
                self.db.execute(
                    "INSERT INTO members VALUES(?,?,?)", (target, pid, data.role)
                )
            elif action in ("disable", "enable", "reset", "password"):
                check(actor.root or action == "password")
                check(
                    self.db.execute(
                        "SELECT 1 FROM people WHERE user=?", (target,)
                    ).fetchone(),
                    "Tài khoản web không tồn tại.",
                    404,
                )
                if action in ("reset", "password"):
                    self.db.execute(
                        "UPDATE people SET salt=?,digest=? WHERE user=?",
                        (salt, digest, target),
                    )
                else:
                    self.db.execute(
                        "UPDATE people SET enabled=? WHERE user=?",
                        (action == "enable", target),
                    )
                if action != "enable":
                    self.db.execute("DELETE FROM devices WHERE user=?", (target,))
                    self.auth.signout(target)
            elif action == "role":
                check(pid and actor.manages(pid) and data.role in (*ROLES, "remove"))
                check(
                    self.db.execute(
                        "SELECT 1 FROM people WHERE user=?", (target,)
                    ).fetchone(),
                    "Chỉ áp dụng cho tài khoản web.",
                    404,
                )
                old = self.db.execute(
                    "SELECT role FROM members WHERE user=? AND project=?", (target, pid)
                ).fetchone()
                check(
                    actor.root
                    or (data.role != "admin" and (not old or old[0] != "admin"))
                )
                if data.role == "remove":
                    self.db.execute(
                        "DELETE FROM members WHERE user=? AND project=?", (target, pid)
                    )
                    self.db.execute(
                        "DELETE FROM devices WHERE user=? AND project=?", (target, pid)
                    )
                else:
                    self.db.execute(
                        "INSERT OR REPLACE INTO members VALUES(?,?,?)",
                        (target, pid, data.role),
                    )
                    if data.role == "viewer":
                        self.db.execute(
                            "UPDATE devices SET access='read' WHERE user=? AND project=?",
                            (target, pid),
                        )
            elif action == "token":
                check(pid and actor.allows(pid) and data.access in ("read", "write"))
                check(data.access == "read" or actor.writes(pid))
                check(data.label.strip(), "Thiếu tên thiết bị.", 400)
                now = int(time.time())
                self.db.execute(
                    "DELETE FROM devices WHERE user=? AND expires<=?", (user, now)
                )
                check(
                    self.db.execute(
                        "SELECT count(*) FROM devices WHERE user=?", (user,)
                    ).fetchone()[0]
                    < 30,
                    "Thu hồi token cũ trước khi tạo thêm.",
                    400,
                )
                token = "dm_" + secrets.token_urlsafe(32)
                self.db.execute(
                    "INSERT INTO devices(user,label,project,access,digest,created,expires) VALUES(?,?,?,?,?,?,?)",
                    (
                        user,
                        data.label.strip(),
                        pid,
                        data.access,
                        token_hash(token),
                        now,
                        now + 86400 * data.days,
                    ),
                )
                return {"token": token}
            elif action == "revoke":
                check(
                    self.db.execute(
                        "DELETE FROM devices WHERE user=? AND id=?", (user, data.device)
                    ).rowcount
                )
            else:
                raise HTTPException(404)
        return {"ok": True}
