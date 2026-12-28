"""Pure-Python reusable Streamlit UI cards (zero HTML/CSS/JS)."""

from __future__ import annotations

from typing import Any, Dict

import streamlit as st

from ml_engine.explainability import OWNERSHIP_DISCLAIMER
from ui.components.badges import score_badge, status_badge
from utils.file_utils import resolve_image_path


def render_kpi_card(label: str, value: Any, subtitle: str = "", accent: str = "") -> None:
    """Render a native Streamlit bordered KPI metric card."""
    _ = accent  # kept optional for call-site compatibility
    with st.container(border=True):
        st.metric(label=str(label), value=str(value), help=subtitle or None)
        if subtitle:
            st.caption(subtitle)


def render_safe_image(relative_path: str | None, caption: str = "", width: int = 220) -> None:
    """Display an item image safely from uploads/ or show a clean fallback label."""
    resolved = resolve_image_path(relative_path)
    if resolved:
        st.image(str(resolved), caption=caption or None, width=width)
    else:
        st.info("No image uploaded", icon="📷")


def render_item_card(
    item: Dict[str, Any],
    report_kind: str = "lost",
    show_private_owner: bool = False,
) -> None:
    """Render a clean Lost or Found report card using native Streamlit widgets."""
    date_label = "Lost Date" if report_kind == "lost" else "Found Date"
    loc_label = "Lost Location" if report_kind == "lost" else "Found Location"
    item_date = item.get("lost_date") if report_kind == "lost" else item.get("found_date")
    item_loc = item.get("lost_location") if report_kind == "lost" else item.get("found_location")

    with st.container(border=True):
        col_img, col_info = st.columns([1, 3])
        with col_img:
            render_safe_image(item.get("image_path"), width=180)
        with col_info:
            st.markdown(f"**#{item['id']} — {item['item_name']}** {status_badge(item['status'])}")
            st.caption(
                f"Category: {item['category']} | Brand: {item.get('brand') or 'N/A'} | "
                f"Colour: {item.get('colour') or 'N/A'}"
            )
            st.write(item["description"])
            st.caption(f"📍 {loc_label}: **{item_loc}** | 📅 {date_label}: **{item_date}**")
            if report_kind == "found" and item.get("current_custody"):
                st.caption(f"🛡️ Custody: **{item['current_custody']}**")
            if show_private_owner:
                person = item.get("owner_name") if report_kind == "lost" else item.get("finder_name")
                email = item.get("owner_email") if report_kind == "lost" else item.get("finder_email")
                st.caption(f"👤 Reported by: **{person}** ({email or 'hidden'})")


def render_match_card(
    match: Dict[str, Any],
    show_contacts: bool = False,
    show_clue: bool = False,
) -> None:
    """Render a side-by-side AI Match comparison card using pure Python Streamlit."""
    lost = match["lost_item"]
    found = match["found_item"]

    with st.container(border=True):
        st.markdown(
            f"### Match #{match['id']} {score_badge(match['overall_score'])} {status_badge(match['status'])}"
        )

        col_l, col_f = st.columns(2)
        with col_l:
            st.markdown("#### 🔴 Lost Report")
            render_safe_image(lost.get("image_path"), caption=f"Lost #{lost['id']}", width=210)
            st.markdown(f"**{lost['item_name']}** ({lost['category']})")
            st.caption(
                f"Brand: {lost.get('brand') or 'N/A'} | Colour: {lost.get('colour') or 'N/A'} | "
                f"Location: {lost['lost_location']} | Date: {lost['lost_date']}"
            )
            st.write(lost["description"])
            if show_clue and lost.get("secret_verification_clue"):
                st.warning(f"🔒 Owner Secret Clue: {lost['secret_verification_clue']}")
            if show_contacts and lost.get("owner_email"):
                st.caption(
                    f"👤 Owner: **{lost['owner_name']}** | {lost['owner_email']} | {lost.get('owner_phone') or 'N/A'}"
                )

        with col_f:
            st.markdown("#### 🟢 Found Report")
            render_safe_image(found.get("image_path"), caption=f"Found #{found['id']}", width=210)
            st.markdown(f"**{found['item_name']}** ({found['category']})")
            st.caption(
                f"Brand: {found.get('brand') or 'N/A'} | Colour: {found.get('colour') or 'N/A'} | "
                f"Location: {found['found_location']} | Date: {found['found_date']}"
            )
            st.write(found["description"])
            st.caption(f"🛡️ Custody: **{found.get('current_custody', 'Campus Desk')}**")
            if show_contacts and found.get("finder_email"):
                st.caption(
                    f"👤 Finder: **{found['finder_name']}** | {found['finder_email']} | {found.get('finder_phone') or 'N/A'}"
                )

        st.markdown("**Score Breakdown**")
        b1, b2, b3, b4 = st.columns(4)
        b1.metric("Overall", f"{int(round(match['overall_score'] * 100))}%")
        b2.metric("Text (TF-IDF)", f"{int(round(match['text_score'] * 100))}%")
        if match.get("image_score") is not None:
            b3.metric("Image Sim", f"{int(round(match['image_score'] * 100))}%")
            b4.metric("Image Method", match["image_method"].replace("_", " ").title())
        else:
            b3.metric("Image Sim", "N/A")
            b4.metric("Image Method", "No pair of images")

        cols = st.columns(6)
        parts = [
            ("Category", match["category_score"]),
            ("Name/Brand", match["name_brand_score"]),
            ("Description", match["description_score"]),
            ("Colour", match["colour_score"]),
            ("Location", match["location_score"]),
            ("Date", match["date_score"]),
        ]
        for col, (lbl, val) in zip(cols, parts):
            col.caption(f"**{lbl}**\n\n{int(round(val * 100))}%")
            col.progress(max(0.0, min(1.0, float(val))))

        st.markdown("**Matching Reasons**")
        for reason in match.get("match_reasons", []):
            st.markdown(f"- {reason}")

        st.warning(OWNERSHIP_DISCLAIMER, icon="⚠️")
