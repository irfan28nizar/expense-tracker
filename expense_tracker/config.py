"""Application configuration."""

from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Override with the EXPENSE_DB_PATH environment variable (e.g. for tests or demos).
DB_PATH = Path(os.environ.get("EXPENSE_DB_PATH", PROJECT_ROOT / "data" / "expenses.db"))

CURRENCY_SYMBOL = os.environ.get("EXPENSE_CURRENCY", "$")

# Public demo deployments: auto-create the demo account and show its login on the
# sign-in page. Off by default so a private install never gets a known password.
DEMO_MODE = os.environ.get("EXPENSE_DEMO_MODE", "").strip().lower() in {"1", "true", "yes", "on"}

DEFAULT_CATEGORIES = [
    ("Food & Dining", "#E4572E"),
    ("Groceries", "#F3A712"),
    ("Transport", "#29335C"),
    ("Housing", "#669BBC"),
    ("Utilities", "#A8C686"),
    ("Entertainment", "#8E44AD"),
    ("Shopping", "#D81E5B"),
    ("Health", "#2A9D8F"),
    ("Other", "#7F8C8D"),
]
