"""Create a demo account and fill it with ~6 months of realistic data.

Usage:
    python scripts/seed_data.py            # account "demo" / password "demo1234"
    python scripts/seed_data.py --reset    # wipe that account's expenses & budgets first
    python scripts/seed_data.py --user alice --password s3cret-pass --months 12 --seed 7

Demo credentials are for local testing only. Don't seed a known password into a
database that holds real data.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from expense_tracker import config, db, demo  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--months", type=int, default=6, help="number of months to generate (default 6)")
    parser.add_argument("--seed", type=int, default=42, help="random seed for reproducible data")
    parser.add_argument("--reset", action="store_true", help="delete the account's expenses and budgets first")
    parser.add_argument("--user", default=demo.DEMO_USERNAME, help="account to seed (created if missing)")
    parser.add_argument("--password", default=demo.DEMO_PASSWORD, help="password used when creating the account")
    args = parser.parse_args()

    conn = db.connect()
    db.init_db(conn)

    uid, created = demo.get_or_create_user(conn, args.user, args.password)
    print(f"Created account '{args.user}' with password '{args.password}'." if created
          else f"Using existing account '{args.user}'.")

    if args.reset:
        demo.reset_user_data(conn, uid)

    n_expenses, n_budgets = demo.generate_data(conn, uid, args.months, args.seed)
    print(f"Seeded {n_expenses} expenses and {n_budgets} budgets for '{args.user}' into {config.DB_PATH}")


if __name__ == "__main__":
    main()
