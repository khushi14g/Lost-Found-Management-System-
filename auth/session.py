"""
Streamlit session state management with automatic idle timeout checks.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import streamlit as st

from config.settings import settings

_SESSION_USER_KEY = "auth_user"
_SESSION_LAST_ACTIVE_KEY = "auth_last_active"
_SESSION_PAGE_KEY = "current_page"
_SESSION_FLASH_KEY = "flash_message"


def init_session_state() -> None:
    """Ensure required Streamlit session keys always exist."""
    if _SESSION_USER_KEY not in st.session_state:
        st.session_state[_SESSION_USER_KEY] = None
    if _SESSION_LAST_ACTIVE_KEY not in st.session_state:
        st.session_state[_SESSION_LAST_ACTIVE_KEY] = None
    if _SESSION_PAGE_KEY not in st.session_state:
        st.session_state[_SESSION_PAGE_KEY] = "Home Dashboard"
    if _SESSION_FLASH_KEY not in st.session_state:
        st.session_state[_SESSION_FLASH_KEY] = None


def set_flash(kind: str, message: str) -> None:
    """Queue a one-shot status message that survives `st.rerun()`."""
    init_session_state()
    st.session_state[_SESSION_FLASH_KEY] = (kind, message)


def render_flash() -> None:
    """Render and clear any queued one-shot status message."""
    init_session_state()
    flash = st.session_state.get(_SESSION_FLASH_KEY)
    if not flash:
        return
    kind, message = flash
    st.session_state[_SESSION_FLASH_KEY] = None
    if kind == "success":
        st.success(message)
    elif kind == "error":
        st.error(message)
    elif kind == "warning":
        st.warning(message)
    else:
        st.info(message)


def login_user(user_dict: Dict[str, Any]) -> None:
    """Store authenticated user metadata (never password_hash!) in session."""
    safe_user = {
        "id": user_dict["id"],
        "full_name": user_dict["full_name"],
        "email": user_dict["email"],
        "role": user_dict["role"],
        "student_id": user_dict.get("student_id"),
        "department": user_dict.get("department"),
        "phone": user_dict.get("phone"),
    }
    target = "Admin Dashboard" if safe_user["role"] == "ADMIN" else "Student Dashboard"
    st.session_state[_SESSION_USER_KEY] = safe_user
    st.session_state[_SESSION_LAST_ACTIVE_KEY] = datetime.now(timezone.utc).isoformat()
    st.session_state[_SESSION_PAGE_KEY] = target


def logout_user() -> None:
    """Clear user session safely and return to Home Dashboard."""
    st.session_state[_SESSION_USER_KEY] = None
    st.session_state[_SESSION_LAST_ACTIVE_KEY] = None
    st.session_state[_SESSION_PAGE_KEY] = "Home Dashboard"


def is_session_expired() -> bool:
    """Return True if the active session exceeded `session_timeout_minutes`."""
    raw_ts = st.session_state.get(_SESSION_LAST_ACTIVE_KEY)
    if not raw_ts:
        return False
    try:
        last_active = datetime.fromisoformat(raw_ts)
    except ValueError:
        return True
    timeout = timedelta(minutes=settings.session_timeout_minutes)
    return datetime.now(timezone.utc) - last_active > timeout


def get_current_user() -> Optional[Dict[str, Any]]:
    """Return the logged-in user dictionary, or None if logged out / expired."""
    init_session_state()
    user = st.session_state.get(_SESSION_USER_KEY)
    if user is None:
        return None
    if is_session_expired():
        logout_user()
        st.warning("Your session expired due to inactivity. Please log in again.")
        return None
    st.session_state[_SESSION_LAST_ACTIVE_KEY] = datetime.now(timezone.utc).isoformat()
    return user


def is_authenticated() -> bool:
    """Return True if a valid user is currently logged in."""
    return get_current_user() is not None


def navigate_to(page_name: str) -> None:
    """Programmatically navigate to another page and rerun."""
    init_session_state()
    st.session_state[_SESSION_PAGE_KEY] = page_name
    st.rerun()


def get_current_page() -> str:
    init_session_state()
    return st.session_state[_SESSION_PAGE_KEY]


def set_current_page(page_name: str) -> None:
    init_session_state()
    st.session_state[_SESSION_PAGE_KEY] = page_name

