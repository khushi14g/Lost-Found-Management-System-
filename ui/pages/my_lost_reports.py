"""Page 7: My Lost Reports."""

from __future__ import annotations

import streamlit as st

from auth.session import get_current_user, navigate_to, set_flash
from config.settings import LOST_ITEM_STATUSES
from services.report_service import close_lost_item, get_lost_items
from ui.components.cards import render_item_card
from ui.components.forms import render_filter_bar


def render() -> None:
    user = get_current_user()
    if not user:
        st.warning("Please log in to view your lost reports.")
        return

    st.title("📋 My Lost Reports")
    st.caption("Search, filter, and track the status of items you reported lost.")

    search, category, status = render_filter_bar("my_lost", list(LOST_ITEM_STATUSES))
    items = get_lost_items(
        search=search,
        category=category,
        status=status,
        user_id=user["id"],
        include_clue=True,
    )

    if not items:
        st.info("No lost reports match your current filter.")
        if st.button("➕ Report a Lost Item", type="primary"):
            navigate_to("Report Lost Item")
        return

    st.caption(f"Showing **{len(items)}** report(s)")
    for item in items:
        render_item_card(item, report_kind="lost", show_private_owner=False)
        c1, c2 = st.columns([4, 1])
        with c1:
            if item.get("secret_verification_clue"):
                st.caption(f"🔒 Your private clue: *{item['secret_verification_clue']}*")
        with c2:
            if item["status"] not in {"RETURNED", "CLOSED"}:
                if st.button("Close Report", key=f"close_lost_{item['id']}", use_container_width=True):
                    ok, msg = close_lost_item(item["id"], user["id"], is_admin=(user["role"] == "ADMIN"))
                    if ok:
                        set_flash("success", msg)
                        st.rerun()
                    else:
                        st.error(msg)

