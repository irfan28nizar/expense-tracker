from datetime import date, timedelta

import pytest

from expense_tracker import repository as repo
from expense_tracker.models import ValidationError

D = date(2026, 3, 15)


def test_default_categories_seeded(cats):
    assert "Groceries" in cats and len(cats) == 9


def test_add_and_list_expense(conn, uid, cats):
    eid = repo.add_expense(conn, uid, "12.50", cats["Groceries"], D, "  Milk  ")
    [e] = repo.list_expenses(conn, uid)
    assert (e.id, e.amount_cents, e.category_name, e.spent_on, e.description) == (
        eid, 1250, "Groceries", D, "Milk",
    )


@pytest.mark.parametrize("amount", [0, -5, "x"])
def test_add_expense_rejects_bad_amount(conn, uid, cats, amount):
    with pytest.raises(ValidationError):
        repo.add_expense(conn, uid, amount, cats["Groceries"], D)


def test_add_expense_rejects_future_date(conn, uid, cats):
    with pytest.raises(ValidationError):
        repo.add_expense(conn, uid, 5, cats["Groceries"], date.today() + timedelta(days=1))


def test_add_expense_rejects_unknown_category(conn, uid):
    with pytest.raises(ValidationError):
        repo.add_expense(conn, uid, 5, 9999, D)


def test_filters(conn, uid, cats):
    repo.add_expense(conn, uid, 10, cats["Groceries"], date(2026, 2, 28), "Bread")
    repo.add_expense(conn, uid, 20, cats["Transport"], date(2026, 3, 1), "Bus pass")
    repo.add_expense(conn, uid, 30, cats["Groceries"], date(2026, 3, 31), "Coffee beans")

    march = repo.list_expenses(conn, uid, date(2026, 3, 1), date(2026, 3, 31))
    assert [e.description for e in march] == ["Coffee beans", "Bus pass"]  # newest first
    assert len(repo.list_expenses(conn, uid, category_ids=[cats["Groceries"]])) == 2
    assert [e.description for e in repo.list_expenses(conn, uid, search="bus")] == ["Bus pass"]


def test_update_and_delete_expense(conn, uid, cats):
    eid = repo.add_expense(conn, uid, 10, cats["Groceries"], D)
    repo.update_expense(conn, uid, eid, 15.75, cats["Health"], D, "Vitamins")
    [e] = repo.list_expenses(conn, uid)
    assert (e.amount_cents, e.category_name, e.description) == (1575, "Health", "Vitamins")
    repo.delete_expense(conn, uid, eid)
    assert repo.list_expenses(conn, uid) == []


def test_category_crud(conn, uid):
    cid = repo.add_category(conn, uid, "Travel", "#123ABC")
    with pytest.raises(ValidationError):
        repo.add_category(conn, uid, "travel")  # case-insensitive unique
    with pytest.raises(ValidationError):
        repo.add_category(conn, uid, "   ")
    with pytest.raises(ValidationError):
        repo.add_category(conn, uid, "Pets", "red")
    repo.update_category(conn, uid, cid, "Trips", "#000000")
    assert "Trips" in [c.name for c in repo.list_categories(conn, uid)]
    repo.delete_category(conn, uid, cid)
    assert "Trips" not in [c.name for c in repo.list_categories(conn, uid)]


def test_cannot_delete_category_in_use(conn, uid, cats):
    repo.add_expense(conn, uid, 10, cats["Groceries"], D)
    with pytest.raises(ValidationError, match="used by 1"):
        repo.delete_category(conn, uid, cats["Groceries"])


def test_budget_upsert_and_remove(conn, uid, cats):
    repo.set_budget(conn, uid, cats["Groceries"], "2026-03", 400)
    repo.set_budget(conn, uid, cats["Groceries"], "2026-03", 450)  # overwrite, not duplicate
    [b] = repo.list_budgets(conn, uid, "2026-03")
    assert b.amount_cents == 45000
    repo.set_budget(conn, uid, cats["Groceries"], "2026-03", 0)  # 0 removes
    assert repo.list_budgets(conn, uid, "2026-03") == []


@pytest.mark.parametrize("month", ["2026-13", "2026-3", "March"])
def test_budget_rejects_bad_month(conn, uid, cats, month):
    with pytest.raises(ValidationError):
        repo.set_budget(conn, uid, cats["Groceries"], month, 100)


def test_copy_budgets(conn, uid, cats):
    repo.set_budget(conn, uid, cats["Groceries"], "2026-02", 400)
    repo.set_budget(conn, uid, cats["Transport"], "2026-02", 100)
    repo.set_budget(conn, uid, cats["Transport"], "2026-03", 999)
    assert repo.copy_budgets(conn, uid, "2026-02", "2026-03") == 2
    amounts = {b.category_name: b.amount_cents for b in repo.list_budgets(conn, uid, "2026-03")}
    assert amounts == {"Groceries": 40000, "Transport": 10000}
