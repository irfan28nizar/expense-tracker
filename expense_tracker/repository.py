"""CRUD operations for categories, expenses and budgets.

Every function takes an open sqlite3 connection and the id of the signed-in
user. All reads are filtered by that user and all writes check ownership, so
one account can never see or change another account's data, even with a
guessed id. All SQL uses parameter binding (no string formatting) to prevent
injection.
"""

from __future__ import annotations

import re
import sqlite3
from datetime import date
from typing import List, Optional

from .db import transaction
from .models import (
    Budget,
    Category,
    Expense,
    Number,
    ValidationError,
    to_cents,
)

_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
MAX_DESCRIPTION_LEN = 200


def _require_category(conn: sqlite3.Connection, user_id: int, category_id: int) -> None:
    owned = conn.execute(
        "SELECT 1 FROM categories WHERE id = ? AND user_id = ?", (category_id, user_id)
    ).fetchone()
    if not owned:
        raise ValidationError("Unknown category.")


def _validate_category(name: str, color: str) -> str:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Category name cannot be empty.")
    if not _HEX_COLOR.match(color or ""):
        raise ValidationError("Color must be a hex value like #1A2B3C.")
    return name


# --------------------------------------------------------------------------- #
# Categories
# --------------------------------------------------------------------------- #
def list_categories(conn: sqlite3.Connection, user_id: int) -> List[Category]:
    rows = conn.execute(
        "SELECT id, name, color FROM categories WHERE user_id = ? ORDER BY name", (user_id,)
    ).fetchall()
    return [Category(r["id"], r["name"], r["color"]) for r in rows]


def add_category(
    conn: sqlite3.Connection, user_id: int, name: str, color: str = "#7F8C8D"
) -> int:
    name = _validate_category(name, color)
    try:
        with transaction(conn):
            cur = conn.execute(
                "INSERT INTO categories (user_id, name, color) VALUES (?, ?, ?)",
                (user_id, name, color),
            )
    except sqlite3.IntegrityError:
        raise ValidationError(f"Category '{name}' already exists.") from None
    return int(cur.lastrowid)


def update_category(
    conn: sqlite3.Connection, user_id: int, category_id: int, name: str, color: str
) -> None:
    name = _validate_category(name, color)
    _require_category(conn, user_id, category_id)
    try:
        with transaction(conn):
            conn.execute(
                "UPDATE categories SET name = ?, color = ? WHERE id = ? AND user_id = ?",
                (name, color, category_id, user_id),
            )
    except sqlite3.IntegrityError:
        raise ValidationError(f"Category '{name}' already exists.") from None


def delete_category(conn: sqlite3.Connection, user_id: int, category_id: int) -> None:
    """Delete a category. Refuses if any expenses still reference it."""
    _require_category(conn, user_id, category_id)
    (in_use,) = conn.execute(
        "SELECT COUNT(*) FROM expenses WHERE category_id = ?", (category_id,)
    ).fetchone()
    if in_use:
        raise ValidationError(
            f"Category is used by {in_use} expense(s). Reassign or delete them first."
        )
    with transaction(conn):
        conn.execute(
            "DELETE FROM categories WHERE id = ? AND user_id = ?", (category_id, user_id)
        )


# --------------------------------------------------------------------------- #
# Expenses
# --------------------------------------------------------------------------- #
def _validate_expense(amount: Number, spent_on: date, description: str) -> tuple:
    cents = to_cents(amount)
    if cents <= 0:
        raise ValidationError("Amount must be greater than zero.")
    if not isinstance(spent_on, date):
        raise ValidationError("Date is required.")
    if spent_on > date.today():
        raise ValidationError("Expense date cannot be in the future.")
    description = (description or "").strip()
    if len(description) > MAX_DESCRIPTION_LEN:
        raise ValidationError(f"Description must be {MAX_DESCRIPTION_LEN} characters or fewer.")
    return cents, description


def add_expense(
    conn: sqlite3.Connection,
    user_id: int,
    amount: Number,
    category_id: int,
    spent_on: date,
    description: str = "",
) -> int:
    cents, description = _validate_expense(amount, spent_on, description)
    _require_category(conn, user_id, category_id)
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO expenses (user_id, amount_cents, category_id, spent_on, description) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, cents, category_id, spent_on.isoformat(), description),
        )
    return int(cur.lastrowid)


