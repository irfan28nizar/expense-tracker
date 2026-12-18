from datetime import date

import pytest

from expense_tracker import analytics as an
from expense_tracker import repository as repo


@pytest.mark.parametrize(
    "month, delta, expected",
    [("2026-03", -1, "2026-02"), ("2026-01", -1, "2025-12"), ("2025-12", 1, "2026-01"), ("2026-03", -14, "2025-01")],
)
def test_shift_month(month, delta, expected):
    assert an.shift_month(month, delta) == expected


def test_month_bounds_leap_year():
    assert an.month_bounds("2024-02") == (date(2024, 2, 1), date(2024, 2, 29))


@pytest.fixture
def populated(conn, uid, cats):
    repo.add_expense(conn, uid, 100, cats["Groceries"], date(2026, 2, 10))
    repo.add_expense(conn, uid, 50, cats["Groceries"], date(2026, 3, 1))
    repo.add_expense(conn, uid, 30, cats["Groceries"], date(2026, 3, 31))
    repo.add_expense(conn, uid, 120, cats["Transport"], date(2026, 3, 15))
    repo.set_budget(conn, uid, cats["Groceries"], "2026-03", 100)
    repo.set_budget(conn, uid, cats["Transport"], "2026-03", 100)
    repo.set_budget(conn, uid, cats["Health"], "2026-03", 50)
    return conn


def test_month_summary(populated, uid):
    s = an.month_summary(populated, uid, "2026-03")
    assert s.total_cents == 20000
    assert s.transaction_count == 3
    assert s.budget_cents == 25000
    assert s.remaining_cents == 5000
    assert s.budget_used_pct == pytest.approx(80.0)
    assert s.previous_total_cents == 10000
    assert s.change_vs_previous_pct == pytest.approx(100.0)


def test_month_summary_empty(conn, uid):
    s = an.month_summary(conn, uid, "2026-03")
    assert (s.total_cents, s.budget_used_pct, s.change_vs_previous_pct) == (0, 0.0, 0.0)


def test_category_breakdown(populated, uid):
    df = an.category_breakdown(populated, uid, "2026-03").set_index("category")
    assert list(df.index) == ["Transport", "Groceries", "Health"]  # sorted by spent desc
    assert df.loc["Transport", "status"] == "Over budget"
    assert df.loc["Groceries", "status"] == "Near limit"   # 80 / 100
    assert df.loc["Health", "status"] == "On track"       # budget, no spend
    assert df.loc["Transport", "remaining"] == pytest.approx(-20.0)
    assert "Shopping" not in df.index                     # no spend and no budget


def test_category_breakdown_without_budget(conn, uid, cats):
    repo.add_expense(conn, uid, 10, cats["Other"], date(2026, 3, 5))
    df = an.category_breakdown(conn, uid, "2026-03")
    assert df.iloc[0]["status"] == "No budget"


def test_daily_spending_fills_every_day(populated, uid):
    df = an.daily_spending(populated, uid, "2026-03")
    assert len(df) == 31
    assert df["spent"].sum() == pytest.approx(200.0)
    assert df["cumulative"].iloc[-1] == pytest.approx(200.0)
    assert df.loc[df["date"] == "2026-03-15", "spent"].item() == pytest.approx(120.0)


def test_monthly_trend(populated, uid):
    df = an.monthly_trend(populated, uid, "2026-03", months=3)
    assert list(df["month"]) == ["2026-01", "2026-02", "2026-03"]
    assert list(df["spent"]) == [0.0, 100.0, 200.0]
    assert list(df["budget"]) == [0.0, 0.0, 250.0]
