"""Create a demo account and fill it with ~6 months of realistic data.

Usage:
    python scripts/seed_data.py            # account "demo" / password "demo1234"
    python scripts/seed_data.py --reset    # wipe that account's expenses & budgets first
    python scripts/seed_data.py --user alice --password s3cret-pass --months 12 --seed 7

Demo credentials are for local testing only. Don't seed a known password into a
database that is exposed to other people.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from expense_tracker import auth, config, db, repository  # noqa: E402
from expense_tracker.analytics import month_bounds, shift_month  # noqa: E402
from expense_tracker.models import month_key  # noqa: E402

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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--months", type=int, default=6, help="number of months to generate (default 6)")
    parser.add_argument("--seed", type=int, default=42, help="random seed for reproducible data")
    parser.add_argument("--reset", action="store_true", help="delete the account's expenses and budgets first")
    parser.add_argument("--user", default="demo", help="account to seed (created if missing)")
    parser.add_argument("--password", default="demo1234", help="password used when creating the account")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    conn = db.connect()
    db.init_db(conn)

    row = conn.execute("SELECT id FROM users WHERE username = ?", (args.user,)).fetchone()
    if row:
        uid = row["id"]
        print(f"Using existing account '{args.user}'.")
    else:
        uid = auth.create_user(conn, args.user, args.password).id
        print(f"Created account '{args.user}' with password '{args.password}'.")

    if args.reset:
        with db.transaction(conn):
            conn.execute("DELETE FROM expenses WHERE user_id = ?", (uid,))
            conn.execute(
                "DELETE FROM budgets WHERE category_id IN "
                "(SELECT id FROM categories WHERE user_id = ?)",
                (uid,),
            )

    cat_ids = {c.name: c.id for c in repository.list_categories(conn, uid)}
    today = date.today()
    current = month_key(today)
    n_expenses = n_budgets = 0

    for offset in range(args.months - 1, -1, -1):
        month = shift_month(current, -offset)
        first, last = month_bounds(month)
        last = min(last, today)
        days = (last - first).days + 1

        for name, (budget, items) in PROFILE.items():
            if name not in cat_ids:
                continue
            repository.set_budget(conn, uid, cat_ids[name], month, budget)
            n_budgets += 1
            for desc, lo, hi, per_month in items:
                # Scale expected count for a partial current month.
                expected = per_month * days / 30
                count = int(expected) + (1 if rng.random() < expected % 1 else 0)
                for _ in range(count):
                    spent_on = first + timedelta(days=rng.randrange(days))
                    amount = round(rng.uniform(lo, hi), 2)
                    repository.add_expense(conn, uid, amount, cat_ids[name], spent_on, desc)
                    n_expenses += 1

    print(f"Seeded {n_expenses} expenses and {n_budgets} budgets for '{args.user}' into {config.DB_PATH}")


if __name__ == "__main__":
    main()
