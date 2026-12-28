"""Page 6: Report Found Item."""

from __future__ import annotations

from datetime import date

import streamlit as st

from auth.session import get_current_user, navigate_to, set_flash
from config.settings import CAMPUS_LOCATIONS, ITEM_CATEGORIES
from services.report_service import create_found_item
from utils.file_utils import save_uploaded_image

_CUSTODY_OPTIONS = [
    "Campus Security / Lost & Found Desk",
    "Central Library Help Desk",
    "Canteen Manager Counter",
    "Department Office",
    "Gym Reception Desk",
    "With Finder (Safe Custody)",
]


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to report a found item.")
        return

    st.title("🟢 Report Found Item")
    st.caption(
        "Thank you for helping a fellow student! Our AI/ML engine will automatically compare "
        "this item against all open Lost Item reports and notify the Campus Admin."
    )

    uploader_nonce = st.session_state.get("found_uploader_nonce", 0)
    uploaded_file = st.file_uploader(
        "Upload Found Item Image (Recommended, JPG/PNG/WEBP)",
        type=["jpg", "jpeg", "png", "webp"],
        key=f"found_img_uploader_{uploader_nonce}",
    )
    if uploaded_file is not None:
        st.image(uploaded_file, caption="Live Image Preview", width=220)

    with st.form("report_found_form"):
        c1, c2 = st.columns(2)
        item_name = c1.text_input("Item Name *", placeholder="e.g., Blue Insulated Steel Bottle")
        category = c2.selectbox("Category *", options=list(ITEM_CATEGORIES))

        c3, c4 = st.columns(2)
        brand = c3.text_input("Brand (if visible)", placeholder="e.g., Milton, Wildcraft, Apple")
        colour = c4.text_input("Colour", placeholder="e.g., Blue, Black, Brown")

        c5, c6 = st.columns(2)
        found_location = c5.selectbox("Found Location *", options=list(CAMPUS_LOCATIONS))
        found_date = c6.date_input("Date Found *", value=date.today(), max_value=date.today())

        current_custody = st.selectbox("Where is the item currently kept?", options=_CUSTODY_OPTIONS)
        description = st.text_area(
            "Visible Description *",
            placeholder="Describe visible traits (avoid posting sensitive contents such as full ID numbers).",
            height=110,
        )

        submitted = st.form_submit_button("Submit Found Report & Run AI Match", type="primary", use_container_width=True)

    if submitted:
        image_path = None
        if uploaded_file is not None:
            saved_path, err = save_uploaded_image(
                filename=uploaded_file.name,
                file_bytes=uploaded_file.getvalue(),
                report_type="found",
            )
            if err:
                st.error(err)
                return
            image_path = saved_path

        with st.spinner("Saving report and running AI matching against Lost reports..."):
            item, matches, msg = create_found_item(
                user_id=user["id"],
                item_name=item_name,
                category=category,
                brand=brand,
                colour=colour,
                description=description,
                found_location=found_location,
                found_date=found_date,
                current_custody=current_custody,
                image_path=image_path,
                run_matching=True,
            )

        if item:
            st.session_state["found_uploader_nonce"] = uploader_nonce + 1
            if matches:
                set_flash(
                    "success",
                    f"{msg} (Report ID: #{item['id']}). AI flagged {len(matches)} potential match(es) "
                    "and notified the Campus Admin for ownership verification.",
                )
            else:
                set_flash(
                    "success",
                    f"{msg} (Report ID: #{item['id']}). No matching Lost reports yet — future "
                    "Lost reports will be compared automatically.",
                )
            navigate_to("My Found Reports")
        else:
            st.error(msg)

