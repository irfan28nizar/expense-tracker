from datetime import date

import pytest

from expense_tracker import analytics as an
from expense_tracker import auth
from expense_tracker import repository as repo
from expense_tracker.models import ValidationError

D = date(2026, 3, 15)


def test_hash_is_salted_and_verifies():
    h1, h2 = auth.hash_password("correct-horse"), auth.hash_password("correct-horse")
    assert h1 != h2  # random salt
    assert h1.startswith("pbkdf2_sha256$1000$")
    assert auth.verify_password("correct-horse", h1)
    assert not auth.verify_password("wrong-horse", h1)


@pytest.mark.parametrize("stored", ["", "garbage", "md5$1$aa$bb", "pbkdf2_sha256$x$zz$yy"])
def test_verify_rejects_malformed_hashes(stored):
    assert not auth.verify_password("anything", stored)


def test_password_not_stored_in_plain_text(conn, uid):
    (stored,) = conn.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()
    assert "correct-horse" not in stored


def test_authenticate(conn, uid):
    assert auth.authenticate(conn, "alice", "correct-horse").id == uid
    assert auth.authenticate(conn, "ALICE ", "correct-horse").id == uid  # case/space-insensitive
    assert auth.authenticate(conn, "alice", "wrong-password") is None
    assert auth.authenticate(conn, "nobody", "correct-horse") is None


def test_new_user_gets_default_categories(conn, uid):
    assert len(repo.list_categories(conn, uid)) == 9


def test_duplicate_username_rejected(conn, uid):
    with pytest.raises(ValidationError, match="taken"):
        auth.create_user(conn, "Alice", "another-pass")


@pytest.mark.parametrize(
    "username, password",
    [("ab", "long-enough"), ("bad name", "long-enough"), ("bob", "short"), ("bobby123", "BOBBY123")],
)
def test_invalid_credentials_rejected(conn, username, password):
    with pytest.raises(ValidationError):
        auth.create_user(conn, username, password)


def test_change_password(conn, uid):
    with pytest.raises(ValidationError, match="incorrect"):
        auth.change_password(conn, uid, "wrong", "brand-new-pass")
    auth.change_password(conn, uid, "correct-horse", "brand-new-pass")
    assert auth.authenticate(conn, "alice", "correct-horse") is None
    assert auth.authenticate(conn, "alice", "brand-new-pass").id == uid


# --------------------------------------------------------------------------- #
# Data isolation between accounts
# --------------------------------------------------------------------------- #
@pytest.fixture
def bob(conn):
    return auth.create_user(conn, "bob", "bobs-password").id


def test_users_cannot_see_each_others_data(conn, uid, cats, bob):
    repo.add_expense(conn, uid, 50, cats["Groceries"], D, "Alice's groceries")
    repo.set_budget(conn, uid, cats["Groceries"], "2026-03", 100)

    assert repo.list_expenses(conn, bob) == []
    assert repo.list_budgets(conn, bob, "2026-03") == []
    assert an.month_summary(conn, bob, "2026-03").total_cents == 0
    assert an.category_breakdown(conn, bob, "2026-03").empty
    assert an.monthly_trend(conn, bob, "2026-03", 1)["budget"].tolist() == [0.0]
    # Both users have a "Groceries" category, but they are distinct rows.
    bob_groceries = {c.name: c.id for c in repo.list_categories(conn, bob)}["Groceries"]
    assert bob_groceries != cats["Groceries"]


def test_users_cannot_modify_each_others_data(conn, uid, cats, bob):
    eid = repo.add_expense(conn, uid, 50, cats["Groceries"], D)

    with pytest.raises(ValidationError):  # using someone else's category
        repo.add_expense(conn, bob, 10, cats["Groceries"], D)
    with pytest.raises(ValidationError):
        repo.set_budget(conn, bob, cats["Groceries"], "2026-03", 100)
    with pytest.raises(ValidationError):
        repo.update_category(conn, bob, cats["Groceries"], "Hacked", "#000000")
    with pytest.raises(ValidationError):
        repo.delete_category(conn, bob, cats["Transport"])

    bob_cat = repo.list_categories(conn, bob)[0].id
    with pytest.raises(ValidationError, match="not found"):
        repo.update_expense(conn, bob, eid, 1, bob_cat, D)
    repo.delete_expense(conn, bob, eid)  # silently affects nothing

    [e] = repo.list_expenses(conn, uid)
    assert (e.id, e.amount_cents) == (eid, 5000)


def test_copy_budgets_only_copies_own(conn, uid, cats, bob):
    repo.set_budget(conn, uid, cats["Groceries"], "2026-02", 400)
    assert repo.copy_budgets(conn, bob, "2026-02", "2026-03") == 0
    assert repo.list_budgets(conn, uid, "2026-03") == []


def test_ensure_demo_account_is_idempotent(conn):
    from expense_tracker import demo

    assert demo.ensure_demo_account(conn) is True
    assert demo.ensure_demo_account(conn) is False
    user = auth.authenticate(conn, demo.DEMO_USERNAME, demo.DEMO_PASSWORD)
    assert user is not None
    assert len(repo.list_expenses(conn, user.id)) > 0
