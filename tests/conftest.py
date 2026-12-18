import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from expense_tracker import db, repository  # noqa: E402


@pytest.fixture
def conn():
    """Fresh in-memory database with the default categories."""
    connection = db.connect(":memory:")
    db.init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def cats(conn):
    """Mapping of category name -> id."""
    return {c.name: c.id for c in repository.list_categories(conn)}
