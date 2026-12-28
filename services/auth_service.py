"""User registration, authentication, and Admin user management service."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select, update

from auth.security import hash_password, verify_password
from database.connection import get_session
from database.models import FoundItem, LostItem, PasswordResetToken, User
from utils.logger import get_logger
from utils.validators import (
    validate_email,
    validate_name,
    validate_password,
    validate_phone,
    validate_student_id,
)

logger = get_logger(__name__)


def _serialize_user(user: User) -> Dict[str, Any]:
    """Return user fields safely (NEVER includes password_hash)."""
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "student_id": user.student_id,
        "department": user.department,
        "role": user.role,
        "is_active": user.is_active,
        "created_at": user.created_at,
    }


def register_student(
    full_name: str,
    email: str,
    password: str,
    phone: str = "",
    student_id: str = "",
    department: str = "",
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Validate and create a new STUDENT account with bcrypt password hashing."""
    checks = [
        validate_name(full_name),
        validate_email(email),
        validate_password(password),
        validate_phone(phone, required=False),
        validate_student_id(student_id, required=False),
    ]
    for ok, msg in checks:
        if not ok:
            return None, msg

    clean_email = email.strip().lower()
    clean_sid = student_id.strip().upper() or None

    with get_session() as session:
        existing_email = session.scalar(select(User).where(User.email == clean_email))
        if existing_email:
            return None, "An account with this email address already exists."

        if clean_sid:
            existing_sid = session.scalar(select(User).where(User.student_id == clean_sid))
            if existing_sid:
                return None, "This Student ID / Roll Number is already registered."

        user = User(
            full_name=full_name.strip(),
            email=clean_email,
            phone=phone.strip() or None,
            student_id=clean_sid,
            department=department.strip() or None,
            password_hash=hash_password(password),
            role="STUDENT",
            is_active=True,
        )
        session.add(user)
        session.flush()
        logger.info("Registered new student account: id=%s email=%s", user.id, user.email)
        return _serialize_user(user), "Registration successful! You can now log in."


