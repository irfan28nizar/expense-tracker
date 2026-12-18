"""Demo account with realistic generated data.

Used by scripts/seed_data.py, and by the app itself when EXPENSE_DEMO_MODE is
enabled (e.g. on a public deployment, where the database starts empty).
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from typing import Tuple

from . import auth, repository
from .analytics import month_bounds, shift_month
from .db import transaction
from .models import month_key

DEMO_USERNAME = "demo"
DEMO_PASSWORD = "demo1234"

# category -> (monthly budget, list of (description, min, max, expected count per month))
PROFILE = {
    "Food & Dining": (350, [("Lunch", 9, 18, 10), ("Dinner out", 25, 70, 3), ("Coffee", 3, 6, 12)]),
    "Groceries": (450, [("Supermarket", 40, 120, 5), ("Farmers market", 15, 40, 2)]),
    "Transport": (180, [("Fuel", 35, 60, 3), ("Metro card", 30, 30, 1), ("Ride share", 8, 25, 3)]),
    "Housing": (1500, [("Rent", 1450, 1450, 1)]),
    "Utilities": (220, [("Electricity", 60, 110, 1), ("Internet", 50, 50, 1), ("Phone", 35, 35, 1)]),
    "Entertainment": (120, [("Streaming", 15, 15, 1), ("Cinema", 12, 30, 1), ("Concert", 40, 90, 0.4)]),
    "Shopping": (200, [("Clothes", 25, 90, 1.5), ("Electronics", 30, 250, 0.4), ("Home goods", 15, 60, 1)]),
    "Health": (100, [("Pharmacy", 8, 35, 1), ("Gym membership", 40, 40, 1)]),
}


def get_or_create_user(conn: sqlite3.Connection, username: str, password: str) -> Tuple[int, bool]:
    """Return (user_id, created)."""
    row = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
    if row:
        return row["id"], False
    return auth.create_user(conn, username, password).id, True


def reset_user_data(conn: sqlite3.Connection, user_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
        conn.execute(
            "DELETE FROM budgets WHERE category_id IN (SELECT id FROM categories WHERE user_id = ?)",
            (user_id,),
        )


def generate_data(
    conn: sqlite3.Connection, user_id: int, months: int = 6, seed: int = 42
) -> Tuple[int, int]:
    """Add `months` months of budgets and expenses ending today. Returns (expenses, budgets)."""
    rng = random.Random(seed)
    cat_ids = {c.name: c.id for c in repository.list_categories(conn, user_id)}
    today = date.today()
    current = month_key(today)
    n_expenses = n_budgets = 0

    for offset in range(months - 1, -1, -1):
        month = shift_month(current, -offset)
        first, last = month_bounds(month)
        last = min(last, today)
        days = (last - first).days + 1

        for name, (budget, items) in PROFILE.items():
            if name not in cat_ids:
                continue
            repository.set_budget(conn, user_id, cat_ids[name], month, budget)
            n_budgets += 1
            for desc, lo, hi, per_month in items:
                # Scale expected count for a partial current month.
                expected = per_month * days / 30
                count = int(expected) + (1 if rng.random() < expected % 1 else 0)
                for _ in range(count):
                    spent_on = first + timedelta(days=rng.randrange(days))
                    amount = round(rng.uniform(lo, hi), 2)
                    repository.add_expense(conn, user_id, amount, cat_ids[name], spent_on, desc)
                    n_expenses += 1
    return n_expenses, n_budgets


def ensure_demo_account(conn: sqlite3.Connection) -> bool:
    """Create the demo account with data if it doesn't exist. Returns True if created."""
    user_id, created = get_or_create_user(conn, DEMO_USERNAME, DEMO_PASSWORD)
    if created:
        generate_data(conn, user_id)
    return created
