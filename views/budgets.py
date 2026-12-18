"""Set monthly budgets per category."""

import pandas as pd
import streamlit as st

from expense_tracker import analytics, repository
from expense_tracker.analytics import shift_month
from expense_tracker.models import ValidationError, to_cents
from ui_helpers import current_user, flash, get_connection, money, month_label, month_picker

conn = get_connection()
uid = current_user().id
month = month_picker()
categories = repository.list_categories(conn, uid)

st.title(f"🎯 Budgets · {month_label(month)}")
st.caption("Set a monthly limit for each category. Leave a value at 0 for no budget.")

budgets = {b.category_id: b.amount_cents for b in repository.list_budgets(conn, uid, month)}
spent = analytics.category_breakdown(conn, uid, month).set_index("category")["spent"].to_dict()

table = pd.DataFrame(
    {
        "category_id": [c.id for c in categories],
        "Category": [c.name for c in categories],
        "Budget": [budgets.get(c.id, 0) / 100 for c in categories],
        "Spent so far": [spent.get(c.name, 0.0) for c in categories],
    }
)

edited = st.data_editor(
    table,
    hide_index=True,
    width="stretch",
    disabled=["Category", "Spent so far"],
    column_order=["Category", "Budget", "Spent so far"],
    column_config={
        "Budget": st.column_config.NumberColumn(min_value=0.0, step=10.0, format="%.2f"),
        "Spent so far": st.column_config.NumberColumn(format="%.2f"),
    },
    key=f"budget_editor_{month}",
)

total_budget = to_cents(float(edited["Budget"].fillna(0).sum()))
st.metric("Total monthly budget", money(total_budget))

c1, c2, _ = st.columns([1, 2, 3])
if c1.button("Save budgets", type="primary", width="stretch"):
    try:
        changed = 0
        for row in edited.itertuples(index=False):
            new_cents = to_cents(row.Budget or 0)
            if new_cents != budgets.get(row.category_id, 0):
                repository.set_budget(conn, uid, int(row.category_id), month, row.Budget or 0)
                changed += 1
        flash(f"Saved {changed} budget change(s)." if changed else "No changes to save.",
              "success" if changed else "info")
        st.rerun()
    except ValidationError as exc:
        st.error(str(exc))

previous = shift_month(month, -1)
if c2.button(f"Copy budgets from {month_label(previous)}", width="stretch"):
    copied = repository.copy_budgets(conn, uid, previous, month)
    flash(f"Copied {copied} budget(s) from {month_label(previous)}." if copied
          else f"No budgets found in {month_label(previous)}.", "success" if copied else "info")
    st.rerun()
