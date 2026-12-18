from datetime import date, timedelta

import pytest

from expense_tracker import repository as repo
from expense_tracker.models import ValidationError

D = date(2026, 3, 15)


def test_default_categories_seeded(cats):
    assert "Groceries" in cats and len(cats) == 9


def test_add_and_list_expense(conn, cats):
    eid = repo.add_expense(conn, "12.50", cats["Groceries"], D, "  Milk  ")
    [e] = repo.list_expenses(conn)
    assert (e.id, e.amount_cents, e.category_name, e.spent_on, e.description) == (
        eid, 1250, "Groceries", D, "Milk",
    )


@pytest.mark.parametrize("amount", [0, -5, "x"])
def test_add_expense_rejects_bad_amount(conn, cats, amount):
    with pytest.raises(ValidationError):
        repo.add_expense(conn, amount, cats["Groceries"], D)


def test_add_expense_rejects_future_date(conn, cats):
    with pytest.raises(ValidationError):
        repo.add_expense(conn, 5, cats["Groceries"], date.today() + timedelta(days=1))


def test_add_expense_rejects_unknown_category(conn):
    with pytest.raises(ValidationError):
        repo.add_expense(conn, 5, 9999, D)


def test_filters(conn, cats):
    repo.add_expense(conn, 10, cats["Groceries"], date(2026, 2, 28), "Bread")
    repo.add_expense(conn, 20, cats["Transport"], date(2026, 3, 1), "Bus pass")
    repo.add_expense(conn, 30, cats["Groceries"], date(2026, 3, 31), "Coffee beans")

    march = repo.list_expenses(conn, date(2026, 3, 1), date(2026, 3, 31))
    assert [e.description for e in march] == ["Coffee beans", "Bus pass"]  # newest first
    assert len(repo.list_expenses(conn, category_ids=[cats["Groceries"]])) == 2
    assert [e.description for e in repo.list_expenses(conn, search="bus")] == ["Bus pass"]


def test_update_and_delete_expense(conn, cats):
    eid = repo.add_expense(conn, 10, cats["Groceries"], D)
    repo.update_expense(conn, eid, 15.75, cats["Health"], D, "Vitamins")
    [e] = repo.list_expenses(conn)
    assert (e.amount_cents, e.category_name, e.description) == (1575, "Health", "Vitamins")
    repo.delete_expense(conn, eid)
    assert repo.list_expenses(conn) == []


def test_category_crud(conn):
    cid = repo.add_category(conn, "Travel", "#123ABC")
    with pytest.raises(ValidationError):
        repo.add_category(conn, "travel")  # case-insensitive unique
    with pytest.raises(ValidationError):
        repo.add_category(conn, "   ")
    with pytest.raises(ValidationError):
        repo.add_category(conn, "Pets", "red")
    repo.update_category(conn, cid, "Trips", "#000000")
    assert "Trips" in [c.name for c in repo.list_categories(conn)]
    repo.delete_category(conn, cid)
    assert "Trips" not in [c.name for c in repo.list_categories(conn)]


def test_cannot_delete_category_in_use(conn, cats):
    repo.add_expense(conn, 10, cats["Groceries"], D)
    with pytest.raises(ValidationError, match="used by 1"):
        repo.delete_category(conn, cats["Groceries"])


def test_budget_upsert_and_remove(conn, cats):
    repo.set_budget(conn, cats["Groceries"], "2026-03", 400)
    repo.set_budget(conn, cats["Groceries"], "2026-03", 450)  # overwrite, not duplicate
    [b] = repo.list_budgets(conn, "2026-03")
    assert b.amount_cents == 45000
    repo.set_budget(conn, cats["Groceries"], "2026-03", 0)  # 0 removes
    assert repo.list_budgets(conn, "2026-03") == []


@pytest.mark.parametrize("month", ["2026-13", "2026-3", "March"])
def test_budget_rejects_bad_month(conn, cats, month):
    with pytest.raises(ValidationError):
        repo.set_budget(conn, cats["Groceries"], month, 100)


def test_copy_budgets(conn, cats):
    repo.set_budget(conn, cats["Groceries"], "2026-02", 400)
    repo.set_budget(conn, cats["Transport"], "2026-02", 100)
    repo.set_budget(conn, cats["Transport"], "2026-03", 999)
    assert repo.copy_budgets(conn, "2026-02", "2026-03") == 2
    amounts = {b.category_name: b.amount_cents for b in repo.list_budgets(conn, "2026-03")}
    assert amounts == {"Groceries": 40000, "Transport": 10000}
