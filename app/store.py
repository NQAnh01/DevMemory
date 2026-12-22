"""Markdown is authoritative. The index contains no search or chat history."""

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import unicodedata
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Annotated, Literal

import sqlite_vec
import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from .embedding import Encoder
from .features import CODE, InvalidFeature, catalog, overview, restrict

PAGE_SIZE = 40

Kind = Literal["bug", "flow", "architecture", "rule"]
Status = Literal["open", "fixed", "draft", "verified"]
STATUSES = {
    "bug": ("open", "fixed"),
    "flow": ("draft", "verified"),
    "architecture": ("draft", "verified"),
    "rule": ("draft", "verified"),
}
SLUG = r"^[a-z0-9][a-z0-9_-]{0,63}$"
SECRET = re.compile(
    r"(?i)\bdm_[\w-]{40,}|-----BEGIN [^\n]*PRIVATE KEY|\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{16,}|\b(?:password|api_key|access_token|secret)\s*[:=]\s*\S+|\bbearer\s+[\w.-]{12,}|\w+://[^\s/]+:[^\s/]+@"
)
FOLDERS = {
    "bug": "Bugs",
    "flow": "Flows",
    "rule": "Rules",
    "architecture": "Architecture",
}


def slug(value):
    if not re.fullmatch(SLUG, value):
        raise ValueError("ID chỉ gồm a-z, 0-9, gạch ngang và gạch dưới.")
    return value


def clean(text):
    if SECRET.search(text) or "\x00" in text:
        raise ValueError(
            "Nội dung có thể chứa thông tin bí mật hoặc ký tự không hợp lệ."
        )
    return text


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    module: str = Field(default="shared", pattern=SLUG)
    feature_codes: list[Annotated[str, Field(pattern=CODE)]] = Field(
        default_factory=list, max_length=64
    )
    kind: Kind
    key: str = Field(pattern=SLUG)
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(
        min_length=1,
        max_length=24000,
        description="Tóm tắt kiến thức đã xác minh, không chép prompt, lịch sử chat hoặc token.",
    )
    status: Status = "draft"
    evidence: str = Field(default="", max_length=2000)
    files: list[str] = Field(default_factory=list, max_length=48)
    revision: str = Field(default="", pattern=r"^(?:[a-f0-9]{7,40})?$")

    @model_validator(mode="after")
    def check(self):
        if len(set(self.feature_codes)) != len(self.feature_codes):
            raise ValueError("Duplicate feature labels")
        if self.status not in STATUSES[self.kind]:
            raise ValueError("Bug dùng open/fixed. Ghi chú khác dùng verified/draft.")
        if self.status in ("fixed", "verified") and not self.evidence:
            raise ValueError("Cần bằng chứng kiểm thử hoặc đối chiếu mã nguồn.")
        for path in self.files:
            if (
                not path
                or len(path) > 350
                or Path(path).is_absolute()
                or ".." in Path(path).parts
                or ".env" in path
            ):
                raise ValueError("Đường dẫn tệp tương đối không hợp lệ.")
        clean("\n".join([self.title, self.body, self.evidence, *self.files]))
        return self

    def render(self):
        meta = self.model_dump(exclude={"body"})
        meta["updated"] = datetime.now(UTC).isoformat(timespec="seconds")
        return (
            "---\n"
            + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False)
            + "---\n"
            + self.body
            + "\n"
        )


def relabel(text, codes):
    """Change just the YAML value, retaining body bytes, dates and comments."""
    newline = "\r\n" if text.startswith("---\r\n") else "\n"
    start = 3 + len(newline)
    end = text.index(newline + "---" + newline, start)
    front = text[start:end]
    value = json.dumps(codes)
    for key, node in yaml.compose(front, Loader=yaml.SafeLoader).value:
        if key.value == "feature_codes":
            a, b = node.start_mark.index, node.end_mark.index
            if not node.start_mark.column:
                value = "  " + value
            # Replace the value itself and retain trailing comments and whitespace.
            if (
                isinstance(node, yaml.SequenceNode)
                and not node.flow_style
                and node.value
            ):
                b = node.value[-1].end_mark.index
            updated = front[:a] + value + front[b:]
            break
    else:
        updated = front + newline + "feature_codes: " + value
    try:
        expected = yaml.safe_load(front)
        expected["feature_codes"] = codes
        if yaml.safe_load(updated) != expected:
            raise ValueError("Cannot preserve note metadata")
    except yaml.YAMLError as exc:
        raise ValueError("Cannot preserve note metadata") from exc
    return text[:start] + updated + text[end:]


