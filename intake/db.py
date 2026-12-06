"""SQLite persistence (stands in for the planned PostgreSQL + S3 stores).

The audit_log table is append-only: triggers abort any UPDATE or DELETE (NFR-04).
"""
import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS matters (
    matter_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    created_by TEXT NOT NULL,
    report_md TEXT,
    attorney_decision TEXT,
    attorney_user TEXT,
    attorney_note TEXT,
    decided_at TEXT
);
CREATE TABLE IF NOT EXISTS documents (
    matter_id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    file_name TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    text TEXT NOT NULL,
    PRIMARY KEY (matter_id, doc_id)
);
CREATE TABLE IF NOT EXISTS facts (
    fact_id TEXT PRIMARY KEY,
    matter_id TEXT NOT NULL,
    category TEXT NOT NULL,
    value TEXT NOT NULL,
    raw_text TEXT,
    doc_id TEXT,
    page INTEGER,
    line_range TEXT,
    confidence REAL,
    source_type TEXT NOT NULL,
    review_state TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS flags (
    flag_id TEXT PRIMARY KEY,
    matter_id TEXT NOT NULL,
    flag_type TEXT NOT NULL,
    severity TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    affected_fact_ids TEXT NOT NULL,
    status TEXT NOT NULL,
    resolved_by TEXT,
    resolution_note TEXT
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    matter_id TEXT,
    user_id TEXT NOT NULL,
    event TEXT NOT NULL,
    entity_id TEXT,
    prior_value TEXT,
    new_value TEXT,
    detail TEXT
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'audit_log is append-only'); END;
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class Database:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def run(self, sql: str, params: tuple = ()):
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        return cur

    def all(self, sql: str, params: tuple = ()) -> list:
        return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple = ()):
        row = self.conn.execute(sql, params).fetchone()
        return dict(row) if row else None
