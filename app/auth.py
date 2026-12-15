"""Single-process access control. Browser sessions and MCP secrets are separate."""

import hmac
import os
import re
import secrets
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from dotenv.parser import parse_stream

from .store import slug

SESSION_SECONDS = 8 * 60 * 60
LOCAL_HOSTS = {"127.0.0.1:8765", "localhost:8765"}
NUMBERED = re.compile(r"(USER|PASSWORD|PROJECTS|MCP_TOKEN)([0-9]+)$")


def read_settings(root: Path):
    config = {}
    path = root / ".env"
    if path.is_file():
        with path.open(encoding="utf8") as stream:
            for item in parse_stream(stream):
                if item.error:
                    raise ValueError(f"Invalid .env line {item.original.line}")
                if item.key is not None:
                    name = item.key.upper()
                    if name in config:
                        raise ValueError(
                            f"Duplicate .env setting on line {item.original.line}"
                        )
                    config[name] = item.value or ""
    for key, value in os.environ.items():
        if key in {
            "ROOT_USER",
            "ROOT_PASSWORD",
            "MCP_TOKEN",
            "PUBLIC_ORIGIN",
        } or NUMBERED.fullmatch(key.upper()):
            config[key.upper()] = value
    return config


@dataclass(frozen=True)
class Account:
    name: str
    root: bool
    projects: frozenset[str]

    writable: frozenset[str] | None = None
    admins: frozenset[str] = frozenset()

    def writes(self, project):
        return self.allows(project) and (
            self.writable is None or project in self.writable
        )

    def manages(self, project):
        return self.root or project in self.admins

    def role(self, project):
        return (
            "admin"
            if self.manages(project)
            else "developer"
            if self.writes(project)
            else "viewer"
        )

    def allows(self, project):
        return self.root or project in self.projects


class Auth:
    def __init__(self, config):
        self.origin = config.get("PUBLIC_ORIGIN", "").rstrip("/")
        if self.origin and not re.fullmatch(
            r"https://[a-zA-Z0-9][a-zA-Z0-9.-]*(?::[0-9]{1,5})?", self.origin
        ):
            raise ValueError("PUBLIC_ORIGIN must be an HTTPS origin without path")
        self.hosts = (
            {self.origin.removeprefix("https://")} if self.origin else LOCAL_HOSTS
        )
        self.cookie = "__Host-devmemory" if self.origin else "devmemory"
        self.generations = {}
        self.sessions = {}
        self.team = None
        self.accounts = {}
        self.passwords = {}
        self.tokens = {}
        self.attempts = {}
        self.pepper = secrets.token_bytes(32)
        numbers = {m[2] for k in config if (m := NUMBERED.fullmatch(k))}
        for suffix in ["", *sorted(numbers)]:
            if suffix.startswith("0"):
                raise ValueError(
                    "Account numbers must start from 1 without leading zeros"
                )
            user_key = "USER" + suffix if suffix else "ROOT_USER"
            pass_key = "PASSWORD" + suffix if suffix else "ROOT_PASSWORD"
            user, password = config.get(user_key, ""), config.get(pass_key, "")
            if (
                not re.fullmatch(r"[A-Za-z0-9_.@-]{1,80}", user)
                or user.casefold() in self.accounts
            ):
                raise ValueError(f"Missing, duplicate or invalid {user_key}")
            if not 12 <= len(password) <= 512 or not password.strip():
                raise ValueError(f"{pass_key} must contain 12 to 512 characters")
            scope = (
                frozenset(
                    slug(p.strip())
                    for p in config.get("PROJECTS" + suffix, "").split(",")
                    if p.strip()
                )
                if suffix
                else frozenset()
            )
            account = Account(user, not suffix, scope)
            self.accounts[user.casefold()] = account
            self.passwords[user.casefold()] = self.digest(password)
            token = config.get("MCP_TOKEN" + suffix, "")
            if token:
                if (
                    not re.fullmatch(r"[a-zA-Z0-9_-]{32,256}", token)
                    or self.digest(token) in self.tokens
                ):
                    raise ValueError(f"Invalid or duplicate MCP_TOKEN{suffix}")
                self.tokens[self.digest(token)] = account
        if set(self.tokens) & set(self.passwords.values()):
            raise ValueError("Never use a password as an MCP token")

    def digest(self, value):
        return hmac.digest(self.pepper, value.encode(), "sha256")

    def bearer(self, header):
        scheme, _, token = header.partition(" ")
        if scheme.lower() == "bearer" and token:
            acc = self.tokens.get(self.digest(token))
            if not self.team:
                return acc
            return (
                self.team.account(acc.name.casefold())
                if acc
                else self.team.bearer(token)
            )
        return None

    async def login(self, name, password, client):
        from starlette.concurrency import run_in_threadpool

        now = time.monotonic()
        # Bounded, rolling per-client and global failed-login limits.
        self.attempts = {
            k: q for k, q in self.attempts.items() if q and q[-1] > now - 60
        }
        queues = []
        for key, maximum in ((client, 10), (None, 100)):
            queue = self.attempts.setdefault(key, deque())
            while queue and queue[0] <= now - 60:
                queue.popleft()
            if len(queue) >= maximum:
                raise TooManyAttempts()
            queues.append(queue)
        key = name.casefold()
        for q in queues:
            q.append(now)
        generation = self.generations.get(key, 0)
        account = None
        if key in self.accounts:
            if hmac.compare_digest(self.digest(password), self.passwords[key]):
                account = self.accounts[key]
        elif self.team:
            account = await run_in_threadpool(self.team.authenticate, key, password)
        if not account or generation != self.generations.get(key, 0):
            return None
        for q in queues:
            if now in q:
                q.remove(now)
        self.sessions = {k: v for k, v in self.sessions.items() if v[1] > now}
        if len(self.sessions) >= 1024:
            del self.sessions[next(iter(self.sessions))]
        sid = secrets.token_urlsafe(32)
        self.sessions[self.digest(sid)] = (account, now + SESSION_SECONDS)
        return sid

    def lookup(self, sid):
        key = self.digest(sid)
        entry = self.sessions.get(key)
        if entry and entry[1] > time.monotonic():
            return (
                self.team.account(entry[0].name.casefold()) if self.team else entry[0]
            )
        self.sessions.pop(key, None)
        return None

    def signout(self, user):
        self.generations[user] = self.generations.get(user, 0) + 1
        for key, entry in list(self.sessions.items()):
            if entry[0].name.casefold() == user:
                self.sessions.pop(key, None)

    def revoke(self, sid):
        self.sessions.pop(self.digest(sid), None)


class TooManyAttempts(Exception):
    pass
