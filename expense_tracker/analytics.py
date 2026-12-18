"""Spending summaries computed with SQL aggregation and pandas."""

from __future__ import annotations

import calendar
import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import List

import pandas as pd


def month_bounds(month: str) -> tuple:
    """Return (first_day, last_day) for a YYYY-MM string."""
    year, mon = map(int, month.split("-"))
    return date(year, mon, 1), date(year, mon, calendar.monthrange(year, mon)[1])


def shift_month(month: str, delta: int) -> str:
    """Move a YYYY-MM key by `delta` months (negative goes back)."""
    year, mon = map(int, month.split("-"))
    index = year * 12 + (mon - 1) + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


@dataclass(frozen=True)
class MonthSummary:
    month: str
    total_cents: int
    budget_cents: int
    transaction_count: int
    previous_total_cents: int

    @property
    def remaining_cents(self) -> int:
        return self.budget_cents - self.total_cents

    @property
    def budget_used_pct(self) -> float:
        return (self.total_cents / self.budget_cents * 100) if self.budget_cents else 0.0

    @property
    def change_vs_previous_pct(self) -> float:
        if not self.previous_total_cents:
            return 0.0
        return (self.total_cents - self.previous_total_cents) / self.previous_total_cents * 100


def _month_total(conn: sqlite3.Connection, user_id: int, month: str) -> tuple:
    start, end = month_bounds(month)
    row = conn.execute(
        "SELECT COALESCE(SUM(amount_cents), 0), COUNT(*) FROM expenses "
        "WHERE user_id = ? AND spent_on BETWEEN ? AND ?",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchone()
    return int(row[0]), int(row[1])


def month_summary(conn: sqlite3.Connection, user_id: int, month: str) -> MonthSummary:
    total, count = _month_total(conn, user_id, month)
    prev_total, _ = _month_total(conn, user_id, shift_month(month, -1))
    (budget,) = conn.execute(
        "SELECT COALESCE(SUM(b.amount_cents), 0) FROM budgets b "
        "JOIN categories c ON c.id = b.category_id WHERE c.user_id = ? AND b.month = ?",
        (user_id, month),
    ).fetchone()
    return MonthSummary(month, total, int(budget), count, prev_total)


def category_breakdown(conn: sqlite3.Connection, user_id: int, month: str) -> pd.DataFrame:
    """Spent vs. budget per category for a month.

    Columns: category, color, spent, budget, remaining, used_pct, status.
    Includes every category that has either spending or a budget that month.
    Monetary columns are in currency units (floats) for charting.
    """
    start, end = month_bounds(month)
    rows = conn.execute(
        """
        SELECT c.name AS category, c.color,
               COALESCE(s.spent, 0)  AS spent_cents,
               COALESCE(b.amount_cents, 0) AS budget_cents
        FROM categories c
        LEFT JOIN (
            SELECT category_id, SUM(amount_cents) AS spent
            FROM expenses WHERE user_id = ? AND spent_on BETWEEN ? AND ?
            GROUP BY category_id
        ) s ON s.category_id = c.id
        LEFT JOIN budgets b ON b.category_id = c.id AND b.month = ?
        WHERE c.user_id = ? AND (s.spent IS NOT NULL OR b.amount_cents IS NOT NULL)
        ORDER BY spent_cents DESC, c.name
        """,
        (user_id, start.isoformat(), end.isoformat(), month, user_id),
    ).fetchall()

    df = pd.DataFrame(
        [dict(r) for r in rows],
        columns=["category", "color", "spent_cents", "budget_cents"],
    ).astype({"spent_cents": "int64", "budget_cents": "int64"})  # keeps dtypes when empty
    df["spent"] = df["spent_cents"] / 100
    df["budget"] = df["budget_cents"] / 100
    df["remaining"] = df["budget"] - df["spent"]
    df["used_pct"] = (df["spent"] / df["budget"].where(df["budget"] > 0) * 100).round(1)
    df["status"] = [_status(s, b) for s, b in zip(df["spent_cents"], df["budget_cents"])]
    return df.drop(columns=["spent_cents", "budget_cents"])


def _status(spent: int, budget: int) -> str:
    if not budget:
        return "No budget"
    ratio = spent / budget
    if ratio > 1:
        return "Over budget"
    if ratio >= 0.8:
        return "Near limit"
    return "On track"


def daily_spending(conn: sqlite3.Connection, user_id: int, month: str) -> pd.DataFrame:
    """Daily totals for every day of the month (zeros filled) plus a cumulative column."""
    start, end = month_bounds(month)
    rows = conn.execute(
        "SELECT spent_on, SUM(amount_cents) AS cents FROM expenses "
        "WHERE user_id = ? AND spent_on BETWEEN ? AND ? GROUP BY spent_on",
        (user_id, start.isoformat(), end.isoformat()),
    ).fetchall()
    by_day = {r["spent_on"]: r["cents"] / 100 for r in rows}
    days = pd.date_range(start, end, freq="D")
    df = pd.DataFrame({"date": days})
    df["spent"] = [by_day.get(d.date().isoformat(), 0.0) for d in days]
    df["cumulative"] = df["spent"].cumsum()
    return df


def monthly_trend(
    conn: sqlite3.Connection, user_id: int, end_month: str, months: int = 6
) -> pd.DataFrame:
    """Total spending and total budget for the `months` months ending at `end_month`."""
    keys: List[str] = [shift_month(end_month, -i) for i in range(months - 1, -1, -1)]
    first_day, _ = month_bounds(keys[0])
    _, last_day = month_bounds(keys[-1])

    spent = {
        r[0]: r[1] / 100
        for r in conn.execute(
            "SELECT substr(spent_on, 1, 7) AS m, SUM(amount_cents) FROM expenses "
            "WHERE user_id = ? AND spent_on BETWEEN ? AND ? GROUP BY m",
            (user_id, first_day.isoformat(), last_day.isoformat()),
        )
    }
    budget = {
        r[0]: r[1] / 100
        for r in conn.execute(
            "SELECT b.month, SUM(b.amount_cents) FROM budgets b "
            "JOIN categories c ON c.id = b.category_id "
            "WHERE c.user_id = ? AND b.month BETWEEN ? AND ? GROUP BY b.month",
            (user_id, keys[0], keys[-1]),
        )
    }
    return pd.DataFrame(
        {
            "month": keys,
            "spent": [spent.get(k, 0.0) for k in keys],
            "budget": [budget.get(k, 0.0) for k in keys],
        }
    )


def expenses_dataframe(expenses) -> pd.DataFrame:
    """Convert a list of Expense objects to a display-friendly DataFrame."""
    return pd.DataFrame(
        [
            {
                "id": e.id,
                "date": e.spent_on,
                "category": e.category_name,
                "description": e.description,
                "amount": e.amount,
            }
            for e in expenses
        ],
        columns=["id", "date", "category", "description", "amount"],
    )
