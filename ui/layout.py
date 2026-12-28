"""Role-aware sidebar navigation and app chrome."""

from __future__ import annotations

from typing import Dict, Optional

import streamlit as st

from auth.rbac import get_allowed_pages
from auth.session import get_current_page, logout_user, set_current_page
from config.settings import settings
from database.connection import get_db_backend_info
from services.notification_service import get_unread_count

_PAGE_ICONS: Dict[str, str] = {
    "Home Dashboard": "🏠",
    "Student Login": "🔐",
    "Student Registration": "📝",
    "Student Dashboard": "🎓",
    "Report Lost Item": "🔴",
    "Report Found Item": "🟢",
    "My Lost Reports": "📋",
    "My Found Reports": "📦",
    "AI Matching Results": "🤖",
    "Notifications": "🔔",
    "Admin Dashboard": "📊",
    "Admin Verification Panel": "🛡️",
    "Item Return Confirmation": "🤝",
    "About Project": "ℹ️",
}


def render_sidebar(user: Optional[Dict]) -> str:
    """Render sidebar branding, role-based navigation, unread badge, and DB pill."""
    with st.sidebar:
        st.markdown(f"## 🎓 {settings.app_name}")
        st.caption(settings.app_tagline)
        st.divider()

        unread = 0
        if user:
            unread = get_unread_count(user["id"])
            role_label = "Administrator" if user["role"] == "ADMIN" else "Student"
            st.markdown(f"**{user['full_name']}**")
            st.caption(f"{role_label} • {user['email']}")
            st.divider()

        allowed_pages = get_allowed_pages(user["role"] if user else None)
        current = get_current_page()
        if current not in allowed_pages:
            current = allowed_pages[0]
            set_current_page(current)

        # Keep keyed radio widget in sync with programmatic navigate_to() calls
        if st.session_state.get("nav_radio") not in allowed_pages or st.session_state.get("nav_radio") != current:
            st.session_state["nav_radio"] = current

        def _on_nav_change() -> None:
            chosen = st.session_state.get("nav_radio")
            if chosen in allowed_pages:
                st.session_state["current_page"] = chosen

        def _format_label(page_name: str) -> str:
            icon = _PAGE_ICONS.get(page_name, "•")
            if page_name == "Notifications" and unread > 0:
                return f"{icon} {page_name} ({unread})"
            return f"{icon} {page_name}"

        selected = st.radio(
            "Navigation",
            options=allowed_pages,
            key="nav_radio",
            on_change=_on_nav_change,
            format_func=_format_label,
            label_visibility="collapsed",
        )
        if selected != current:
            st.session_state["current_page"] = selected

        st.divider()
        if user:
            if st.button("🚪 Logout", use_container_width=True):
                logout_user()
                st.rerun()

        db_info = get_db_backend_info()
        st.caption(f"Database: **{db_info['backend']}**")
        return selected

