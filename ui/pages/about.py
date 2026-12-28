"""Page 14: About Project & Technical Documentation."""

from __future__ import annotations

import streamlit as st

from config.settings import settings
from database.connection import get_db_backend_info
from ml_engine.image_matcher import get_image_backend_info


def render() -> None:
    st.title("ℹ️ About This Project")
    st.subheader("Smart Campus Lost & Found Management System Using AI/ML")

    st.markdown(
        """
        This B.Tech CSE (AIML) project helps college students recover lost belongings through
        automated NLP/CV matching combined with a **mandatory Admin Verification Workflow** so
        privacy and ownership accuracy are never compromised.
        """
    )

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Technology Stack")
        st.markdown(
            """
            - **Frontend:** Python + Streamlit
            - **Backend:** Modular layered Python services (OOP + DTOs)
            - **Database:** MySQL + SQLAlchemy ORM (with local SQLite dev fallback)
            - **NLP Matching:** Scikit-learn TF-IDF (word + char n-grams) + Cosine Similarity
            - **Image Similarity:** Pretrained MobileNetV2 embeddings / OpenCV visual descriptor fallback
            - **Security:** bcrypt salted hashing, idle session timeout, RBAC, upload re-encoding
            """
        )

    with c2:
        st.markdown("#### Weighted Text Matching Formula")
        for key, weight in settings.matching_weights.items():
            st.markdown(f"- **{key.replace('_', ' ').title()}:** {int(weight * 100)}%")
        st.caption(
            f"When both reports include images, final score blends "
            f"**{int((1 - settings.image_blend_weight) * 100)}% text** + "
            f"**{int(settings.image_blend_weight * 100)}% image similarity**."
        )

    st.divider()
    st.markdown("#### Active Runtime Configuration")
    db_info = get_db_backend_info()
    img_info = get_image_backend_info()
    mobilenet_status = "YES — Active" if img_info["mobilenet_active"] else "NO — Pretrained Weights Not Cached Locally"
    st.info(
        f"**Database Backend:** {db_info['backend']}  \n"
        f"*{db_info['note']}*  \n\n"
        f"**Image Similarity Engine:** {img_info['label']}  \n"
        f"**MobileNetV2 Active:** {mobilenet_status}  \n"
        f"*{img_info['detail']}*"
    )

    st.markdown("#### 7 Relational Database Tables")
    st.markdown(
        """
        1. `users` — Students & Admins with bcrypt password hashes and role flags.
        2. `lost_items` — Reported lost items including hidden `secret_verification_clue`.
        3. `found_items` — Reported found items with custody location tracking.
        4. `potential_matches` — AI/ML similarity scores, component breakdowns, and match reasons.
        5. `notifications` — Persistent in-app notifications for both Students and Admins.
        6. `verification_records` — Immutable audit log of Admin reviews and Student responses.
        7. `handover_records` — 6-character handover code and final return confirmation log.
        """
    )

    st.markdown("#### Switching to MySQL")
    st.code(
        """pip install pymysql cryptography
copy .env.example .env
# Edit .env with your MySQL DB_USER, DB_PASSWORD, DB_HOST, DB_NAME
streamlit run app.py""",
        language="powershell",
    )

