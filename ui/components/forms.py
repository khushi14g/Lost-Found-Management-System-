"""Shared Streamlit form & filter bar helpers."""

from __future__ import annotations

from typing import List, Tuple

import streamlit as st

from config.settings import ITEM_CATEGORIES


def render_filter_bar(
    key_prefix: str,
    status_options: List[str],
    include_category: bool = True,
) -> Tuple[str, str, str]:
    """Render a consistent search + category + status filter bar."""
    if include_category:
        c1, c2, c3 = st.columns([2, 1, 1])
        search = c1.text_input(
            "Search items",
            placeholder="Name, brand, colour, location...",
            key=f"{key_prefix}_search",
        )
        category = c2.selectbox(
            "Category",
            options=["ALL"] + list(ITEM_CATEGORIES),
            key=f"{key_prefix}_cat",
        )
        status = c3.selectbox(
            "Status",
            options=["ALL"] + list(status_options),
            key=f"{key_prefix}_status",
        )
        return search, category, status

    c1, c2 = st.columns([2, 1])
    search = c1.text_input(
        "Search",
        placeholder="Search...",
        key=f"{key_prefix}_search",
    )
    status = c2.selectbox(
        "Status",
        options=["ALL"] + list(status_options),
        key=f"{key_prefix}_status",
    )
    return search, "ALL", status

