import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from expense_tracker import auth, db, repository  # noqa: E402


@pytest.fixture(autouse=True)
def fast_hashing(monkeypatch):
    """Production uses 600k PBKDF2 iterations; tests don't need to be that slow."""
    monkeypatch.setattr(auth, "ITERATIONS", 1_000)


@pytest.fixture
def conn():
    """Fresh, empty in-memory database."""
    connection = db.connect(":memory:")
    db.init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def uid(conn):
    """Id of a registered user (who gets the default categories)."""
    return auth.create_user(conn, "alice", "correct-horse").id


@pytest.fixture
def cats(conn, uid):
    """Mapping of category name -> id for the `uid` user."""
    return {c.name: c.id for c in repository.list_categories(conn, uid)}