def authenticate_user(email: str, password: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """Verify email/password credentials and return safe user metadata."""
    clean_email = (email or "").strip().lower()
    if not clean_email or not password:
        return None, "Please enter both email and password."

    with get_session() as session:
        user = session.scalar(select(User).where(User.email == clean_email))
        if user is None or not verify_password(password, user.password_hash):
            return None, "Invalid email address or password."
        if not user.is_active:
            return None, "Your account has been deactivated. Please contact the Campus Admin."
        logger.info("User logged in: id=%s role=%s", user.id, user.role)
        return _serialize_user(user), "Login successful."


def get_user_by_id(user_id: int) -> Optional[Dict[str, Any]]:
    with get_session() as session:
        user = session.get(User, user_id)
        return _serialize_user(user) if user else None


def get_all_users(search: str = "", role: str = "ALL") -> List[Dict[str, Any]]:
    """List users for Admin management with report counts."""
    with get_session() as session:
        stmt = select(User).order_by(User.created_at.desc())
        if role in {"STUDENT", "ADMIN"}:
            stmt = stmt.where(User.role == role)
        users = session.scalars(stmt).all()

        results: List[Dict[str, Any]] = []
        term = search.strip().lower()
        for u in users:
            if term and not any(
                term in (field or "").lower()
                for field in (u.full_name, u.email, u.student_id or "", u.department or "")
            ):
                continue
            lost_count = session.scalar(
                select(func.count(LostItem.id)).where(LostItem.user_id == u.id)
            )
            found_count = session.scalar(
                select(func.count(FoundItem.id)).where(FoundItem.user_id == u.id)
            )
            data = _serialize_user(u)
            data["lost_reports_count"] = int(lost_count or 0)
            data["found_reports_count"] = int(found_count or 0)
            results.append(data)
        return results


def toggle_user_active(user_id: int, is_active: bool, acting_admin_id: int) -> Tuple[bool, str]:
    """Activate or deactivate a user account (prevents self-lockout)."""
    if user_id == acting_admin_id and not is_active:
        return False, "You cannot deactivate your own admin account."
    with get_session() as session:
        user = session.get(User, user_id)
        if not user:
            return False, "User not found."
        user.is_active = is_active
        action = "activated" if is_active else "deactivated"
        return True, f"Account for {user.full_name} has been {action}."


def ensure_admin_account(
    email: str,
    password: str,
    full_name: str = "Campus Administrator",
) -> Tuple[Optional[Dict[str, Any]], bool]:
    """Idempotently ensure an Admin account exists. Returns `(user, created)`."""
    clean_email = email.strip().lower()
    with get_session() as session:
        existing = session.scalar(select(User).where(User.email == clean_email))
        if existing:
            return _serialize_user(existing), False
        admin = User(
            full_name=full_name,
            email=clean_email,
            student_id="ADMIN-001",
            department="Campus Security & Administration",
            password_hash=hash_password(password),
            role="ADMIN",
            is_active=True,
        )
        session.add(admin)
        session.flush()
        logger.info("Created admin account: email=%s", clean_email)
        return _serialize_user(admin), True


def _hash_reset_token(raw_token: str) -> str:
    """Return hex SHA-256 hash of a reset token so raw tokens are never stored in DB."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _mask_email(email: str) -> str:
    """Mask an email address for privacy, e.g. 'aarav@campus.edu' -> 'aa***@campus.edu'."""
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        masked_local = local[0] + "***"
    else:
        masked_local = local[:2] + ("*" * max(3, len(local) - 2))
    return f"{masked_local}@{domain}"


def _normalize_phone_digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def find_email_by_student_details(
    student_id: str,
    full_name: str = "",
    phone: str = "",
) -> Tuple[Optional[str], str]:
    """
    Recover a masked campus email after verifying Student ID + Full Name
    (and registered Phone Number when present on the account).
    """
    clean_sid = (student_id or "").strip().upper()
    clean_name = (full_name or "").strip().lower()
    clean_phone = _normalize_phone_digits(phone)

    if not clean_sid:
        return None, "Please enter your Student ID / Roll Number."
    if not clean_name:
        return None, "Please enter your registered Full Name."

    generic_err = "We couldn't find an active account matching those details. Please check your entries or contact the Campus Admin."

    with get_session() as session:
        user = session.scalar(select(User).where(User.student_id == clean_sid))
        if user is None or not user.is_active:
            return None, generic_err

        # Compare normalized full name (case-insensitive)
        if user.full_name.strip().lower() != clean_name:
            return None, generic_err

        stored_phone = _normalize_phone_digits(user.phone or "")
        if stored_phone:
            if not clean_phone or stored_phone[-10:] != clean_phone[-10:]:
                return None, generic_err

        masked = _mask_email(user.email)
        logger.info("Email recovery lookup succeeded for student_id=%s", clean_sid)
        return masked, f"We found a matching account: {masked}"


def create_password_reset_token(
    email: str,
    expires_minutes: int = 15,
    cooldown_seconds: int = 60,
) -> Tuple[Optional[str], Optional[str], str]:
    """
    Generate a single-use, expiring password reset token for an active user.

    Enforces a per-account cooldown (`cooldown_seconds`) to prevent reset spam.
    Returns `(raw_token, full_name, safe_message)`. Always returns the same
    generic message for unknown or rate-limited accounts to prevent enumeration.
    """
    ok, msg = validate_email(email)
    if not ok:
        return None, None, msg

    clean_email = email.strip().lower()
    generic_msg = (
        "If an active account exists for that email address, we've sent a "
        f"password reset link (valid for {expires_minutes} minutes). "
        "Please check your inbox and spam folder."
    )

    with get_session() as session:
        user = session.scalar(
            select(User).where(User.email == clean_email, User.is_active.is_(True))
        )
        if user is None:
            return None, None, generic_msg

        now = datetime.now(timezone.utc)

        # Anti-spam cooldown: ignore repeated requests within cooldown_seconds
        latest = session.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id)
            .order_by(PasswordResetToken.created_at.desc())
            .limit(1)
        )
        if latest is not None and cooldown_seconds > 0:
            created = latest.created_at
            if created.tzinfo is None:
                created = created.replace(tzinfo=timezone.utc)
            if (now - created).total_seconds() < cooldown_seconds:
                logger.info("Password reset request throttled for user_id=%s", user.id)
                return None, None, generic_msg

        # Invalidate any older unused reset tokens for this user
        session.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )

        raw_token = secrets.token_urlsafe(32)
        session.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=_hash_reset_token(raw_token),
                expires_at=now + timedelta(minutes=expires_minutes),
            )
        )
        full_name = user.full_name
        logger.info("Issued password reset token for user_id=%s", user.id)
        return raw_token, full_name, generic_msg


def validate_reset_token(raw_token: str) -> bool:
    """Return True if a raw reset token exists, is unused, and has not expired."""
    cleaned = (raw_token or "").strip()
    if not cleaned:
        return False
    token_hash = _hash_reset_token(cleaned)
    now = datetime.now(timezone.utc)
    with get_session() as session:
        rec = session.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )
        if rec is None or rec.used_at is not None:
            return False
        exp = rec.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        return exp > now


def reset_password_with_token(raw_token: str, new_password: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Validate token and new password, update bcrypt hash, and consume token."""
    ok, msg = validate_password(new_password)
    if not ok:
        return False, msg, None

    cleaned = (raw_token or "").strip()
    if not cleaned:
        return False, "Invalid or missing password reset token.", None

    token_hash = _hash_reset_token(cleaned)
    now = datetime.now(timezone.utc)

    with get_session() as session:
        rec = session.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )
        if rec is None or rec.used_at is not None:
            return False, "This reset link is invalid or has already been used.", None

        exp = rec.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= now:
            return False, "This reset link has expired. Please request a new one.", None

        user = session.get(User, rec.user_id)
        if user is None or not user.is_active:
            return False, "Account not found or inactive.", None

        user.password_hash = hash_password(new_password)
        rec.used_at = now
        user_info = _serialize_user(user)
        logger.info("Password reset completed for user_id=%s", user.id)
        return True, "Your password has been updated. You can now sign in.", user_info

