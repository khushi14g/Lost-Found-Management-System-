"""Pure-Python Streamlit status badge helpers (zero HTML/CSS)."""

from __future__ import annotations

_STATUS_STYLE = {
    "OPEN": ("blue", "Open"),
    "AVAILABLE": ("blue", "Available"),
    "POTENTIAL_MATCH": ("violet", "Potential Match"),
    "PENDING": ("orange", "Pending Admin Review"),
    "UNDER_VERIFICATION": ("orange", "Under Verification"),
    "NEEDS_MORE_INFO": ("orange", "Needs More Info"),
    "APPROVED": ("green", "Approved"),
    "APPROVED_FOR_HANDOVER": ("green", "Approved for Handover"),
    "RETURNED": ("green", "Returned"),
    "HANDOVER_COMPLETED": ("green", "Handover Completed"),
    "REJECTED": ("red", "Rejected"),
    "CLOSED": ("gray", "Closed"),
}


def status_badge(status: str) -> str:
    """Return a native Streamlit Markdown colored badge (no HTML)."""
    color, label = _STATUS_STYLE.get(
        status, ("gray", status.replace("_", " ").title())
    )
    return f":{color}-badge[{label}]"


def score_badge(score: float) -> str:
    """Return a native Streamlit Markdown similarity percentage badge."""
    pct = int(round(score * 100))
    if score >= 0.75:
        color = "green"
    elif score >= 0.55:
        color = "blue"
    else:
        color = "orange"
    return f":{color}-badge[{pct}% Similarity]"


def role_badge(role: str) -> str:
    color = "violet" if role == "ADMIN" else "blue"
    return f":{color}-badge[{role.title()}]"
