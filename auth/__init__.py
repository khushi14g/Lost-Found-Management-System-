"""Authentication & Authorization package."""

from auth.rbac import can_access_page, can_view_private_contact, get_allowed_pages
from auth.security import generate_handover_code, hash_password, verify_password
from auth.session import (
    get_current_page,
    get_current_user,
    init_session_state,
    is_authenticated,
    login_user,
    logout_user,
    navigate_to,
    render_flash,
    set_current_page,
    set_flash,
)

__all__ = [
    "hash_password",
    "verify_password",
    "generate_handover_code",
    "init_session_state",
    "login_user",
    "logout_user",
    "get_current_user",
    "is_authenticated",
    "navigate_to",
    "get_current_page",
    "set_current_page",
    "set_flash",
    "render_flash",
    "get_allowed_pages",
    "can_access_page",
    "can_view_private_contact",
]
