import hashlib
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def uid():
    return uuid.uuid4().hex

def now():
    return int(time.time())

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

@contextmanager
def connection():
    if os.getenv("DATABASE_URL"):
        from .postgres import Postgres
        adapter = Postgres(os.environ["DATABASE_URL"])
        with adapter.db:
            yield adapter
        return
    path = Path(os.getenv("STUDENTOS_DB", str(ROOT / "var/studentos.db")))
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            yield db
    finally:
        db.close()

def migrate():
    with connection() as db:
        if not os.getenv("DATABASE_URL"):
            db.execute("PRAGMA journal_mode=WAL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS migrations(name TEXT PRIMARY KEY)")
        for file in sorted((ROOT / "migrations").glob("*.sql")):
            if db.execute("SELECT 1 FROM migrations WHERE name=?", (file.name,)).fetchone():
                continue
            for statement in file.read_text().split(";"):
                if statement.strip():
                    db.execute(statement)
            db.execute("INSERT INTO migrations VALUES(?)", (file.name,))

def audit(db, actor, action, target):
    db.execute("INSERT INTO audit VALUES(?,?,?,?,?)", (uid(), actor, action, target, now()))
