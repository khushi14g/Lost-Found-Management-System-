"""Page 9: AI Matching Results (privacy-safe for Students, full view for Admins)."""

from __future__ import annotations

import streamlit as st

from auth.session import get_current_user, set_flash
from config.settings import MATCH_STATUSES, settings
from ml_engine.image_matcher import get_image_backend_info
from services.handover_service import student_respond_handover_schedule
from services.matching_service import (
    get_matches,
    get_matches_for_student,
    rematch_all_open_items,
)
from services.verification_service import (
    get_verification_history,
    student_submit_verification_response,
)
from ui.components.cards import render_match_card


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to view AI Matching Results.")
        return

    is_admin = user["role"] == "ADMIN"
    img_info = get_image_backend_info()

    st.title("🤖 AI Matching Results")
    st.caption(f"Active Image Matching Backend: **{img_info['label']}**")

    if is_admin:
        c1, c2, c3 = st.columns([1.4, 1.4, 1.2])
        status_filter = c1.selectbox("Filter by Status", options=["ALL"] + list(MATCH_STATUSES))
        min_pct = c2.slider("Minimum Similarity (%)", min_value=0, max_value=100, value=int(settings.match_min_threshold * 100), step=5)
        use_images = c3.checkbox("Include Image Similarity", value=True)
        if c3.button("🔄 Re-run AI Matching", type="primary", use_container_width=True):
            with st.spinner("Comparing all active Lost & Found reports..."):
                created = rematch_all_open_items(min_threshold=min_pct / 100.0, use_images=use_images)
            set_flash("success", f"AI matching complete! {created} new potential match(es) added.")
            st.rerun()

        matches = get_matches(
            status=status_filter,
            min_score=min_pct / 100.0,
            include_private=True,
        )
        st.caption(f"Showing **{len(matches)}** match candidate(s)")
        if not matches:
            st.info("No matches found for the selected filters.")
            return

        for m in matches:
            render_match_card(m, show_contacts=True, show_clue=True)
    else:
        st.info(
            "For privacy and fairness, potential AI matches are reviewed by the Campus Admin first. "
            "Below you will see matches where Admin requested extra verification or approved handover."
        )
        matches = get_matches_for_student(user["id"])
        if not matches:
            st.info("No Admin-shared match updates yet. You will receive a notification as soon as an Admin reviews a match.")
            return

        for m in matches:
            allow_contact = m["status"] in {"APPROVED", "HANDOVER_COMPLETED"}
            is_owner = m["lost_item"]["user_id"] == user["id"]
            render_match_card(m, show_contacts=allow_contact, show_clue=is_owner)

            if allow_contact and m.get("handover"):
                h = m["handover"]
                sched_parts = []
                if h.get("scheduled_date"):
                    sched_parts.append(f"Date: **{h['scheduled_date']}**")
                if h.get("scheduled_time_slot"):
                    sched_parts.append(f"Time: **{h['scheduled_time_slot']}**")
                sched_line = (" | " + " | ".join(sched_parts)) if sched_parts else ""
                st.success(
                    f"🤝 **Handover Approved ({h.get('schedule_status', 'SCHEDULED')})** — "
                    f"Location: **{h['handover_location']}**{sched_line} | "
                    f"Code: **`{h['handover_code']}`**"
                )
                st.caption(
                    f"Owner Availability: **{h.get('owner_availability', 'PENDING')}** | "
                    f"Finder Availability: **{h.get('finder_availability', 'PENDING')}**"
                )
                if h.get("reschedule_note"):
                    st.warning(f"🗓️ Timing Note: {h['reschedule_note']}")

                if m["status"] == "APPROVED":
                    ac1, ac2 = st.columns(2)
                    with ac1:
                        if st.button(
                            "✅ I'm Free at This Timing",
                            key=f"free_{m['id']}",
                            type="primary",
                            use_container_width=True,
                        ):
                            a_ok, a_msg = student_respond_handover_schedule(m["id"], user["id"], "AVAILABLE")
                            if a_ok:
                                set_flash("success", a_msg)
                                st.rerun()
                            else:
                                st.error(a_msg)
                    with ac2:
                        with st.expander("⏰ Not Free? Request Reschedule"):
                            with st.form(f"resched_form_{m['id']}"):
                                pref_note = st.text_area(
                                    "Preferred Date/Time & Reason",
                                    placeholder="e.g., Lab exam at 2 PM — free tomorrow 11:30 AM - 12:30 PM.",
                                    key=f"pref_{m['id']}",
                                )
                                if st.form_submit_button("Send Reschedule Request", use_container_width=True):
                                    r_ok, r_msg = student_respond_handover_schedule(
                                        m["id"], user["id"], "NOT_FREE", preferred_note=pref_note
                                    )
                                    if r_ok:
                                        set_flash("success", r_msg)
                                        st.rerun()
                                    else:
                                        st.error(r_msg)

            history = get_verification_history(m["id"])
            if history:
                with st.expander(f"Verification History (Match #{m['id']})"):
                    for h in history:
                        st.markdown(f"- **[{h['decision']}]** {h['actor_name']}: {h['notes']}")

            if m["status"] == "NEEDS_MORE_INFO" and is_owner:
                with st.form(f"student_reply_{m['id']}"):
                    reply = st.text_area(
                        "Respond to Admin's Verification Request",
                        placeholder="Provide ownership proof (markings, contents, purchase details, stickers)...",
                        key=f"reply_text_{m['id']}",
                    )
                    if st.form_submit_button("Submit Verification Response", type="primary"):
                        ok, msg = student_submit_verification_response(m["id"], user["id"], reply)
                        if ok:
                            set_flash("success", msg)
                            st.rerun()
                        else:
                            st.error(msg)