def projects(root):
    conf = root / "config/projects.yaml"
    docs = (
        yaml.safe_load(conf.read_text())["projects"]
        if conf.exists()
        else {"demo": {"name": "Demo", "roots": []}}
    )
    if not isinstance(docs, dict) or not docs:
        raise ValueError("Cần ít nhất một dự án.")
    for p, v in docs.items():
        slug(p)
        if (
            not isinstance(v.get("name"), str)
            or not isinstance(v.get("roots", []), list)
            or any(not Path(r).is_absolute() for r in v.get("roots", []))
        ):
            raise ValueError("Kiểm tra tên và roots trong projects.yaml")
    return docs


class Store:
    def __init__(self, root=Path(".")):
        self.root = root.resolve()
        self.team = None
        self.vault = self.root / "vault"
        self.encoder = Encoder(self.root / "models")
        self.lock = RLock()
        self.hook_notices = {}  # per-session digests only, never stored on disk
        self.issues = {}
        (self.root / "data").mkdir(exist_ok=True)
        self.db = sqlite3.connect(self.root / "data/memory.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.enable_load_extension(True)
        sqlite_vec.load(self.db)
        self.db.enable_load_extension(False)
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, project TEXT, kind TEXT, key TEXT,
          title TEXT, status TEXT, updated TEXT, hash TEXT, stamp TEXT, payload TEXT,
          UNIQUE(project,kind,key));
        CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(title, content, tokenize='unicode61 remove_diacritics 2');
        CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, note INTEGER REFERENCES notes ON DELETE CASCADE,
          passage TEXT, embedding BLOB);
        CREATE INDEX IF NOT EXISTS by_note ON chunks(note);
        CREATE TABLE IF NOT EXISTS context_stats(
          project TEXT PRIMARY KEY, calls INTEGER NOT NULL, hits INTEGER NOT NULL,
          tokens INTEGER NOT NULL, clipped INTEGER NOT NULL, bugs INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS checkpoints(
          project TEXT, owner TEXT, done TEXT, next_step TEXT, expires INTEGER,
          PRIMARY KEY(project,owner));
        CREATE TABLE IF NOT EXISTS hook_resume(
          project TEXT, owner TEXT, session TEXT, files TEXT, expires INTEGER,
          PRIMARY KEY(project, owner));
        CREATE TABLE IF NOT EXISTS hook_metrics(
          project TEXT, agent TEXT, model TEXT, deliveries INTEGER DEFAULT 0,
          injected INTEGER DEFAULT 0, baseline INTEGER DEFAULT 0,
          requests INTEGER DEFAULT 0, inputs INTEGER DEFAULT 0, outputs INTEGER DEFAULT 0,
          PRIMARY KEY(project, agent, model));
        CREATE TABLE IF NOT EXISTS hook_links(
          project TEXT, source TEXT, target TEXT, file TEXT, reference TEXT,
          PRIMARY KEY(project,source,target,file,reference));
        CREATE TRIGGER IF NOT EXISTS clear_terms AFTER DELETE ON notes BEGIN
          DELETE FROM terms WHERE rowid=old.id;
        END;
        """)

    def close(self):
        self.encoder.close()
        self.db.close()

    def identify(self, workspace):
        path = Path(os.path.normpath(workspace))
        matches = [
            (len(Path(r).parts), p)
            for p, v in projects(self.root).items()
            for r in v.get("roots", [])
            if path.is_relative_to(Path(r))
        ]
        if not matches:
            raise ValueError("Workspace chưa đăng ký.")
        best = max(matches)[0]
        matched = {p for score, p in matches if score == best}
        if len(matched) != 1:
            raise ValueError("Workspace trùng nhiều dự án.")
        return matched.pop()

    def folder(self, project, kind):
        if project not in (self.team.catalog if self.team else projects(self.root)):
            raise ValueError("Dự án chưa đăng ký.")
        folder = self.vault / "Projects" / slug(project) / FOLDERS[kind]
        if folder.resolve() != folder:
            raise ValueError("Không hỗ trợ liên kết tượng trưng trong Vault.")
        return folder

    def read_file(self, file):
        if file.is_symlink() or not file.is_file() or file.stat().st_size > 160000:
            raise ValueError("Tệp không hợp lệ.")
        raw = file.read_bytes()
        return raw.decode("utf-8"), hashlib.sha256(raw).hexdigest()

    def save(self, project, note, expected_hash="", *, can_verify=True):
        with self.lock:
            folder = self.folder(project, note.kind)
            folder.mkdir(parents=True, exist_ok=True)
            file = folder / (note.key + ".md")
            if file.is_symlink():
                raise ValueError("Không ghi đè liên kết.")
            original, old = self.read_file(file) if file.exists() else ("", "")
            if old != expected_hash:
                raise ValueError(
                    "Ghi chú đã thay đổi hoặc tồn tại. Đọc lại trước khi cập nhật."
                )
            previous = self.get(project, note.kind, note.key) if old else {}
            if not can_verify and (
                note.status == "verified" or previous.get("status") == "verified"
            ):
                raise PermissionError("Chỉ quản trị viên được sửa ghi chú đã xác minh.")
            labels = previous.get("feature_codes", [])
            if old and "feature_codes" not in note.model_fields_set:
                note = note.model_copy(update={"feature_codes": labels})
            elif old and all(
                previous.get(k) == getattr(note, k)
                for k in note.model_fields_set - {"feature_codes"}
            ):
                # Clients may send only required fields when adding labels.
                keep = {k: previous[k] for k in Note.model_fields if k in previous}
                note = Note(**{**keep, "feature_codes": note.feature_codes})
            if added := set(note.feature_codes) - set(labels):
                self.sync(project)
                if not added.issubset(catalog(self.db, project)["features"]):
                    raise InvalidFeature("Unknown feature or unsupported subfeature")
            # Label-only changes retain the original body, update date and YAML.
            unchanged = old and all(
                previous.get(k) == v
                for k, v in note.model_dump(exclude={"feature_codes"}).items()
            )
            if unchanged and labels == note.feature_codes:
                return {"path": str(file.relative_to(self.vault)), "hash": old}
            raw = relabel(original, note.feature_codes) if unchanged else note.render()
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=folder, delete=False
            ) as tmp:
                tmp.write(raw)
                tmp.flush()
                os.fsync(tmp.fileno())
            try:
                if old:
                    if self.read_file(file)[1] != old:
                        raise ValueError("Xung đột chỉnh sửa.")
                    os.replace(tmp.name, file)
                else:
                    os.link(tmp.name, file)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
            self.sync(project)
            return {
                "path": str(file.relative_to(self.vault)),
                "hash": hashlib.sha256(raw.encode()).hexdigest(),
            }

    def sync(self, project, force=False):
        with self.lock, self.db:
            known = {
                (r["kind"], r["key"]): r
                for r in self.db.execute(
                    "SELECT id,kind,key,stamp FROM notes WHERE project=?", (project,)
                )
            }
            errors = []
            for kind in FOLDERS:
                folder = self.folder(project, kind)
                for file in folder.glob("*.md"):
                    old = known.pop((kind, file.stem), None)
                    try:
                        if file.is_symlink():
                            raise ValueError()
                        stat = file.stat()
                        stamp = f"{stat.st_mtime_ns}:{stat.st_size}:{stat.st_ino}"
                        if old and old["stamp"] == stamp and not force:
                            continue
                        text, digest = self.read_file(file)
                        normalized = text.replace("\r\n", "\n")
                        if not normalized.startswith("---\n"):
                            raise ValueError()
                        front, body = normalized[4:].split("\n---\n", 1)
                        meta = yaml.safe_load(front)
                        updated = str(meta.pop("updated", ""))[:32]
                        note = Note(**meta, body=body)
                        if note.kind != kind or note.key != file.stem:
                            raise ValueError()
                    except (
                        OSError,
                        ValueError,
                        TypeError,
                        AttributeError,
                        yaml.YAMLError,
                        RecursionError,
                    ):
                        errors.append(str(file.relative_to(self.vault)))
                        if old:
                            self.db.execute(
                                "DELETE FROM notes WHERE id=?", (old["id"],)
                            )
                        continue
                    if old and not force:
                        # Labels do not affect lexical terms or E5 passages. Keep
                        # the row ID, ranking and embeddings for metadata edits.
                        prior = self.db.execute(
                            "SELECT payload FROM notes WHERE id=?", (old["id"],)
                        ).fetchone()
                        fields = json.loads(prior["payload"])
                        fields.pop("feature_codes", None)
                        if fields == note.model_dump(exclude={"feature_codes"}):
                            self.db.execute(
                                "UPDATE notes SET updated=?,hash=?,stamp=?,payload=? WHERE id=?",
                                (
                                    updated,
                                    digest,
                                    stamp,
                                    note.model_dump_json(),
                                    old["id"],
                                ),
                            )
                            continue
                    if old:
                        self.db.execute("DELETE FROM notes WHERE id=?", (old["id"],))
                    row = self.db.execute(
                        "INSERT INTO notes VALUES(NULL,?,?,?,?,?,?,?,?,?)",
                        (
                            project,
                            kind,
                            note.key,
                            note.title,
                            note.status,
                            updated,
                            digest,
                            stamp,
                            note.model_dump_json(),
                        ),
                    ).lastrowid
                    content = " ".join(
                        [note.key, note.module, note.body, note.evidence, *note.files]
                    )
                    self.db.execute(
                        "INSERT INTO terms(rowid,title,content) VALUES(?,?,?)",
                        (
                            row,
                            note.title.replace("đ", "d").replace("Đ", "D"),
                            content.replace("đ", "d").replace("Đ", "D"),
                        ),
                    )
                    self.db.executemany(
                        "INSERT INTO chunks(note,passage) VALUES(?,?)",
                        [
                            (row, note.title + " " + content[i : i + 850])
                            for i in range(0, len(content), 720)
                        ],
                    )
            self.db.executemany(
                "DELETE FROM notes WHERE id=?", [(r["id"],) for r in known.values()]
            )
            self.issues[project] = errors
            return errors

    def get(self, project, kind, key):
        with self.lock:
            self.sync(project)
            r = self.db.execute(
                "SELECT * FROM notes WHERE project=? AND kind=? AND key=?",
                (project, kind, slug(key)),
            ).fetchone()
            if not r:
                raise ValueError("Không tìm thấy ghi chú hợp lệ.")
            return dict(
                {"module": "shared", "feature_codes": [], **json.loads(r["payload"])},
                hash=r["hash"],
                updated=r["updated"],
            )

    def index(self, project, budget=16):
        with self.lock:
            self.sync(project)
            rows = self.db.execute(
                "SELECT c.id,passage FROM chunks c JOIN notes n ON n.id=c.note WHERE project=? AND embedding IS NULL ORDER BY c.id LIMIT ?",
                (project, budget),
            ).fetchall()
            for i in range(0, len(rows), 4):
                batch = rows[i : i + 4]
                vectors = self.encoder.encode(
                    ["passage: " + r["passage"] for r in batch]
                )
                if not vectors:
                    break
                with self.db:
                    self.db.executemany(
                        "UPDATE chunks SET embedding=? WHERE id=?",
                        [(v, r["id"]) for v, r in zip(vectors, batch)],
                    )
            return self.db.execute(
                "SELECT count(*) FROM chunks c JOIN notes n ON n.id=c.note WHERE project=? AND embedding IS NULL",
                (project,),
            ).fetchone()[0]

    def feature_overview(self, project):
        with self.lock:
            self.sync(project)
            return overview(self.db, project)

    def scope_counts(self, project, feature, module):
        extra, args = restrict(self.db, project, feature, module)
        by_status = {
            kind: {s: 0 for s in statuses} for kind, statuses in STATUSES.items()
        }
        for k, s, count in self.db.execute(
            "SELECT kind,status,count(*) FROM notes WHERE project=?"
            + extra
            + " GROUP BY kind,status",
            (project, *args),
        ):
            by_status[k][s] = count
        return {
            k: sum(values.values())
            for k, values in by_status.items()
            if any(values.values())
        }, by_status

    def _dashboard_query(
        self,
        project,
        query,
        kind,
        status,
        semantic,
        *,
        index_budget,
        feature=None,
        module=None,
    ):
        """Build the same filtered, ordered result set for display and download under the store lock."""
        self.sync(project)
        query = unicodedata.normalize("NFC", query.strip())
        source = "notes n"
        filters = ["n.project=?"]
        extra, args = restrict(self.db, project, feature, module)
        filters[0] += extra
        params = [project, *args]
        if kind:
            filters.append("n.kind=?")
            params.append(kind)
        if status:
            filters.append("n.status=?")
            params.append(status)

        words = re.findall(r"[^\W_]+", query.lower().replace("đ", "d"))
        if words:
            source += " JOIN terms ON terms.rowid=n.id"
            filters.append("terms MATCH ?")
            tokens = [f'"{word}"' for word in words]
            # Only complete the last word. Short codes and numbers must match exactly.
            if len(words[-1]) >= 3 and words[-1].isalpha():
                tokens[-1] += "*"
            params.append(" AND ".join(tokens))
        elif query:
            filters.append("0")

        scope = f"FROM {source} WHERE " + " AND ".join(filters)
        total = self.db.execute(f"SELECT count(*) {scope}", params).fetchone()[0]
        mode = "keyword" if query else "recent"
        pending = None
        order = "n.updated DESC,n.id DESC"
        if words:
            score = "bm25(terms, 6, 1)"
            if semantic and total and self.encoder.state != "missing":
                # Avoid switching ranking halfway through the same result set.
                pending = self.index(project, budget=index_budget)
                if not pending:
                    vectors = self.encoder.encode(["query: " + query])
                    if vectors:
                        mode = "hybrid"
                        # FTS5 scores are negative. A closer chunk boosts the match.
                        score += """ * (2 - COALESCE((
                            SELECT min(vec_distance_cosine(c.embedding, ?))
                            FROM chunks c WHERE c.note=n.id AND c.embedding IS NOT NULL
                        ), 1))"""
                        params.append(vectors[0])
            order = f"{score}, {order}"
        sql = f"""SELECT n.kind,n.key,n.title,n.status,n.updated,n.payload
                  {scope} ORDER BY {order}"""
        return sql, params, total, words, mode, pending

    def export_rows(
        self, project, query, kind, status, semantic, *, feature=None, module=None
    ):
        with self.lock:
            sql, params, total, _, mode, _ = self._dashboard_query(
                project,
                query,
                kind,
                status,
                semantic,
                index_budget=0,
                feature=feature,
                module=module,
            )
            if not total:
                return 0, iter(())
            # Pin a WAL snapshot before releasing the lock. A slow download must
            # not block other readers or hold the application lock across yields.
            uri = (self.root / "data/memory.db").as_uri() + "?mode=ro"
            reader = sqlite3.connect(uri, uri=True, check_same_thread=False)
            try:
                reader.row_factory = sqlite3.Row
                if mode == "hybrid":
                    reader.enable_load_extension(True)
                    sqlite_vec.load(reader)
                    reader.enable_load_extension(False)
                cursor = reader.execute(sql, params)
            except Exception:
                reader.close()
                raise

        def rows():
            with closing(reader):
                yield from cursor

        return total, rows()

    def search_page(
        self,
        project,
        query,
        kind,
        semantic,
        *,
        page,
        status=None,
        feature=None,
        module=None,
    ):
        """Dashboard search. Only matching notes enter the ranking and page count."""
        with self.lock:
            sql, params, total, words, mode, pending = self._dashboard_query(
                project,
                query,
                kind,
                status,
                semantic,
                index_budget=16 if page == 1 else 0,
                feature=feature,
                module=module,
            )
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            page = min(page, pages)
            offset = (page - 1) * PAGE_SIZE
            rows = self.db.execute(
                sql + " LIMIT ? OFFSET ?", (*params, PAGE_SIZE, offset)
            )
            return {
                "items": [self._summary(row, words) for row in rows],
                "total": total,
                "page": page,
                "pages": pages,
                "page_size": PAGE_SIZE,
                "mode": mode,
                "pending": pending,
                "issues": self.issues[project],
                "encoder": self.encoder.state,
            }

    @staticmethod
    def _summary(row, words=()):
        item = dict(row)
        payload = json.loads(item.pop("payload"))
        item["module"] = payload.get("module", "shared")
        item["feature_codes"] = payload.get("feature_codes", [])
        item["excerpt"] = payload["body"][:210]
        if words:
            # Show why the note matched, even for hits deep in a note or in a path.
            def fold(value):
                normalized = unicodedata.normalize(
                    "NFD", value.lower().replace("đ", "d")
                )
                return "".join(c for c in normalized if not unicodedata.combining(c))

            terms = {fold(word) for word in words}
            prefix = (
                fold(words[-1]) if len(words[-1]) >= 3 and words[-1].isalpha() else None
            )
            for value in (
                payload["body"],
                payload["evidence"],
                *payload["files"],
                item["key"],
            ):
                value = unicodedata.normalize("NFC", value)
                match = next(
                    (
                        m
                        for m in re.finditer(r"[^\W_]+", fold(value))
                        if m[0] in terms or (prefix and m[0].startswith(prefix))
                    ),
                    None,
                )
                if match:
                    start = max(0, match.start() - 32)
                    item["excerpt"] = ("…" if start else "") + value[
                        start : start + 210
                    ]
                    break
        return item

    def search(
        self,
        project,
        query="",
        kind="",
        semantic=True,
        limit=10,
        *,
        status=None,
        feature=None,
        module=None,
        min_similarity=None,
        prefer_all=False,
    ):
        with self.lock:
            query = query.strip()[:400]
            self.sync(project)
            params = (project, kind, kind)
            extra, args = restrict(self.db, project, feature, module)
            params += args
            where = "project=? AND (?='' OR kind=?)" + extra
            if status is not None:
                where += " AND status=?"
                params += (status,)
            words = re.findall(r"[^\W_]+", query.lower().replace("đ", "d"))[:24]
            mode = "recent"
            pending = None
            if not query:
                ids = [
                    r[0]
                    for r in self.db.execute(
                        f"SELECT id FROM notes WHERE {where} ORDER BY updated DESC,id DESC LIMIT ?",
                        (*params, limit),
                    )
                ]
            else:
                mode = "keyword"
                ranks = {}

                def add(rows):
                    for rank, r in enumerate(rows):
                        ranks[r[0]] = ranks.get(r[0], 0) + 1 / (20 + rank)

                if words:
                    terms = ['"' + w + '"*' for w in words]
                    # Context packs should not fill up with incidental single-word matches.
                    operators = (
                        (" AND ", " OR ")
                        if prefer_all and len(terms) > 1
                        else (" OR ",)
                    )
                    for operator in operators:
                        add(
                            self.db.execute(
                                f"SELECT notes.id FROM terms JOIN notes ON notes.id=terms.rowid WHERE {where} AND terms MATCH ? ORDER BY bm25(terms,4,1) LIMIT 50",
                                (*params, operator.join(terms)),
                            )
                        )
                        if ranks:
                            break
                if (
                    semantic
                    and self.encoder.state != "missing"
                    and self.db.execute(
                        f"SELECT 1 FROM notes WHERE {where} LIMIT 1", params
                    ).fetchone()
                ):
                    pending = self.index(project)
                    vectors = (
                        []
                        if self.encoder.state == "error" and pending
                        else self.encoder.encode(["query: " + query])
                    )
                    if vectors:
                        mode = "hybrid"
                        add(
                            self.db.execute(
                                f"""SELECT n.id,min(vec_distance_cosine(embedding,?)) d FROM chunks c
                          JOIN notes n ON n.id=c.note WHERE {where} AND embedding IS NOT NULL
                          GROUP BY n.id HAVING d <= ? ORDER BY d,n.id LIMIT 50""",
                                (
                                    vectors[0],
                                    *params,
                                    2.01
                                    if min_similarity is None
                                    else 1 - min_similarity,
                                ),
                            )
                        )
                ids = sorted(ranks, key=ranks.get, reverse=True)[:limit]
            items = []
            for i in ids:
                r = self.db.execute(
                    "SELECT kind,key,title,status,updated,payload FROM notes WHERE id=? AND project=?",
                    (i, project),
                ).fetchone()
                if r:
                    items.append(self._summary(r))
            return {
                "items": items,
                "mode": mode,
                "pending": pending,
                "issues": self.issues[project],
                "encoder": self.encoder.state,
            }
