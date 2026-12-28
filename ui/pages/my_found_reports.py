"""Page 8: My Found Reports."""

from __future__ import annotations

import streamlit as st

from auth.session import get_current_user, navigate_to, set_flash
from config.settings import FOUND_ITEM_STATUSES
from services.report_service import close_found_item, get_found_items
from ui.components.cards import render_item_card
from ui.components.forms import render_filter_bar


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to view your found reports.")
        return

    st.title("📦 My Found Reports")
    st.caption("Track items you found on campus and handed over for safekeeping.")

    search, category, status = render_filter_bar("my_found", list(FOUND_ITEM_STATUSES))
    items = get_found_items(
        search=search,
        category=category,
        status=status,
        user_id=user["id"],
    )

    if not items:
        st.info("No found reports match your current filter.")
        if st.button("➕ Report a Found Item", type="primary"):
            navigate_to("Report Found Item")
        return

    st.caption(f"Showing **{len(items)}** report(s)")
    for item in items:
        render_item_card(item, report_kind="found", show_private_owner=False)
        if item["status"] not in {"RETURNED", "CLOSED"}:
            _, c_btn = st.columns([4, 1])
            with c_btn:
                if st.button("Close Report", key=f"close_found_{item['id']}", use_container_width=True):
                    ok, msg = close_found_item(item["id"], user["id"], is_admin=(user["role"] == "ADMIN"))
                    if ok:
                        set_flash("success", msg)
                        st.rerun()
                    else:
                        st.error(msg)

