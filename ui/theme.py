"""
Clean, high-contrast dark theme for Streamlit.

Carefully scoped selectors prevent sidebar white-box bugs, keep button text
bright white, and ensure every card fits cleanly without horizontal clipping.
"""

from __future__ import annotations

import streamlit as st

DARK_THEME_CSS = """
<style>
/* Full-width responsive container (prevents right-edge card clipping) */
.block-container {
    padding-top: 1.6rem !important;
    padding-bottom: 2.5rem !important;
    padding-left: 2rem !important;
    padding-right: 2rem !important;
    max-width: 100% !important;
}

.stApp {
    background-color: #0B1120 !important;
    color: #F1F5F9 !important;
}

/* Clear headings & readable dark-mode typography */
h1 {
    font-size: 2rem !important;
    font-weight: 700 !important;
    color: #F8FAFC !important;
    letter-spacing: -0.02em;
}
h2 {
    font-size: 1.4rem !important;
    font-weight: 700 !important;
    color: #F1F5F9 !important;
}
h3 {
    font-size: 1.15rem !important;
    font-weight: 600 !important;
    color: #E2E8F0 !important;
}
h4 {
    font-size: 1.02rem !important;
    font-weight: 600 !important;
    color: #F1F5F9 !important;
}

/* Sidebar — solid midnight navy with ZERO inner white box */
section[data-testid="stSidebar"] {
    background-color: #0F172A !important;
    border-right: 1px solid #1E293B !important;
}
section[data-testid="stSidebar"] div[data-testid="stVerticalBlockBorderWrapper"] {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    padding: 0 !important;
}
section[data-testid="stSidebar"] h2,
section[data-testid="stSidebar"] strong {
    color: #FFFFFF !important;
}
section[data-testid="stSidebar"] p,
section[data-testid="stSidebar"] span,
section[data-testid="stSidebar"] label {
    color: #E2E8F0 !important;
}
section[data-testid="stSidebar"] .stCaption,
section[data-testid="stSidebar"] small {
    color: #94A3B8 !important;
}
section[data-testid="stSidebar"] .stRadio label {
    padding: 0.45rem 0.65rem !important;
    border-radius: 8px !important;
    margin-bottom: 0.15rem !important;
}
section[data-testid="stSidebar"] .stRadio label:hover {
    background-color: #1E293B !important;
}
section[data-testid="stSidebar"] hr {
    border-color: #1E293B !important;
}

/* Main area cards ONLY (never touches sidebar) */
section[data-testid="stMain"] div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stAppViewBlockContainer"] div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #131C2E !important;
    border: 1px solid #26334D !important;
    border-radius: 12px !important;
    box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25) !important;
}

/* Crisp KPI metrics in dark mode */
div[data-testid="stMetricValue"],
div[data-testid="stMetricValue"] * {
    font-size: 2rem !important;
    font-weight: 700 !important;
    color: #60A5FA !important;
}
div[data-testid="stMetricLabel"],
div[data-testid="stMetricLabel"] * {
    font-size: 0.9rem !important;
    font-weight: 600 !important;
    color: #CBD5E1 !important;
}

/* Primary buttons — guaranteed bright white text on electric blue */
.stButton > button[kind="primary"],
.stFormSubmitButton > button[kind="primary"] {
    background-color: #2563EB !important;
    border: 1px solid #3B82F6 !important;
    border-radius: 8px !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
}
.stButton > button[kind="primary"] *,
.stFormSubmitButton > button[kind="primary"] * {
    color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover,
.stFormSubmitButton > button[kind="primary"]:hover {
    background-color: #1D4ED8 !important;
}

/* Secondary buttons — dark slate with crisp light text */
.stButton > button[kind="secondary"],
.stFormSubmitButton > button[kind="secondary"],
.stButton > button:not([kind="primary"]):not([kind="tertiary"]) {
    background-color: #1E293B !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
    color: #F1F5F9 !important;
    font-weight: 600 !important;
}
.stButton > button[kind="secondary"] *,
.stFormSubmitButton > button[kind="secondary"] *,
.stButton > button:not([kind="primary"]):not([kind="tertiary"]) * {
    color: #F1F5F9 !important;
}
.stButton > button[kind="secondary"]:hover,
.stFormSubmitButton > button[kind="secondary"]:hover,
.stButton > button:not([kind="primary"]):not([kind="tertiary"]):hover {
    background-color: #334155 !important;
    border-color: #475569 !important;
}

/* Inputs, textareas & selects — clean dark surfaces */
input, textarea {
    background-color: #0F172A !important;
    color: #F8FAFC !important;
    border: 1px solid #334155 !important;
    border-radius: 8px !important;
}
div[data-baseweb="select"] > div {
    background-color: #0F172A !important;
    color: #F8FAFC !important;
    border-color: #334155 !important;
    border-radius: 8px !important;
}

/* Divider & tabs */
hr {
    border-color: #1E293B !important;
}
button[data-baseweb="tab"] {
    font-weight: 600 !important;
    color: #CBD5E1 !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: #60A5FA !important;
}
</style>
"""


def inject_theme() -> None:
    """Apply the high-contrast dark theme globally across all Streamlit pages."""
    st.markdown(DARK_THEME_CSS, unsafe_allow_html=True)
