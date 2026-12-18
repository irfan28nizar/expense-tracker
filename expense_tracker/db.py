"""SQLite connection management and schema."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Union

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    color       TEXT    NOT NULL DEFAULT '#7F8C8D',
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS expenses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    category_id   INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
    spent_on      TEXT    NOT NULL,              -- ISO date, YYYY-MM-DD
    description   TEXT    NOT NULL DEFAULT '',
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_expenses_spent_on  ON expenses(spent_on);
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


def connect(db_path: Optional[PathLike] = None) -> sqlite3.Connection:
    """Open a connection with foreign keys on and dict-like rows."""
    path = str(db_path or config.DB_PATH)
    if path != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection, seed_categories: bool = True) -> None:
    """Create tables if needed and insert default categories on first run."""
    conn.executescript(SCHEMA)
    if seed_categories:
        (count,) = conn.execute("SELECT COUNT(*) FROM categories").fetchone()
        if count == 0:
            conn.executemany(
                "INSERT INTO categories (name, color) VALUES (?, ?)",
                config.DEFAULT_CATEGORIES,
            )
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
