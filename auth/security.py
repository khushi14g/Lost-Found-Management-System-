"""
Cryptographic password hashing and handover code generation helpers.

Uses bcrypt with a configurable salt cost factor from `config.settings`.
"""

from __future__ import annotations

import secrets
import string

import bcrypt

from config.settings import settings

_HANDOVER_ALPHABET = string.ascii_uppercase + string.digits


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using bcrypt with a random per-user salt."""
    if not plain_password:
        raise ValueError("Password cannot be empty.")
    rounds = max(4, min(14, settings.password_hash_rounds))
    salt = bcrypt.gensalt(rounds=rounds)
    hashed = bcrypt.hashpw(plain_password.encode("utf-8"), salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against its stored bcrypt hash."""
    if not plain_password or not password_hash:
        return False
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            password_hash.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False


def generate_handover_code(length: int = 6) -> str:
    """Generate a cryptographically random handover verification code."""
    return "".join(secrets.choice(_HANDOVER_ALPHABET) for _ in range(length))

