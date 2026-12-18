"""CRUD operations for categories, expenses and budgets.

Every function takes an open sqlite3 connection as its first argument, which
keeps the module stateless and easy to test against an in-memory database.
All SQL uses parameter binding (no string formatting) to prevent injection.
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


# --------------------------------------------------------------------------- #
# Categories
# --------------------------------------------------------------------------- #
def list_categories(conn: sqlite3.Connection) -> List[Category]:
    rows = conn.execute("SELECT id, name, color FROM categories ORDER BY name").fetchall()
    return [Category(r["id"], r["name"], r["color"]) for r in rows]


def add_category(conn: sqlite3.Connection, name: str, color: str = "#7F8C8D") -> int:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Category name cannot be empty.")
    if not _HEX_COLOR.match(color):
        raise ValidationError("Color must be a hex value like #1A2B3C.")
    try:
        with transaction(conn):
            cur = conn.execute(
                "INSERT INTO categories (name, color) VALUES (?, ?)", (name, color)
            )
    except sqlite3.IntegrityError:
        raise ValidationError(f"Category '{name}' already exists.") from None
    return int(cur.lastrowid)


def update_category(conn: sqlite3.Connection, category_id: int, name: str, color: str) -> None:
    name = (name or "").strip()
    if not name:
        raise ValidationError("Category name cannot be empty.")
    if not _HEX_COLOR.match(color):
        raise ValidationError("Color must be a hex value like #1A2B3C.")
    try:
        with transaction(conn):
            conn.execute(
                "UPDATE categories SET name = ?, color = ? WHERE id = ?",
                (name, color, category_id),
            )
    except sqlite3.IntegrityError:
        raise ValidationError(f"Category '{name}' already exists.") from None


def delete_category(conn: sqlite3.Connection, category_id: int) -> None:
    """Delete a category. Refuses if any expenses still reference it."""
    (in_use,) = conn.execute(
        "SELECT COUNT(*) FROM expenses WHERE category_id = ?", (category_id,)
    ).fetchone()
    if in_use:
        raise ValidationError(
            f"Category is used by {in_use} expense(s). Reassign or delete them first."
        )
    with transaction(conn):
        conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))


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
    amount: Number,
    category_id: int,
    spent_on: date,
    description: str = "",
) -> int:
    cents, description = _validate_expense(amount, spent_on, description)
    try:
        with transaction(conn):
            cur = conn.execute(
                "INSERT INTO expenses (amount_cents, category_id, spent_on, description) "
                "VALUES (?, ?, ?, ?)",
                (cents, category_id, spent_on.isoformat(), description),
            )
    except sqlite3.IntegrityError:
        raise ValidationError("Unknown category.") from None
    return int(cur.lastrowid)


def update_expense(
    conn: sqlite3.Connection,
    expense_id: int,
    amount: Number,
    category_id: int,
    spent_on: date,
    description: str = "",
) -> None:
    cents, description = _validate_expense(amount, spent_on, description)
    try:
        with transaction(conn):
            conn.execute(
                "UPDATE expenses SET amount_cents = ?, category_id = ?, spent_on = ?, "
                "description = ? WHERE id = ?",
                (cents, category_id, spent_on.isoformat(), description, expense_id),
            )
    except sqlite3.IntegrityError:
        raise ValidationError("Unknown category.") from None


def delete_expense(conn: sqlite3.Connection, expense_id: int) -> None:
    with transaction(conn):
        conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))


def list_expenses(
    conn: sqlite3.Connection,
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
        "WHERE 1 = 1",
    ]
    params: list = []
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
# Budgets
# --------------------------------------------------------------------------- #
def set_budget(conn: sqlite3.Connection, category_id: int, month: str, amount: Number) -> None:
    """Create or replace the budget for a category in a month (YYYY-MM).

    A budget of 0 removes it.
    """
    if not _MONTH.match(month or ""):
        raise ValidationError("Month must be in YYYY-MM format.")
    cents = to_cents(amount)
    if cents < 0:
        raise ValidationError("Budget cannot be negative.")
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


def list_budgets(conn: sqlite3.Connection, month: str) -> List[Budget]:
    rows = conn.execute(
        "SELECT b.id, b.category_id, c.name AS category_name, b.month, b.amount_cents "
        "FROM budgets b JOIN categories c ON c.id = b.category_id "
        "WHERE b.month = ? ORDER BY c.name",
        (month,),
    ).fetchall()
    return [
        Budget(r["id"], r["category_id"], r["category_name"], r["month"], r["amount_cents"])
        for r in rows
    ]


def copy_budgets(conn: sqlite3.Connection, from_month: str, to_month: str) -> int:
    """Copy all budgets from one month to another, overwriting. Returns rows copied."""
    with transaction(conn):
        cur = conn.execute(
            "INSERT INTO budgets (category_id, month, amount_cents) "
            "SELECT category_id, ?, amount_cents FROM budgets WHERE month = ? "
            "ON CONFLICT(category_id, month) DO UPDATE SET amount_cents = excluded.amount_cents",
            (to_month, from_month),
        )
    return cur.rowcount
