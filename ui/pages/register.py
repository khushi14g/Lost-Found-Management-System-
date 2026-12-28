"""Page 2: Student Registration."""

from __future__ import annotations

import streamlit as st

from auth.session import navigate_to, set_flash
from services.auth_service import register_student

_DEPARTMENTS = [
    "CSE (AIML)",
    "Computer Science & Engg",
    "Information Technology",
    "Electronics & Comm",
    "Electrical Engineering",
    "Mechanical Engineering",
    "Civil Engineering",
    "BBA / MBA",
    "Other",
]


def render() -> None:
    st.title("📝 Student Registration")
    st.caption("Create your campus account to report lost or found belongings and track verified returns.")

    col_form, col_info = st.columns([3, 2])
    with col_form:
        with st.form("student_register_form", clear_on_submit=False):
            full_name = st.text_input("Full Name *", placeholder="e.g., Aarav Sharma")
            email = st.text_input("Campus Email *", placeholder="e.g., student@campus.edu")
            c1, c2 = st.columns(2)
            student_id = c1.text_input("Student ID / Roll No.", placeholder="e.g., CS202401")
            phone = c2.text_input("Phone Number", placeholder="e.g., +91-9876543210")
            department = st.selectbox("Department", options=_DEPARTMENTS)
            p1, p2 = st.columns(2)
            password = p1.text_input("Password *", type="password", help="Min 8 chars, include letters & numbers.")
            confirm_password = p2.text_input("Confirm Password *", type="password")

            submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)

        if submitted:
            if password != confirm_password:
                st.error("Passwords do not match. Please try again.")
            else:
                user, msg = register_student(
                    full_name=full_name,
                    email=email,
                    password=password,
                    phone=phone,
                    student_id=student_id,
                    department=department,
                )
                if user:
                    set_flash("success", f"{msg} You can now sign in with {user['email']}.")
                    navigate_to("Student Login")
                else:
                    st.error(msg)

    with col_info:
        with st.container(border=True):
            st.subheader("Security Guarantees")
            st.markdown(
                """
                - Passwords are encrypted with salted **bcrypt** hashing.
                - Your phone and email stay **private** until an Admin approves a match.
                - All accounts created here receive the **STUDENT** role automatically.
                """
            )
        if st.button("Already registered? Login here", use_container_width=True):
            navigate_to("Student Login")

