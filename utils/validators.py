"""
Input validation helpers for registration, login, and item reports.

All functions return `(is_valid: bool, message: str)` so both UI forms and
service methods can surface clear, user-friendly validation errors.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Tuple

ValidationResult = Tuple[bool, str]

_EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
_PHONE_DIGITS_REGEX = re.compile(r"^\+?[\d\s\-()]{7,18}$")
_STUDENT_ID_REGEX = re.compile(r"^[A-Za-z0-9\-/]{3,30}$")


def validate_name(name: str, field_label: str = "Full name") -> ValidationResult:
    cleaned = (name or "").strip()
    if len(cleaned) < 2:
        return False, f"{field_label} must be at least 2 characters long."
    if len(cleaned) > 100:
        return False, f"{field_label} cannot exceed 100 characters."
    return True, ""


def validate_email(email: str) -> ValidationResult:
    cleaned = (email or "").strip().lower()
    if not cleaned:
        return False, "Email address is required."
    if not _EMAIL_REGEX.match(cleaned):
        return False, "Please enter a valid email address (e.g., student@campus.edu)."
    return True, ""


def validate_password(password: str) -> ValidationResult:
    if not password:
        return False, "Password is required."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if len(password) > 128:
        return False, "Password is too long."
    if not re.search(r"[A-Za-z]", password):
        return False, "Password must contain at least one letter."
    if not re.search(r"\d", password):
        return False, "Password must contain at least one number."
    return True, ""


def validate_phone(phone: str, required: bool = False) -> ValidationResult:
    cleaned = (phone or "").strip()
    if not cleaned:
        if required:
            return False, "Phone number is required."
        return True, ""
    if not _PHONE_DIGITS_REGEX.match(cleaned):
        return False, "Please enter a valid phone number."
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        return False, "Phone number must contain between 7 and 15 digits."
    return True, ""


def validate_student_id(student_id: str, required: bool = False) -> ValidationResult:
    cleaned = (student_id or "").strip()
    if not cleaned:
        if required:
            return False, "Student ID / Roll Number is required."
        return True, ""
    if not _STUDENT_ID_REGEX.match(cleaned):
        return False, "Student ID may only contain letters, numbers, '-', or '/'."
    return True, ""


def validate_report_text(
    value: str,
    field_label: str,
    min_len: int = 2,
    max_len: int = 120,
    required: bool = True,
) -> ValidationResult:
    cleaned = (value or "").strip()
    if not cleaned:
        if required:
            return False, f"{field_label} is required."
        return True, ""
    if len(cleaned) < min_len:
        return False, f"{field_label} must be at least {min_len} characters long."
    if len(cleaned) > max_len:
        return False, f"{field_label} cannot exceed {max_len} characters."
    return True, ""


def validate_item_date(item_date: date | None, field_label: str = "Date") -> ValidationResult:
    if item_date is None:
        return False, f"{field_label} is required."
    if item_date > date.today():
        return False, f"{field_label} cannot be in the future."
    if item_date.year < 2015:
        return False, f"Please enter a realistic {field_label.lower()}."
    return True, ""

