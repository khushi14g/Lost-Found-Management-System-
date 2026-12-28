"""Registry mapping all 14 navigation page names to their render callables."""

from __future__ import annotations

from typing import Callable, Dict

from ui.pages import (
    about,
    admin_dashboard,
    admin_verification,
    ai_matching_results,
    home,
    item_return,
    login,
    my_found_reports,
    my_lost_reports,
    notifications,
    register,
    report_found,
    report_lost,
    student_dashboard,
)

PAGE_REGISTRY: Dict[str, Callable[[], None]] = {
    "Home Dashboard": home.render,
    "Student Registration": register.render,
    "Student Login": login.render,
    "Student Dashboard": student_dashboard.render,
    "Report Lost Item": report_lost.render,
    "Report Found Item": report_found.render,
    "My Lost Reports": my_lost_reports.render,
    "My Found Reports": my_found_reports.render,
    "AI Matching Results": ai_matching_results.render,
    "Notifications": notifications.render,
    "Admin Dashboard": admin_dashboard.render,
    "Admin Verification Panel": admin_verification.render,
    "Item Return Confirmation": item_return.render,
    "About Project": about.render,
}

__all__ = ["PAGE_REGISTRY"]
