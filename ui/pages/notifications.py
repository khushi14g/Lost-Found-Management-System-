"""Page 10: In-App Notifications."""

from __future__ import annotations

import streamlit as st

from auth.session import get_current_user, set_flash
from services.notification_service import (
    get_user_notifications,
    mark_all_as_read,
    mark_as_read,
)


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to view your notifications.")
        return

    st.title("🔔 Notifications")
    st.caption("All alerts are stored permanently in the database.")

    c1, c2 = st.columns([3, 1])
    unread_only = c1.checkbox("Show unread notifications only", value=False)
    if c2.button("✓ Mark All Read", use_container_width=True):
        updated = mark_all_as_read(user["id"])
        set_flash("success", f"Marked {updated} notification(s) as read.")
        st.rerun()

    notifs = get_user_notifications(user["id"], unread_only=unread_only)
    if not notifs:
        st.info("No notifications to display.")
        return

    for n in notifs:
        with st.container(border=True):
            left, right = st.columns([5, 1])
            with left:
                marker = "🔵 **NEW**" if not n["is_read"] else "⚪ Read"
                ts = n["created_at"].strftime("%Y-%m-%d %H:%M") if n.get("created_at") else ""
                st.markdown(f"{marker} | **{n['title']}**")
                if ts:
                    st.caption(ts)
                st.write(n["message"])
                if n.get("match_id"):
                    st.caption(f"Related Match ID: #{n['match_id']} • Type: {n['notification_type']}")
            with right:
                if not n["is_read"]:
                    if st.button("Mark Read", key=f"read_notif_{n['id']}", use_container_width=True):
                        mark_as_read(n["id"], user["id"])
                        st.rerun()

