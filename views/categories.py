"""Create, rename, recolor and delete categories."""

import streamlit as st

from expense_tracker import repository
from expense_tracker.models import ValidationError
from ui_helpers import current_user, flash, get_connection

conn = get_connection()
uid = current_user().id
categories = repository.list_categories(conn, uid)

st.title("🏷️ Categories")

with st.form("add_category", clear_on_submit=True):
    c1, c2 = st.columns([4, 1])
    name = c1.text_input("New category name", max_chars=40)
    color = c2.color_picker("Color", "#4C78A8")
    if st.form_submit_button("Add category", type="primary"):
        try:
            repository.add_category(conn, uid, name, color.upper())
            flash(f"Added category '{name.strip()}'.")
            st.rerun()
        except ValidationError as exc:
            st.error(str(exc))

st.subheader("Your categories")
if not categories:
    st.info("No categories yet.")
    st.stop()

for cat in categories:
    with st.expander(f"{cat.name}"):
        with st.form(f"cat_{cat.id}"):
            c1, c2 = st.columns([4, 1])
            new_name = c1.text_input("Name", value=cat.name, max_chars=40)
            new_color = c2.color_picker("Color", cat.color)
            b1, b2, _ = st.columns([1, 1, 4])
            save = b1.form_submit_button("Save", type="primary", width="stretch")
            delete = b2.form_submit_button("Delete", width="stretch")
        if save:
            try:
                repository.update_category(conn, uid, cat.id, new_name, new_color.upper())
                flash("Category updated.")
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))
        if delete:
            try:
                repository.delete_category(conn, uid, cat.id)
                flash(f"Deleted '{cat.name}'.", "info")
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))
