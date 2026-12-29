"""Explicit local exchange for curated notes and host-exported usage."""

import json
import uuid
from pathlib import Path

from app.safety import clean
from app.workflow.engine import require


def register(commands):
    notes = commands.add_parser("notes").add_subparsers(dest="action", required=True)
    notes.add_parser("list")
    notes.add_parser("add").add_argument("note")
    notes.add_parser("sync").add_argument("directory", type=Path)
    ingest = commands.add_parser("import-usage")
    ingest.add_argument("run")
    ingest.add_argument("file", type=Path)


def init(db):
    db.execute(
        "CREATE TABLE IF NOT EXISTS knowledge(project TEXT,id TEXT,note TEXT,PRIMARY KEY(project,id))"
    )
    db.execute(
        "CREATE TABLE IF NOT EXISTS host_usage(project TEXT,run TEXT,event TEXT,phase TEXT,sent INTEGER,received INTEGER,PRIMARY KEY(project,event))"
    )


def usage(engine, project, run):
    with engine.connect() as db:
        init(db)
        return [
            dict(phase=p, input=a, output=b)
            for p, a, b in db.execute(
                "SELECT phase,sum(sent),sum(received) FROM host_usage WHERE project=? AND run=? GROUP BY phase",
                (project, run),
            )
        ]


def note_text(text):
    require(
        isinstance(text, str) and 0 < len(text.strip()) <= 2000, "Expected a short note"
    )
    return clean(text.strip())


def exchange(engine, project, args):
    with engine.connect() as db:
        init(db)
        if args.command == "import-usage":
            state = engine.read(project, args.run)
            require(args.file.stat().st_size <= 2_000_000, "Usage file too large")
            rows = json.loads(args.file.read_text())
            require(isinstance(rows, list), "Expected JSON array")
            before = db.total_changes
            for row in rows:
                require(
                    isinstance(row, dict)
                    and row.get("run") == args.run
                    and row.get("phase") in state["steps"],
                    "Wrong run or phase",
                )
                event = row.get("event")
                require(
                    isinstance(event, str) and 0 < len(event) <= 128,
                    "Unique event ID required",
                )
                pair = [row.get(k) for k in ("input_tokens", "output_tokens")]
                require(
                    all(type(n) == int and 0 <= n < 10**10 for n in pair),
                    "Invalid token count",
                )
                db.execute(
                    "INSERT OR IGNORE INTO host_usage VALUES(?,?,?,?,?,?)",
                    (project, args.run, clean(event), row["phase"], *pair),
                )
            return dict(imported=db.total_changes - before)
        if args.action == "add":
            db.execute(
                "INSERT INTO knowledge VALUES(?,?,?)",
                (project, uuid.uuid4().hex, note_text(args.note)),
            )
        if args.action == "sync":
            directory = args.directory.expanduser()
            directory.mkdir(mode=0o700, parents=True, exist_ok=True)
            for path in directory.glob("devagent-note-*.json"):
                require(
                    path.is_file()
                    and not path.is_symlink()
                    and path.stat().st_size < 24000,
                    "Unsafe note",
                )
                uid = uuid.UUID(path.stem.removeprefix("devagent-note-")).hex
                text = note_text(json.loads(path.read_text()))
                db.execute(
                    "INSERT OR IGNORE INTO knowledge VALUES(?,?,?)",
                    (project, uid, text),
                )
                require(
                    db.execute(
                        "SELECT note FROM knowledge WHERE project=? AND id=?",
                        (project, uid),
                    ).fetchone()[0]
                    == text,
                    "Conflicting note",
                )
            exported = 0
            for uid, note in db.execute(
                "SELECT id,note FROM knowledge WHERE project=?", (project,)
            ):
                path = directory / f"devagent-note-{uid}.json"
                if not path.exists():
                    with path.open("x") as out:
                        json.dump(note, out, ensure_ascii=False)
                    exported += 1
            return dict(
                exported=exported,
                total=db.execute(
                    "SELECT count(*) FROM knowledge WHERE project=?", (project,)
                ).fetchone()[0],
            )
        return [
            dict(id=k, note=v)
            for k, v in db.execute(
                "SELECT id,note FROM knowledge WHERE project=? ORDER BY rowid DESC LIMIT 100",
                (project,),
            )
        ]