def update_expense(
    conn: sqlite3.Connection,
    user_id: int,
    expense_id: int,
    amount: Number,
    category_id: int,
    spent_on: date,
    description: str = "",
) -> None:
    cents, description = _validate_expense(amount, spent_on, description)
    _require_category(conn, user_id, category_id)
    with transaction(conn):
        cur = conn.execute(
            "UPDATE expenses SET amount_cents = ?, category_id = ?, spent_on = ?, "
            "description = ? WHERE id = ? AND user_id = ?",
            (cents, category_id, spent_on.isoformat(), description, expense_id, user_id),
        )
    if cur.rowcount == 0:
        raise ValidationError("Expense not found.")


def delete_expense(conn: sqlite3.Connection, user_id: int, expense_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))


def list_expenses(
    conn: sqlite3.Connection,
    user_id: int,
    start: Optional[date] = None,
    end: Optional[date] = None,
    category_ids: Optional[List[int]] = None,
    search: Optional[str] = None,
) -> List[Expense]:
    """Return expenses (newest first) filtered by inclusive date range, categories and text."""
    sql = [
        "SELECT e.id, e.amount_cents, e.category_id, c.name AS category_name,",
        "       e.spent_on, e.description",
        "FROM expenses e JOIN categories c ON c.id = e.category_id",
        "WHERE e.user_id = ?",
    ]
    params: list = [user_id]
    if start:
        sql.append("AND e.spent_on >= ?")
        params.append(start.isoformat())
    if end:
        sql.append("AND e.spent_on <= ?")
        params.append(end.isoformat())
    if category_ids:
        sql.append(f"AND e.category_id IN ({','.join('?' * len(category_ids))})")
        params.extend(category_ids)
    if search:
        sql.append("AND e.description LIKE ?")
        params.append(f"%{search.strip()}%")
    sql.append("ORDER BY e.spent_on DESC, e.id DESC")

    rows = conn.execute("\n".join(sql), params).fetchall()
    return [
        Expense(
            id=r["id"],
            amount_cents=r["amount_cents"],
            category_id=r["category_id"],
            category_name=r["category_name"],
            spent_on=date.fromisoformat(r["spent_on"]),
            description=r["description"],
        )
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Budgets (owned through their category)
# --------------------------------------------------------------------------- #
def set_budget(
    conn: sqlite3.Connection, user_id: int, category_id: int, month: str, amount: Number
) -> None:
    """Create or replace the budget for a category in a month (YYYY-MM).

    A budget of 0 removes it.
    """
    if not _MONTH.match(month or ""):
        raise ValidationError("Month must be in YYYY-MM format.")
    cents = to_cents(amount)
    if cents < 0:
        raise ValidationError("Budget cannot be negative.")
    _require_category(conn, user_id, category_id)
    with transaction(conn):
        if cents == 0:
            conn.execute(
                "DELETE FROM budgets WHERE category_id = ? AND month = ?", (category_id, month)
            )
        else:
            conn.execute(
                "INSERT INTO budgets (category_id, month, amount_cents) VALUES (?, ?, ?) "
                "ON CONFLICT(category_id, month) DO UPDATE SET amount_cents = excluded.amount_cents",
                (category_id, month, cents),
            )


def list_budgets(conn: sqlite3.Connection, user_id: int, month: str) -> List[Budget]:
    rows = conn.execute(
        "SELECT b.id, b.category_id, c.name AS category_name, b.month, b.amount_cents "
        "FROM budgets b JOIN categories c ON c.id = b.category_id "
        "WHERE c.user_id = ? AND b.month = ? ORDER BY c.name",
        (user_id, month),
    ).fetchall()
    return [
        Budget(r["id"], r["category_id"], r["category_name"], r["month"], r["amount_cents"])
        for r in rows
    ]


def copy_budgets(conn: sqlite3.Connection, user_id: int, from_month: str, to_month: str) -> int:
    """Copy the user's budgets from one month to another, overwriting. Returns rows copied."""
    if not (_MONTH.match(from_month or "") and _MONTH.match(to_month or "")):
        raise ValidationError("Month must be in YYYY-MM format.")
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO budgets (category_id, month, amount_cents) "
            "SELECT b.category_id, ?, b.amount_cents FROM budgets b "
            "JOIN categories c ON c.id = b.category_id "
            "WHERE c.user_id = ? AND b.month = ? "
            "ON CONFLICT(category_id, month) DO UPDATE SET amount_cents = excluded.amount_cents",
            (to_month, user_id, from_month),
        )
    return cur.rowcount
