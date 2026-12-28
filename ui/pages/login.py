"""Page 3: Student & Admin Login."""

from __future__ import annotations

import streamlit as st

from auth.session import login_user, navigate_to
from config.settings import settings
from services import auth_service, email_service, notification_service


def render() -> None:
    st.title("🔐 Secure Login")
    st.caption("Sign in as a Student or Campus Administrator.")

    col_login, col_help = st.columns([3, 2])
    with col_login:
        tab_login, tab_fe, tab_fp = st.tabs(["Login", "Forgot Email", "Forgot Password"])

        with tab_login:
            with st.form("login_form"):
                email = st.text_input("Email Address", placeholder="you@campus.edu")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

            if submitted:
                user, msg = auth_service.authenticate_user(email, password)
                if user:
                    login_user(user)
                    st.success(f"Welcome back, {user['full_name']}!")
                    st.rerun()
                else:
                    st.error(msg)

            st.write("")
            if st.button("New student? Create an account", use_container_width=True):
                navigate_to("Student Registration")

        with tab_fe:
            st.caption("Verify your identity to recover a masked email hint.")
            with st.form("st_forgot_email_form"):
                fe_name = st.text_input("Registered Full Name *", placeholder="e.g., Aarav Sharma")
                fe_sid = st.text_input("Student ID / Roll Number *", placeholder="e.g., CS202401")
                fe_phone = st.text_input("Registered Phone Number", placeholder="+91-9876543210")
                fe_sub = st.form_submit_button("Verify & Find Email", use_container_width=True)
            if fe_sub:
                masked, msg = auth_service.find_email_by_student_details(
                    student_id=fe_sid, full_name=fe_name, phone=fe_phone
                )
                if masked:
                    st.success(msg)
                else:
                    st.error(msg)

        with tab_fp:
            st.caption("Request a secure, single-use password reset link (15-min expiry, 60s cooldown).")
            with st.form("st_forgot_pw_form"):
                fp_email = st.text_input("Registered Email Address *", placeholder="you@campus.edu")
                fp_sub = st.form_submit_button("Send Reset Link", use_container_width=True)
            if fp_sub:
                raw_token, full_name, msg = auth_service.create_password_reset_token(fp_email)
                if raw_token and full_name:
                    reset_url = f"http://127.0.0.1:5000/reset-password/{raw_token}"
                    email_service.send_password_reset_email(
                        to_email=fp_email.strip().lower(),
                        full_name=full_name,
                        reset_url=reset_url,
                        expires_minutes=15,
                    )
                if "valid email" in msg.lower():
                    st.error(msg)
                else:
                    st.info(msg)
                    if not settings.is_smtp_configured():
                        st.caption("SMTP not configured in `.env` — formatted email saved in `logs/mail_outbox/`.")

            with st.expander("Already have a reset token?"):
                with st.form("st_reset_pw_form"):
                    r_token = st.text_input("Reset Token")
                    r_p1 = st.text_input("New Password", type="password")
                    r_p2 = st.text_input("Confirm New Password", type="password")
                    r_sub = st.form_submit_button("Update Password", use_container_width=True)
                if r_sub:
                    if r_p1 != r_p2:
                        st.error("Passwords do not match.")
                    else:
                        ok, msg, u_info = auth_service.reset_password_with_token(r_token, r_p1)
                        if ok:
                            if u_info:
                                notification_service.create_notification(
                                    user_id=u_info["id"],
                                    notification_type="VERIFICATION_COMPLETED",
                                    title="Security Alert: Password Changed",
                                    message="Your account password was changed via reset token.",
                                )
                                email_service.send_password_changed_email(u_info["email"], u_info["full_name"])
                            st.success(msg)
                        else:
                            st.error(msg)

    with col_help:
        with st.container(border=True):
            st.subheader("🔒 Security & Access")
            st.markdown(
                """
                - Passwords are protected with salted **bcrypt** hashing.
                - Personal contact details stay **private** until Admin approves a match.
                - Use **Forgot Email** or **Forgot Password** tabs if you lose access.
                - Need help with your Admin account? Contact your Campus IT Desk.
                """
            )

