"""Sign in / create account."""

import streamlit as st

from expense_tracker import auth, config, demo
from expense_tracker.models import ValidationError
from ui_helpers import flash, get_connection, sign_in

conn = get_connection()

_, center, _ = st.columns([1, 1.4, 1])
with center:
    st.title("💰 Expense Tracker")
    st.caption("Track spending, set budgets, and see where your money goes.")

    if config.DEMO_MODE:
        st.info(
            f"**Try the demo:** username `{demo.DEMO_USERNAME}`, password "
            f"`{demo.DEMO_PASSWORD}`, or create your own account.\n\n"
            "This is a public demo, and its data resets whenever the app restarts. "
            "Please don't enter real financial information.",
            icon="👋",
        )

    sign_in_tab, register_tab = st.tabs(["Sign in", "Create account"])

    with sign_in_tab:
        with st.form("sign_in"):
            username = st.text_input("Username", autocomplete="username")
            password = st.text_input("Password", type="password", autocomplete="current-password")
            if st.form_submit_button("Sign in", type="primary", width="stretch"):
                user = auth.authenticate(conn, username, password)
                if user:
                    sign_in(user)
                    flash(f"Welcome back, {user.username}!")
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")

    with register_tab:
        with st.form("register"):
            new_username = st.text_input(
                "Username", help="3–30 characters: letters, numbers, '.', '_' or '-'.",
                autocomplete="username",
            )
            new_password = st.text_input(
                "Password", type="password",
                help=f"At least {auth.MIN_PASSWORD_LEN} characters.",
                autocomplete="new-password",
            )
            confirm = st.text_input("Confirm password", type="password", autocomplete="new-password")
            if st.form_submit_button("Create account", type="primary", width="stretch"):
                if new_password != confirm:
                    st.error("Passwords do not match.")
                else:
                    try:
                        user = auth.create_user(conn, new_username, new_password)
                        sign_in(user)
                        flash(f"Account created. Welcome, {user.username}!")
                        st.rerun()
                    except ValidationError as exc:
                        st.error(str(exc))
