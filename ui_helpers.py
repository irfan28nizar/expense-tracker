"""Streamlit-specific helpers shared by every page (kept out of the core package)."""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import List

import streamlit as st

from expense_tracker import config, db, demo
from expense_tracker.analytics import shift_month
from expense_tracker.auth import User
from expense_tracker.models import format_money, month_key


@st.cache_resource
def get_connection() -> sqlite3.Connection:
    """One shared SQLite connection per server process, schema initialised once."""
    conn = db.connect()
    db.init_db(conn)
    if config.DEMO_MODE:
        demo.ensure_demo_account(conn)
    return conn


def current_user() -> User:
    """The signed-in user. app.py only routes to data pages when one exists."""
    user = st.session_state.get("user")
    if user is None:
        st.stop()
    return user


def sign_in(user: User) -> None:
    st.session_state.clear()  # drop any state left from a previous account
    st.session_state["user"] = user


def sign_out() -> None:
    st.session_state.clear()


def money(cents: int) -> str:
    return format_money(cents, config.CURRENCY_SYMBOL)


def money_units(amount: float) -> str:
    return format_money(round(amount * 100), config.CURRENCY_SYMBOL)


def month_options(count: int = 24) -> List[str]:
    """The current month followed by the previous `count - 1` months."""
    current = month_key(date.today())
    return [shift_month(current, -i) for i in range(count)]


def month_label(month: str) -> str:
    year, mon = map(int, month.split("-"))
    return date(year, mon, 1).strftime("%B %Y")


def month_picker(label: str = "Month", key: str = "selected_month") -> str:
    """Sidebar month selector whose value is shared across pages via session state."""
    options = month_options()
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]
    return st.sidebar.selectbox(label, options, format_func=month_label, key=key)


def flash(message: str, kind: str = "success") -> None:
    """Queue a toast that survives the st.rerun() following a form submission."""
    st.session_state["_flash"] = (message, kind)


def show_flash() -> None:
    item = st.session_state.pop("_flash", None)
    if item:
        message, kind = item
        icon = {"success": "✅", "error": "⚠️", "info": "ℹ️"}.get(kind, "ℹ️")
        st.toast(message, icon=icon)
