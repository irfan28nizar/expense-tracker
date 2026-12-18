# 💰 Personal Expense Tracker

A lightweight personal finance app built with **Python**, **SQLite** and **Streamlit**.
Log expenses, organise them into categories, set monthly budgets per category, and
see where your money goes on an interactive dashboard.

![Python](https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.46%2B-FF4B4B?logo=streamlit&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite&logoColor=white)
![Tests](https://img.shields.io/badge/tests-36%20passing-brightgreen)

---

## Features

| Area | What you can do |
|------|-----------------|
| **Expenses** | Add, edit and delete expenses. Filter by date range, category or description text. Export the filtered list to CSV. |
| **Categories** | Nine default categories are created on first run. Add your own, rename them and pick a colour; the colour is reused in every chart. |
| **Budgets** | Set a monthly limit per category in an editable table. Copy last month's budgets in one click. |
| **Dashboard** | Monthly KPIs (total spent, budget, remaining, number of transactions, change vs. last month). Over-budget and near-limit alerts. Charts of spending vs. budget by category, share of spending, cumulative daily spending against the budget line, and a 6-month trend. |

## Tech stack

- **Python 3.9+**
- **SQLite** (from the standard library `sqlite3`) for storage, with foreign keys, `CHECK` constraints, indexes and `UPSERT`
- **Streamlit** for the UI: multipage navigation, forms, `data_editor`, row selection
- **pandas** to shape data for the charts
- **Plotly** for the interactive charts
- **pytest** for unit tests

## Quick start

```bash
# 1. Clone and enter the project
git clone <your-repo-url> expense-tracker
cd expense-tracker

# 2. Create a virtual environment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt    # add -dev to also install pytest

# 4. (Optional) load ~6 months of demo data
python scripts/seed_data.py

# 5. Run the app
streamlit run app.py
```

Then open <http://localhost:8501>.

The database file is created on first run at `data/expenses.db`.

## Project structure

```
expense-tracker/
├── app.py                    # Streamlit entry point: page config + navigation
├── ui_helpers.py             # Streamlit-only helpers (cached DB connection, month picker, toasts)
├── views/                    # One file per page
│   ├── dashboard.py          #   KPIs, alerts, charts
│   ├── expenses.py           #   add / filter / edit / delete / export
│   ├── budgets.py            #   per-category monthly budgets
│   └── categories.py         #   manage categories and colours
├── expense_tracker/          # Core package, UI-agnostic and fully unit-tested
│   ├── config.py             #   paths, currency, default categories
│   ├── db.py                 #   connection, schema, transaction helper
│   ├── models.py             #   dataclasses, money conversion, validation error
│   ├── repository.py         #   CRUD for categories, expenses, budgets
│   └── analytics.py          #   monthly summary, breakdowns, trends
├── scripts/
│   └── seed_data.py          # Generates realistic demo data
├── tests/                    # pytest suite (in-memory SQLite)
├── data/                     # SQLite database lives here (git-ignored)
├── .streamlit/config.toml    # Theme and server settings
├── requirements.txt
└── requirements-dev.txt
```

## Architecture

```
┌──────────────────────────┐
│  Streamlit UI (views/)   │  presentation only: widgets, charts, messages
└────────────┬─────────────┘
             │ calls
┌────────────▼─────────────┐
│  expense_tracker package │  validation · CRUD · aggregation
│  repository / analytics  │  (no Streamlit imports, so it's testable)
└────────────┬─────────────┘
             │ parameterised SQL
┌────────────▼─────────────┐
│  SQLite (data/*.db)      │  constraints enforce integrity
└──────────────────────────┘
```

### Design decisions

- **Money is stored as integer cents.** Floats can't represent amounts like `0.10`
  exactly, so totals drift. Input is converted with `Decimal`, using half-up
  rounding, in `models.to_cents`.
- **Validation happens in two places.** The Python layer gives friendly error
  messages. Database constraints (`CHECK`, `UNIQUE`, `FOREIGN KEY`) still protect
  the data if something bypasses the Python layer.
- **Aggregation runs in SQL.** Monthly and per-category totals are computed with
  `SUM ... GROUP BY`, so the app doesn't load every row into Python.
- **All queries use parameter binding,** which prevents SQL injection, including
  the dynamic `IN (...)` filter.
- **Each budget is unique per category and month.** Saving uses
  `INSERT ... ON CONFLICT DO UPDATE`, so saving twice never creates duplicate rows.
- **A category in use can't be deleted.** The schema uses
  `ON DELETE RESTRICT`, and the UI explains why the delete was refused.

### Database schema

```sql
categories (id PK, name UNIQUE NOCASE, color, created_at)
expenses   (id PK, amount_cents > 0, category_id FK, spent_on DATE, description, created_at)
budgets    (id PK, category_id FK, month 'YYYY-MM', amount_cents >= 0, UNIQUE(category_id, month))
```

## Running the tests

```bash
pip install -r requirements-dev.txt
pytest
```

The tests run against an in-memory SQLite database. They cover:

- money conversion and rounding
- CRUD operations and validation rules
- filters
- budget upsert and copying
- monthly summaries, category status (`On track` / `Near limit` / `Over budget`),
  daily filling and month-boundary maths, including leap years and year rollover

## Configuration

| Environment variable | Default | Purpose |
|----------------------|---------|---------|
| `EXPENSE_DB_PATH` | `data/expenses.db` | Location of the SQLite file |
| `EXPENSE_CURRENCY` | `$` | Currency symbol shown in the UI |

Example: `EXPENSE_CURRENCY=€ streamlit run app.py`

## Demo data options

```bash
python scripts/seed_data.py --reset            # wipe expenses/budgets, then seed
python scripts/seed_data.py --months 12        # a full year of history
python scripts/seed_data.py --seed 7           # different (reproducible) random data
```

## Possible extensions

- Recurring expenses, such as rent and subscriptions
- CSV import from bank statements
- Income tracking and savings rate
- Multi-user support with authentication
- Deployment to Streamlit Community Cloud with a hosted database

## License

MIT
