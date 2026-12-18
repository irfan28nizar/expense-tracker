"""Streamlit entry point.

Run with:  streamlit run app.py
"""

import streamlit as st

from ui_helpers import get_connection, show_flash

st.set_page_config(page_title="Expense Tracker", page_icon="💰", layout="wide")

# Initialise the database (cached) before any page renders.
get_connection()

pages = [
    st.Page("views/dashboard.py", title="Dashboard", icon="📊", default=True),
    st.Page("views/expenses.py", title="Expenses", icon="💸"),
    st.Page("views/budgets.py", title="Budgets", icon="🎯"),
    st.Page("views/categories.py", title="Categories", icon="🏷️"),
]

navigation = st.navigation(pages)
st.sidebar.caption("Personal Expense Tracker · SQLite + Streamlit")
show_flash()
navigation.run()
