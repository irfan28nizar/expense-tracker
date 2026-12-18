"""Add, browse, filter, edit, delete and export expenses."""

from datetime import date

import streamlit as st

from expense_tracker import analytics, repository
from expense_tracker.analytics import month_bounds
from expense_tracker.models import ValidationError, month_key
from ui_helpers import current_user, flash, get_connection, money, money_units

conn = get_connection()
uid = current_user().id
categories = repository.list_categories(conn, uid)
cat_by_id = {c.id: c for c in categories}

st.title("💸 Expenses")

if not categories:
    st.warning("Create a category first on the **Categories** page.")
    st.stop()

# ---- Add expense -----------------------------------------------------------
with st.expander("➕ Add an expense", expanded=True):
    with st.form("add_expense", clear_on_submit=True):
        c1, c2, c3 = st.columns([1, 1, 1])
        amount = c1.number_input("Amount", min_value=0.0, step=1.0, format="%.2f")
        category_id = c2.selectbox(
            "Category", list(cat_by_id), format_func=lambda i: cat_by_id[i].name
        )
        spent_on = c3.date_input("Date", value=date.today(), max_value=date.today())
        description = st.text_input(
            "Description", max_chars=repository.MAX_DESCRIPTION_LEN, placeholder="e.g. Lunch with team"
        )
        if st.form_submit_button("Add expense", type="primary"):
            try:
                repository.add_expense(conn, uid, amount, category_id, spent_on, description)
                flash(f"Added {money_units(amount)} to {cat_by_id[category_id].name}.")
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))

# ---- Filters ---------------------------------------------------------------
st.subheader("Browse")
first_of_month, _ = month_bounds(month_key(date.today()))
f1, f2, f3 = st.columns([2, 2, 2])
date_range = f1.date_input("Date range", value=(first_of_month, date.today()), max_value=date.today())
selected_cats = f2.multiselect(
    "Categories", list(cat_by_id), format_func=lambda i: cat_by_id[i].name, placeholder="All"
)
search = f3.text_input("Search description", placeholder="e.g. coffee")

# date_input returns a 1-tuple while the user is still picking the end date.
if isinstance(date_range, (tuple, list)):
    start = date_range[0]
    end = date_range[1] if len(date_range) > 1 else date_range[0]
else:
    start = end = date_range

expenses = repository.list_expenses(conn, uid, start, end, selected_cats or None, search or None)
df = analytics.expenses_dataframe(expenses)

m1, m2, m3 = st.columns(3)
total_cents = sum(e.amount_cents for e in expenses)
m1.metric("Total", money(total_cents))
m2.metric("Transactions", len(expenses))
m3.metric("Average", money(total_cents // len(expenses)) if expenses else "—")

if df.empty:
    st.info("No expenses match these filters.")
    st.stop()

st.caption("Select a row to edit or delete it.")
event = st.dataframe(
    df,
    hide_index=True,
    width="stretch",
    on_select="rerun",
    selection_mode="single-row",
    column_order=["date", "category", "description", "amount"],
    column_config={
        "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
        "category": "Category",
        "description": "Description",
        "amount": st.column_config.NumberColumn("Amount", format="%.2f"),
    },
)

st.download_button(
    "⬇️ Export to CSV",
    df.drop(columns=["id"]).to_csv(index=False).encode("utf-8"),
    file_name=f"expenses_{start}_{end}.csv",
    mime="text/csv",
)

# ---- Edit / delete selected ------------------------------------------------
selected_rows = event.selection.rows
if selected_rows:
    exp = expenses[selected_rows[0]]
    st.subheader("Edit expense")
    with st.form(f"edit_{exp.id}"):
        e1, e2, e3 = st.columns(3)
        new_amount = e1.number_input("Amount", min_value=0.0, step=1.0, format="%.2f", value=exp.amount)
        ids = list(cat_by_id)
        new_cat = e2.selectbox(
            "Category", ids, index=ids.index(exp.category_id), format_func=lambda i: cat_by_id[i].name
        )
        new_date = e3.date_input("Date", value=exp.spent_on, max_value=date.today())
        new_desc = st.text_input("Description", value=exp.description, max_chars=repository.MAX_DESCRIPTION_LEN)
        b1, b2, _ = st.columns([1, 1, 4])
        save = b1.form_submit_button("Save", type="primary", width="stretch")
        delete = b2.form_submit_button("Delete", width="stretch")
    if save:
        try:
            repository.update_expense(conn, uid, exp.id, new_amount, new_cat, new_date, new_desc)
            flash("Expense updated.")
            st.rerun()
        except ValidationError as exc:
            st.error(str(exc))
    if delete:
        repository.delete_expense(conn, uid, exp.id)
        flash("Expense deleted.", "info")
        st.rerun()
