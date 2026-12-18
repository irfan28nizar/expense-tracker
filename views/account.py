"""Account settings: change password."""

import streamlit as st

from expense_tracker import auth
from expense_tracker.models import ValidationError
from ui_helpers import current_user, flash, get_connection

conn = get_connection()
user = current_user()

st.title("👤 Account")
st.write(f"Signed in as **{user.username}**.")

st.subheader("Change password")
with st.form("change_password", clear_on_submit=True):
    current = st.text_input("Current password", type="password", autocomplete="current-password")
    new = st.text_input(
        "New password", type="password", autocomplete="new-password",
        help=f"At least {auth.MIN_PASSWORD_LEN} characters.",
    )
    confirm = st.text_input("Confirm new password", type="password", autocomplete="new-password")
    if st.form_submit_button("Update password", type="primary"):
        if new != confirm:
            st.error("New passwords do not match.")
        else:
            try:
                auth.change_password(conn, user.id, current, new)
                flash("Password updated.")
                st.rerun()
            except ValidationError as exc:
                st.error(str(exc))
