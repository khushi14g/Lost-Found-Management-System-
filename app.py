"""
Main Streamlit entry point for the Smart Campus Lost & Found Management System.

Run locally with:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from auth.rbac import can_access_page
from auth.session import get_current_user, init_session_state, render_flash
from config.settings import settings
from database.connection import check_db_connection, init_db
from ui.layout import render_sidebar
from ui.pages import PAGE_REGISTRY
from ui.theme import inject_theme


def _bootstrap_database() -> None:
    """Initialize database schema once per Streamlit server process."""
    init_db()


def main() -> None:
    st.set_page_config(
        page_title=f"{settings.app_name} — AI/ML",
        page_icon="🎓",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_theme()
    init_session_state()

    try:
        _bootstrap_database()
        ok, db_msg = check_db_connection()
        if not ok:
            st.error(f"Database connection error: {db_msg}")
            st.stop()
    except Exception as exc:
        st.error(f"Failed to initialize database: {exc}")
        st.info("Check your `.env` MySQL credentials or remove them to use the local SQLite fallback.")
        st.stop()

    user = get_current_user()
    selected_page = render_sidebar(user)

    role = user["role"] if user else None
    if not can_access_page(role, selected_page):
        st.error("You do not have permission to access this page.")
        st.stop()

    renderer = PAGE_REGISTRY.get(selected_page)
    if renderer is None:
        st.error(f"Page '{selected_page}' is not registered.")
        return

    render_flash()
    renderer()


if __name__ == "__main__":
    main()

