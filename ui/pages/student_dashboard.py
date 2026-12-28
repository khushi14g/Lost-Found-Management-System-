"""Page 4: Student Dashboard."""

from __future__ import annotations

import streamlit as st

from auth.session import get_current_user, navigate_to
from services.analytics_service import get_student_stats
from services.matching_service import get_matches_for_student
from services.notification_service import get_user_notifications
from services.report_service import get_found_items, get_lost_items
from ui.components.badges import status_badge
from ui.components.cards import render_kpi_card


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to view your Student Dashboard.")
        if st.button("Go to Login"):
            navigate_to("Student Login")
        return

    st.title(f"🎓 Welcome, {user['full_name']}")
    st.caption(f"Student ID: {user.get('student_id') or 'N/A'} | Department: {user.get('department') or 'N/A'}")

    stats = get_student_stats(user["id"])
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("My Lost Reports", stats["my_lost"], "Items you reported lost", "")
    with c2:
        render_kpi_card("My Found Reports", stats["my_found"], "Items you helped log", "teal")
    with c3:
        render_kpi_card("Items Returned", stats["my_returned"], "Safely recovered", "emerald")
    with c4:
        render_kpi_card(
            "Unread Alerts",
            stats["unread_notifs"],
            f"{stats['action_needed']} verification action(s)",
            "amber" if stats["action_needed"] else "",
        )

    if stats["action_needed"] > 0:
        st.warning(
            f"Admin requested additional verification for **{stats['action_needed']}** item(s). "
            "Open **AI Matching Results** to respond."
        )

    st.write("")
    q1, q2, q3 = st.columns(3)
    with q1:
        if st.button("🔴 Report Lost Item", type="primary", use_container_width=True):
            navigate_to("Report Lost Item")
    with q2:
        if st.button("🟢 Report Found Item", use_container_width=True):
            navigate_to("Report Found Item")
    with q3:
        if st.button("🤖 View Verified / Pending Info Matches", use_container_width=True):
            navigate_to("AI Matching Results")

    st.divider()
    col_left, col_right = st.columns(2)

    with col_left:
        st.markdown("### My Recent Lost Reports")
        lost = get_lost_items(user_id=user["id"], include_clue=False)[:5]
        if not lost:
            st.info("You haven't reported any lost items yet.")
        else:
            for item in lost:
                st.markdown(
                    f"**#{item['id']} {item['item_name']}** ({item['lost_location']}) {status_badge(item['status'])}"
                )

        st.markdown("### My Recent Found Reports")
        found = get_found_items(user_id=user["id"])[:5]
        if not found:
            st.info("You haven't reported any found items yet.")
        else:
            for item in found:
                st.markdown(
                    f"**#{item['id']} {item['item_name']}** ({item['found_location']}) {status_badge(item['status'])}"
                )

    with col_right:
        st.markdown("### Active Match Updates")
        matches = get_matches_for_student(user["id"])[:4]
        if not matches:
            st.info("No admin-shared match updates yet. You will be notified after Admin review.")
        else:
            for m in matches:
                st.markdown(
                    f"**Match #{m['id']}** — {m['lost_item']['item_name']} {status_badge(m['status'])}"
                )
                if m["status"] == "APPROVED" and m.get("handover"):
                    h = m["handover"]
                    sched = ""
                    if h.get("scheduled_date"):
                        sched += f" | {h['scheduled_date']}"
                    if h.get("scheduled_time_slot"):
                        sched += f" ({h['scheduled_time_slot']})"
                    st.caption(
                        f"Handover at **{h['handover_location']}**{sched} | Code: `{h['handover_code']}`"
                    )

        st.markdown("### Recent Notifications")
        notifs = get_user_notifications(user["id"], limit=4)
        if not notifs:
            st.info("No notifications yet.")
        else:
            for n in notifs:
                dot = "🔵" if not n["is_read"] else "⚪"
                st.markdown(f"{dot} **{n['title']}** — {n['message'][:90]}...")

