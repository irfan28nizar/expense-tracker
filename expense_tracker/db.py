"""SQLite connection management and schema."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Union

from . import config

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    password_hash  TEXT    NOT NULL,
    created_at     TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT    NOT NULL COLLATE NOCASE,
    color       TEXT    NOT NULL DEFAULT '#7F8C8D',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS expenses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    category_id   INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    spent_on      TEXT    NOT NULL,              -- ISO date, YYYY-MM-DD
    description   TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_expenses_user_date ON expenses(user_id, spent_on);
CREATE INDEX IF NOT EXISTS idx_expenses_category  ON expenses(category_id);

CREATE TABLE IF NOT EXISTS budgets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    category_id   INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    month         TEXT    NOT NULL,              -- YYYY-MM
    amount_cents  INTEGER NOT NULL CHECK (amount_cents >= 0),
    UNIQUE (category_id, month)
);
"""

PathLike = Union[str, Path]


class SchemaVersionError(RuntimeError):
    """The database file was created by an incompatible version of the app."""


def connect(db_path: Optional[PathLike] = None) -> sqlite3.Connection:
    """Open a connection with foreign keys on and dict-like rows."""
    path = str(db_path or config.DB_PATH)
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create tables on a new database, or verify the schema version of an existing one."""
    (version,) = conn.execute("PRAGMA user_version").fetchone()
    has_tables = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'expenses'"
    ).fetchone()

    if has_tables and version != SCHEMA_VERSION:
        raise SchemaVersionError(
            f"Database schema v{version} is not compatible with v{SCHEMA_VERSION} "
            "(single-user databases predate accounts). Delete the database file or "
            "point EXPENSE_DB_PATH elsewhere, then re-run scripts/seed_data.py."
        )
    conn.executescript(SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on any exception."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
