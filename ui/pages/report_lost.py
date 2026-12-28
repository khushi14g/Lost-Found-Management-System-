"""Page 5: Report Lost Item."""

from __future__ import annotations

from datetime import date

import streamlit as st

from auth.session import get_current_user, navigate_to, set_flash
from config.settings import CAMPUS_LOCATIONS, ITEM_CATEGORIES
from services.report_service import create_lost_item
from utils.file_utils import save_uploaded_image


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to report a lost item.")
        return

    st.title("🔴 Report Lost Item")
    st.caption(
        "Provide accurate details. Our AI/ML engine will automatically compare your report against "
        "all existing Found Item reports and alert the Campus Admin if potential matches appear."
    )

    uploader_nonce = st.session_state.get("lost_uploader_nonce", 0)
    uploaded_file = st.file_uploader(
        "Upload Item Image (Optional, JPG/PNG/WEBP)",
        type=["jpg", "jpeg", "png", "webp"],
        key=f"lost_img_uploader_{uploader_nonce}",
    )
    if uploaded_file is not None:
        st.image(uploaded_file, caption="Live Image Preview", width=220)

    with st.form("report_lost_form"):
        c1, c2 = st.columns(2)
        item_name = c1.text_input("Item Name *", placeholder="e.g., Milton Steel Water Bottle")
        category = c2.selectbox("Category *", options=list(ITEM_CATEGORIES))

        c3, c4 = st.columns(2)
        brand = c3.text_input("Brand", placeholder="e.g., Milton, Wildcraft, Apple")
        colour = c4.text_input("Colour", placeholder="e.g., Navy Blue, Matte Black")

        c5, c6 = st.columns(2)
        lost_location = c5.selectbox("Lost Location *", options=list(CAMPUS_LOCATIONS))
        lost_date = c6.date_input("Date Lost *", value=date.today(), max_value=date.today())

        description = st.text_area(
            "Detailed Description *",
            placeholder="Describe shape, scratches, stickers, model number, size, or anything distinctive...",
            height=110,
        )
        secret_clue = st.text_input(
            "Private Ownership Verification Clue (Optional — Hidden from other students)",
            placeholder="e.g., Initials scratched on bottom, lock-screen wallpaper, specific item inside pocket...",
            help="Only YOU and the Campus Admin can see this clue during ownership verification.",
        )

        submitted = st.form_submit_button("Submit Lost Report & Run AI Match", type="primary", use_container_width=True)

    if submitted:
        image_path = None
        if uploaded_file is not None:
            saved_path, err = save_uploaded_image(
                filename=uploaded_file.name,
                file_bytes=uploaded_file.getvalue(),
                report_type="lost",
            )
            if err:
                st.error(err)
                return
            image_path = saved_path

        with st.spinner("Saving report and running AI matching against Found reports..."):
            item, matches, msg = create_lost_item(
                user_id=user["id"],
                item_name=item_name,
                category=category,
                brand=brand,
                colour=colour,
                description=description,
                lost_location=lost_location,
                lost_date=lost_date,
                secret_verification_clue=secret_clue,
                image_path=image_path,
                run_matching=True,
            )

        if item:
            st.session_state["lost_uploader_nonce"] = uploader_nonce + 1
            if matches:
                set_flash(
                    "success",
                    f"{msg} (Report ID: #{item['id']}). AI flagged {len(matches)} potential match(es) "
                    "and sent them to the Campus Admin for verification.",
                )
            else:
                set_flash(
                    "success",
                    f"{msg} (Report ID: #{item['id']}). No strong matches yet — future Found reports "
                    "will be compared automatically.",
                )
            navigate_to("My Lost Reports")
        else:
            st.error(msg)

