"""
Role-Based Access Control (RBAC) and privacy guard rules.

Strict privacy guarantees:
- Only ADMINs can access Admin Dashboard, Verification Panel, and Item Return Confirmation.
- Private contact details (email/phone/student_id) of another student are NEVER
  exposed unless the viewer is ADMIN OR the match is APPROVED / HANDOVER_COMPLETED
  and the viewer is one of the two involved students.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

PUBLIC_PAGES: Tuple[str, ...] = (
    "Home Dashboard",
    "Student Login",
    "Student Registration",
    "About Project",
)

STUDENT_PAGES: Tuple[str, ...] = (
    "Home Dashboard",
    "Student Dashboard",
    "Report Lost Item",
    "Report Found Item",
    "My Lost Reports",
    "My Found Reports",
    "AI Matching Results",
    "Notifications",
    "About Project",
)

ADMIN_PAGES: Tuple[str, ...] = (
    "Home Dashboard",
    "Admin Dashboard",
    "Admin Verification Panel",
    "AI Matching Results",
    "Item Return Confirmation",
    "Notifications",
    "Report Lost Item",
    "Report Found Item",
    "About Project",
)

_APPROVED_CONTACT_STATUSES = {"APPROVED", "HANDOVER_COMPLETED"}


def get_allowed_pages(role: Optional[str]) -> List[str]:
    """Return ordered list of navigation pages visible to the given role."""
    if role == "ADMIN":
        return list(ADMIN_PAGES)
    if role == "STUDENT":
        return list(STUDENT_PAGES)
    return list(PUBLIC_PAGES)


def can_access_page(role: Optional[str], page_name: str) -> bool:
    """Check whether a role is authorized to open a page."""
    return page_name in get_allowed_pages(role)


def can_view_private_contact(
    viewer_id: int,
    viewer_role: str,
    lost_owner_id: int,
    found_owner_id: int,
    match_status: str,
) -> bool:
    """
    Decide if viewer is authorized to see the counterparty's contact details.
    """
    if viewer_role == "ADMIN":
        return True
    if match_status not in _APPROVED_CONTACT_STATUSES:
        return False
    return viewer_id in {lost_owner_id, found_owner_id}

