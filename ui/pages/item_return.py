"""Page 13: Item Return Confirmation (secure handover & RETURNED update)."""

from __future__ import annotations

from datetime import date

import streamlit as st

from auth.session import get_current_user, set_flash
from services.handover_service import (
    admin_update_handover_schedule,
    confirm_item_handover,
    get_approved_matches_for_handover,
    get_handover_records,
)
from ui.components.cards import render_safe_image


def render() -> None:
    user = get_current_user()
    if not user or user["role"] != "ADMIN":
        st.error("Access denied. Only Campus Administrators can confirm item handovers.")
        return

    st.title("🤝 Item Return Confirmation")
    st.caption("Verify the student's college ID and 6-character handover code before marking items RETURNED.")

    tab_pending, tab_done = st.tabs(["⏳ Ready for Handover", "✅ Completed Handovers"])

    with tab_pending:
        approved = get_approved_matches_for_handover()
        if not approved:
            st.info("No approved matches are waiting for handover right now.")
        else:
            for item in approved:
                with st.container(border=True):
                    st.markdown(f"### Match #{item['match_id']} — {item['lost_item_name']}")
                    c_img1, c_img2, c_info = st.columns([1, 1, 2])
                    with c_img1:
                        render_safe_image(item.get("lost_image_path"), caption="Lost", width=150)
                    with c_img2:
                        render_safe_image(item.get("found_image_path"), caption="Found", width=150)
                    with c_info:
                        st.markdown(f"**Owner:** {item['lost_owner_name']} (`{item['lost_owner_email']}`)")
                        st.markdown(f"**Finder:** {item['finder_name']} (`{item['finder_email']}`)")
                        st.markdown(f"**Handover Location:** {item['handover_location']}")
                        sched_txt = (
                            f"{item['scheduled_date']} • {item['scheduled_time_slot']}"
                            if item.get("scheduled_date") or item.get("scheduled_time_slot")
                            else "Not set yet"
                        )
                        st.markdown(
                            f"**Scheduled Pickup:** {sched_txt} (`{item.get('schedule_status', 'SCHEDULED')}`)"
                        )
                        st.caption(
                            f"Owner: **{item.get('owner_availability', 'PENDING')}** | "
                            f"Finder: **{item.get('finder_availability', 'PENDING')}** | "
                            f"Expected Code: `{item['handover_code']}`"
                        )

                    if item.get("reschedule_note"):
                        st.warning(f"Reschedule / Timing Note: {item['reschedule_note']}")

                    with st.expander(
                        f"🗓️ Set / Reschedule Pickup Date & Time — Match #{item['match_id']}",
                        expanded=(item.get("schedule_status") == "RESCHEDULE_REQUESTED" or not item.get("scheduled_date")),
                    ):
                        with st.form(f"sched_form_{item['match_id']}"):
                            sc1, sc2, sc3 = st.columns(3)
                            new_date = sc1.date_input(
                                "New Pickup Date *",
                                value=item.get("scheduled_date") or date.today(),
                                min_value=date.today(),
                                key=f"sdate_{item['match_id']}",
                            )
                            new_slot = sc2.text_input(
                                "New Time Slot *",
                                value=item.get("scheduled_time_slot") or "02:00 PM - 03:00 PM",
                                key=f"sslot_{item['match_id']}",
                            )
                            new_loc = sc3.text_input(
                                "Location",
                                value=item["handover_location"],
                                key=f"sloc_{item['match_id']}",
                            )
                            sched_note = st.text_input(
                                "Note for Both Students (Optional)",
                                placeholder="e.g., Updated timing as requested. Bring college ID.",
                                key=f"snote_{item['match_id']}",
                            )
                            if st.form_submit_button("Update Timing & Notify Both Students", use_container_width=True):
                                s_ok, s_msg = admin_update_handover_schedule(
                                    match_id=item["match_id"],
                                    admin_id=user["id"],
                                    scheduled_date=new_date,
                                    scheduled_time_slot=new_slot,
                                    handover_location=new_loc,
                                    note=sched_note,
                                )
                                if s_ok:
                                    set_flash("success", s_msg)
                                    st.rerun()
                                else:
                                    st.error(s_msg)

                    with st.form(f"handover_form_{item['match_id']}"):
                        f1, f2 = st.columns(2)
                        entered_code = f1.text_input("Enter Student's Handover Code *", key=f"code_{item['match_id']}")
                        final_loc = f2.text_input(
                            "Final Handover Location",
                            value=item["handover_location"],
                            key=f"loc_{item['match_id']}",
                        )
                        notes = st.text_input(
                            "Confirmation Notes",
                            placeholder="e.g., College ID verified and item handed over intact.",
                            key=f"notes_{item['match_id']}",
                        )
                        submitted = st.form_submit_button("✅ Confirm Item Returned", type="primary", use_container_width=True)

                    if submitted:
                        ok, msg = confirm_item_handover(
                            match_id=item["match_id"],
                            admin_id=user["id"],
                            entered_code=entered_code,
                            handover_location=final_loc,
                            handover_notes=notes,
                        )
                        if ok:
                            set_flash("success", msg)
                            st.rerun()
                        else:
                            st.error(msg)

    with tab_done:
        records = get_handover_records()
        if not records:
            st.info("No completed handovers recorded yet.")
        else:
            for r in records:
                with st.container(border=True):
                    ts = r["handed_over_at"].strftime("%Y-%m-%d %H:%M") if r.get("handed_over_at") else ""
                    st.markdown(f"**Match #{r['match_id']} — {r['lost_item_name']}** ✅ Returned on {ts}")
                    st.caption(
                        f"Owner: {r['owner_name']} | Finder: {r['finder_name']} | "
                        f"Location: {r['handover_location']} | Confirmed by: {r['confirmed_by']}"
                    )
                    if r["handover_notes"]:
                        st.write(r["handover_notes"])

