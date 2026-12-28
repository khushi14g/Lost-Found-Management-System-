"""Page 12: Admin Verification Panel (mandatory human review of AI matches)."""

from __future__ import annotations

from datetime import date

import streamlit as st

from auth.session import get_current_user, set_flash
from config.settings import CAMPUS_LOCATIONS
from services.matching_service import get_matches
from services.verification_service import (
    admin_approve_match,
    admin_reject_match,
    admin_request_more_info,
    get_verification_history,
)
from ui.components.cards import render_match_card


def render() -> None:
    user = get_current_user()
    if not user or user["role"] != "ADMIN":
        st.error("Access denied. Only Campus Administrators can verify matches.")
        return

    st.title("🛡️ Admin Verification Panel")
    st.caption(
        "Review AI-suggested Lost & Found matches, check private ownership clues, "
        "and approve, reject, or request additional verification before notifying students."
    )

    status_filter = st.selectbox(
        "Show matches with status",
        options=["PENDING", "NEEDS_MORE_INFO", "APPROVED", "REJECTED", "HANDOVER_COMPLETED", "ALL"],
        index=0,
    )

    matches = get_matches(status=status_filter, min_score=0.0, include_private=True)
    if not matches:
        st.info(f"No matches currently in status **{status_filter}**.")
        return

    st.caption(f"Reviewing **{len(matches)}** match(es)")
    for m in matches:
        render_match_card(m, show_contacts=True, show_clue=True)

        history = get_verification_history(m["id"])
        if history:
            with st.expander(f"📜 Audit Trail — Match #{m['id']} ({len(history)} entries)"):
                for h in history:
                    ts = h["created_at"].strftime("%Y-%m-%d %H:%M") if h.get("created_at") else ""
                    st.markdown(f"- **{ts} [{h['decision']}]** ({h['actor_role']}: {h['actor_name']}): {h['notes']}")

        if m["status"] in {"PENDING", "NEEDS_MORE_INFO", "REJECTED"}:
            with st.expander(f"⚖️ Take Verification Action — Match #{m['id']}", expanded=(m["status"] in {"PENDING", "NEEDS_MORE_INFO"})):
                notes = st.text_area(
                    "Admin Review Notes / Verification Question",
                    placeholder="For approval/rejection: note your reason. For more info: write a specific question for the owner.",
                    key=f"ver_notes_{m['id']}",
                )
                sc1, sc2, sc3 = st.columns(3)
                handover_loc = sc1.selectbox(
                    "Handover Location (used if Approved)",
                    options=["Campus Security / Lost & Found Desk"] + list(CAMPUS_LOCATIONS),
                    key=f"ver_loc_{m['id']}",
                )
                scheduled_date = sc2.date_input(
                    "Pickup Date",
                    value=date.today(),
                    min_value=date.today(),
                    key=f"ver_date_{m['id']}",
                )
                scheduled_time_slot = sc3.selectbox(
                    "Pickup Time Slot",
                    options=[
                        "10:00 AM - 11:00 AM",
                        "11:30 AM - 12:30 PM",
                        "02:00 PM - 03:00 PM",
                        "03:30 PM - 04:30 PM",
                        "04:30 PM - 05:30 PM",
                    ],
                    key=f"ver_slot_{m['id']}",
                )
                b1, b2, b3 = st.columns(3)
                with b1:
                    if st.button("✅ Approve Match", key=f"approve_{m['id']}", type="primary", use_container_width=True):
                        ok, msg = admin_approve_match(
                            m["id"],
                            user["id"],
                            notes=notes,
                            handover_location=handover_loc,
                            scheduled_date=scheduled_date,
                            scheduled_time_slot=scheduled_time_slot,
                        )
                        if ok:
                            set_flash("success", msg)
                            st.rerun()
                        else:
                            st.error(msg)
                with b2:
                    if st.button("❓ Request More Info", key=f"info_{m['id']}", use_container_width=True):
                        ok, msg = admin_request_more_info(m["id"], user["id"], question=notes)
                        if ok:
                            set_flash("success", msg)
                            st.rerun()
                        else:
                            st.error(msg)
                with b3:
                    if st.button("❌ Reject Match", key=f"reject_{m['id']}", use_container_width=True):
                        ok, msg = admin_reject_match(m["id"], user["id"], notes=notes)
                        if ok:
                            set_flash("info", msg)
                            st.rerun()
                        else:
                            st.error(msg)
        elif m["status"] == "APPROVED" and m.get("handover"):
            st.success(
                f"Approved for handover at **{m['handover']['handover_location']}**. "
                f"Code: **`{m['handover']['handover_code']}`**. "
                "Complete return on **Item Return Confirmation** page."
            )

