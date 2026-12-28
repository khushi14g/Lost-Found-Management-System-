"""
Email delivery service (real SMTP with safe local Mail Outbox fallback).

Security design:
- When SMTP is configured in `.env`, sends real multipart HTML + plain-text emails.
- When SMTP is NOT configured (local dev), writes the formatted email into
  `logs/mail_outbox/` instead of exposing secret reset links publicly on web pages.
"""

from __future__ import annotations

import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Tuple

from config.settings import LOGS_DIR, settings
from utils.logger import get_logger

logger = get_logger(__name__)

MAIL_OUTBOX_DIR: Path = LOGS_DIR / "mail_outbox"


def _send_email(
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
) -> Tuple[bool, str]:
    """Send via SMTP if configured, otherwise save cleanly to logs/mail_outbox/."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from_email or "noreply@campus.edu"
    msg["To"] = to_email
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")

    if settings.is_smtp_configured():
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
            logger.info("Sent email via SMTP to=%s subject='%s'", to_email, subject)
            return True, "smtp"
        except Exception as exc:
            logger.error("SMTP delivery failed for %s: %s", to_email, exc)
            return False, f"smtp_error: {exc}"

    # Clean local development outbox (never leaks tokens into public HTML response)
    try:
        MAIL_OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        safe_recipient = to_email.replace("@", "_at_").replace(".", "_")
        out_path = MAIL_OUTBOX_DIR / f"{stamp}_{safe_recipient}.html"
        out_path.write_text(
            f"<!-- TO: {to_email} | SUBJECT: {subject} -->\n{html_body}",
            encoding="utf-8",
        )
        logger.info("Saved email to local outbox: %s", out_path.name)
        return True, f"outbox:{out_path.name}"
    except Exception as exc:
        logger.error("Failed writing email to local outbox: %s", exc)
        return False, f"outbox_error: {exc}"


def send_password_reset_email(
    to_email: str,
    full_name: str,
    reset_url: str,
    expires_minutes: int = 15,
) -> Tuple[bool, str]:
    """Send a styled password reset email with a single-use expiring link."""
    subject = f"{settings.app_name} — Reset Your Password"
    text_body = (
        f"Hello {full_name},\n\n"
        f"We received a request to reset your password for {settings.app_name}.\n\n"
        f"Reset link (valid for {expires_minutes} minutes, single-use):\n"
        f"{reset_url}\n\n"
        "If you did not request this, you can safely ignore this email.\n"
    )
    html_body = f"""<!DOCTYPE html>
<html>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#f1f5f9;padding:24px;color:#0f172a;">
  <div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden;">
    <div style="background:linear-gradient(135deg,#1e3a8a,#0d9488);padding:20px 24px;color:#ffffff;">
      <h2 style="margin:0;font-size:20px;">{settings.app_name}</h2>
      <p style="margin:4px 0 0 0;font-size:13px;color:#e0f2fe;">Password Reset Request</p>
    </div>
    <div style="padding:24px;">
      <p>Hello <strong>{full_name}</strong>,</p>
      <p style="color:#334155;font-size:14px;">
        We received a request to reset your password. Click the button below to choose a new password.
        This link expires in <strong>{expires_minutes} minutes</strong> and can only be used once.
      </p>
      <p style="text-align:center;margin:24px 0;">
        <a href="{reset_url}" style="display:inline-block;background:#1e3a8a;color:#ffffff;padding:12px 24px;border-radius:8px;text-decoration:none;font-weight:700;">
          Reset Password
        </a>
      </p>
      <p style="font-size:12px;color:#64748b;word-break:break-all;">
        If the button doesn't work, copy this link into your browser:<br>{reset_url}
      </p>
      <hr style="border:none;border-top:1px solid #e2e8f0;margin:20px 0;">
      <p style="font-size:12px;color:#64748b;margin:0;">
        If you didn't request a password reset, no action is needed — your password remains unchanged.
      </p>
    </div>
  </div>
</body>
</html>"""
    return _send_email(to_email, subject, text_body, html_body)


def send_password_changed_email(to_email: str, full_name: str) -> Tuple[bool, str]:
    """Send a security alert email confirming a password change."""
    subject = f"{settings.app_name} — Your Password Was Changed"
    text_body = (
        f"Hello {full_name},\n\n"
        f"Your password for {settings.app_name} was just changed.\n"
        "If this was not you, please contact the Campus Administrator immediately.\n"
    )
    html_body = f"""<!DOCTYPE html>
<html>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#f1f5f9;padding:24px;color:#0f172a;">
  <div style="max-width:520px;margin:0 auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:14px;padding:24px;">
    <h2 style="margin-top:0;color:#059669;">Password Changed Successfully</h2>
    <p>Hello <strong>{full_name}</strong>,</p>
    <p style="color:#334155;font-size:14px;">
      Your account password was recently updated. You can now sign in with your new password.
    </p>
    <p style="font-size:12px;color:#9f1239;background:#fff1f2;padding:10px 12px;border-radius:8px;border:1px solid #fecdd3;">
      If you did NOT make this change, contact your Campus Administrator immediately.
    </p>
  </div>
</body>
</html>"""
    return _send_email(to_email, subject, text_body, html_body)

