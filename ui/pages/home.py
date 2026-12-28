"""Page 1: Home Dashboard (privacy-safe public overview + live campus stats)."""

from __future__ import annotations

import streamlit as st

from auth.session import get_current_user, navigate_to
from ml_engine.image_matcher import get_image_backend_info
from services.analytics_service import get_public_stats
from ui.components.cards import render_kpi_card


def render() -> None:
    user = get_current_user()
    stats = get_public_stats()

    with st.container(border=True):
        st.title("🎓 Smart Campus Lost & Found System")
        st.write(
            "An AI/ML-powered platform using TF-IDF, Cosine Similarity, and visual embeddings "
            "to reconnect students with lost belongings — protected by mandatory Admin verification "
            "and privacy-first handover workflows."
        )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Lost Reports", stats["total_lost"], "Recorded in campus database", "")
    with c2:
        render_kpi_card("Found Reports", stats["total_found"], "Safely logged & waiting", "teal")
    with c3:
        render_kpi_card("Items Returned", stats["returned"], f"{stats['recovery_rate']}% recovery rate", "emerald")
    with c4:
        render_kpi_card("Active Students", stats["total_students"], "Registered campus users", "amber")

    st.write("")
    if not user:
        cta1, cta2, cta3 = st.columns(3)
        with cta1:
            if st.button("🔐 Login (Student / Admin)", type="primary", use_container_width=True):
                navigate_to("Student Login")
        with cta2:
            if st.button("📝 Register as Student", use_container_width=True):
                navigate_to("Student Registration")
        with cta3:
            if st.button("ℹ️ How It Works", use_container_width=True):
                navigate_to("About Project")
    elif user["role"] == "ADMIN":
        cta1, cta2, cta3 = st.columns(3)
        with cta1:
            if st.button("📊 Open Admin Dashboard", type="primary", use_container_width=True):
                navigate_to("Admin Dashboard")
        with cta2:
            if st.button("🛡️ Review Pending Matches", use_container_width=True):
                navigate_to("Admin Verification Panel")
        with cta3:
            if st.button("🤝 Confirm Item Returns", use_container_width=True):
                navigate_to("Item Return Confirmation")
    else:
        cta1, cta2, cta3 = st.columns(3)
        with cta1:
            if st.button("🔴 Report Lost Item", type="primary", use_container_width=True):
                navigate_to("Report Lost Item")
        with cta2:
            if st.button("🟢 Report Found Item", use_container_width=True):
                navigate_to("Report Found Item")
        with cta3:
            if st.button("🎓 My Dashboard", use_container_width=True):
                navigate_to("Student Dashboard")

    st.divider()
    st.subheader("How Our Safe AI Recovery Workflow Works")
    w1, w2, w3, w4 = st.columns(4)
    steps = [
        ("1. Report", "Students securely log lost or found items with category, details, location, date & optional photo."),
        ("2. AI Match", "Our ML engine compares every new report against opposite reports using TF-IDF + visual similarity."),
        ("3. Admin Verify", "Similarity scores NEVER prove ownership. An Admin verifies clues before notifying students."),
        ("4. Safe Return", "After approval, a 6-character handover code verifies safe return and marks both items RETURNED."),
    ]
    for col, (title, desc) in zip((w1, w2, w3, w4), steps):
        with col:
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.caption(desc)

    img_info = get_image_backend_info()
    st.info(
        f"**Privacy & Security:** Private contact info and secret ownership clues are never shown publicly.  \n"
        f"**Active Image Matching Engine:** {img_info['label']} — {img_info['detail']}"
    )

