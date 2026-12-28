"""Page 11: Admin Dashboard (analytics, all reports, and user management)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from auth.session import get_current_user, navigate_to, set_flash
from config.settings import FOUND_ITEM_STATUSES, LOST_ITEM_STATUSES
from services.analytics_service import get_admin_analytics
from services.auth_service import get_all_users, toggle_user_active
from services.report_service import (
    close_found_item,
    close_lost_item,
    get_found_items,
    get_lost_items,
)
from ui.components.cards import render_item_card, render_kpi_card
from ui.components.forms import render_filter_bar


def render() -> None:
    user = get_current_user()
    if not user or user["role"] != "ADMIN":
        st.error("Access denied. This page is restricted to Campus Administrators.")
        return

    st.title("📊 Admin Dashboard")
    st.caption("Campus-wide analytics, report oversight, and user management.")

    data = get_admin_analytics()
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Lost Reports", data["total_lost"], "Total submitted")
    with c2:
        render_kpi_card("Found Reports", data["total_found"], "Total submitted", "teal")
    with c3:
        render_kpi_card("Pending Matches", data["pending_matches"], "Awaiting review", "amber")
    with c4:
        render_kpi_card("Returned", data["returned"], f"{data['recovery_rate']}% recovery", "emerald")
    with c5:
        render_kpi_card("Students", data["total_students"], "Registered accounts", "rose")

    st.write("")
    a1, a2 = st.columns(2)
    with a1:
        if st.button("🛡️ Open Verification Panel", type="primary", use_container_width=True):
            navigate_to("Admin Verification Panel")
    with a2:
        if st.button("🤝 Open Item Return Confirmation", use_container_width=True):
            navigate_to("Item Return Confirmation")

    tab_analytics, tab_lost, tab_found, tab_users = st.tabs(
        ["📈 Analytics", "🔴 All Lost Reports", "🟢 All Found Reports", "👥 Manage Users"]
    )

    with tab_analytics:
        ch1, ch2 = st.columns(2)
        with ch1:
            st.markdown("#### Reports by Category")
            all_cats = sorted(set(data["lost_by_category"]) | set(data["found_by_category"]))
            if all_cats:
                df_cat = pd.DataFrame(
                    {
                        "Lost": [data["lost_by_category"].get(c, 0) for c in all_cats],
                        "Found": [data["found_by_category"].get(c, 0) for c in all_cats],
                    },
                    index=all_cats,
                )
                st.bar_chart(df_cat)
            else:
                st.info("No category data yet.")

        with ch2:
            st.markdown("#### Match Verification Status")
            if data["match_by_status"]:
                df_match = pd.DataFrame.from_dict(
                    data["match_by_status"], orient="index", columns=["Matches"]
                )
                st.bar_chart(df_match)
            else:
                st.info("No match records yet.")

        ch3, ch4 = st.columns(2)
        with ch3:
            st.markdown("#### Lost Report Hotspots")
            if data["top_locations"]:
                df_loc = pd.DataFrame.from_dict(
                    data["top_locations"], orient="index", columns=["Lost Reports"]
                )
                st.bar_chart(df_loc)
            else:
                st.info("No location data yet.")

        with ch4:
            st.markdown("#### Item Status Distribution")
            if data["lost_by_status"] or data["found_by_status"]:
                all_st = sorted(set(data["lost_by_status"]) | set(data["found_by_status"]))
                df_st = pd.DataFrame(
                    {
                        "Lost": [data["lost_by_status"].get(s, 0) for s in all_st],
                        "Found": [data["found_by_status"].get(s, 0) for s in all_st],
                    },
                    index=all_st,
                )
                st.bar_chart(df_st)
            else:
                st.info("No status data yet.")

    with tab_lost:
        search, category, status = render_filter_bar("adm_lost", list(LOST_ITEM_STATUSES))
        items = get_lost_items(
            search=search, category=category, status=status,
            include_owner=True, include_clue=True,
        )
        st.caption(f"Total matching: **{len(items)}**")
        for item in items:
            render_item_card(item, report_kind="lost", show_private_owner=True)
            if item.get("secret_verification_clue"):
                st.caption(f"🔒 Secret clue: {item['secret_verification_clue']}")
            if item["status"] not in {"RETURNED", "CLOSED"}:
                if st.button("Close Lost Report", key=f"adm_close_lost_{item['id']}"):
                    ok, msg = close_lost_item(item["id"], user["id"], is_admin=True)
                    if ok:
                        set_flash("success", msg)
                        st.rerun()
                    else:
                        st.error(msg)

    with tab_found:
        search, category, status = render_filter_bar("adm_found", list(FOUND_ITEM_STATUSES))
        items = get_found_items(
            search=search, category=category, status=status, include_finder=True
        )
        st.caption(f"Total matching: **{len(items)}**")
        for item in items:
            render_item_card(item, report_kind="found", show_private_owner=True)
            if item["status"] not in {"RETURNED", "CLOSED"}:
                if st.button("Close Found Report", key=f"adm_close_found_{item['id']}"):
                    ok, msg = close_found_item(item["id"], user["id"], is_admin=True)
                    if ok:
                        set_flash("success", msg)
                        st.rerun()
                    else:
                        st.error(msg)

    with tab_users:
        uc1, uc2 = st.columns([2, 1])
        u_search = uc1.text_input("Search users", placeholder="Name, email, student ID...")
        u_role = uc2.selectbox("Role", options=["ALL", "STUDENT", "ADMIN"])
        users = get_all_users(search=u_search, role=u_role)
        st.caption(f"Found **{len(users)}** user account(s)")
        for u in users:
            with st.container(border=True):
                left, right = st.columns([4, 1])
                with left:
                    state_txt = "Active" if u["is_active"] else "Inactive"
                    st.markdown(
                        f"**{u['full_name']}** ({u['role']}) — `{u['email']}` | Status: **{state_txt}**"
                    )
                    st.caption(
                        f"ID: {u.get('student_id') or 'N/A'} | Dept: {u.get('department') or 'N/A'} | "
                        f"Lost: {u['lost_reports_count']} | Found: {u['found_reports_count']}"
                    )
                with right:
                    if u["id"] != user["id"]:
                        label = "Deactivate" if u["is_active"] else "Activate"
                        if st.button(label, key=f"toggle_user_{u['id']}", use_container_width=True):
                            ok, msg = toggle_user_active(u["id"], not u["is_active"], user["id"])
                            if ok:
                                set_flash("success", msg)
                                st.rerun()
                            else:
                                st.error(msg)

