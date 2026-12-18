"""Streamlit entry point.

Run with:  streamlit run app.py

Visitors who aren't signed in only get the login page; every data page is
registered only after sign-in, so it can't be opened by URL beforehand.
"""

import streamlit as st

from ui_helpers import get_connection, show_flash, sign_out

st.set_page_config(page_title="Expense Tracker", page_icon="💰", layout="wide")

# Initialise the database (cached) before any page renders.
get_connection()

user = st.session_state.get("user")

if user is None:
    navigation = st.navigation(
        [st.Page("views/login.py", title="Sign in", icon="🔐", default=True)],
        position="hidden",
    )
else:
    navigation = st.navigation(
        {
            "Money": [
                st.Page("views/dashboard.py", title="Dashboard", icon="📊", default=True),
                st.Page("views/expenses.py", title="Expenses", icon="💸"),
                st.Page("views/budgets.py", title="Budgets", icon="🎯"),
                st.Page("views/categories.py", title="Categories", icon="🏷️"),
            ],
            "Account": [st.Page("views/account.py", title="Account", icon="👤")],
        }
    )
    with st.sidebar:
        st.markdown(f"Signed in as **{user.username}**")
        if st.button("Sign out", icon="🚪", width="stretch"):
            sign_out()
            st.rerun()
        st.divider()

st.sidebar.caption("Personal Expense Tracker · SQLite + Streamlit")
show_flash()
navigation.run()
