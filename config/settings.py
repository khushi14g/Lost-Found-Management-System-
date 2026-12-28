"""
Centralized configuration module for the Smart Campus Lost & Found System.

This module keeps all environment variables, folder paths, AI matching weights,
upload limits, and status constants in ONE place so future phases never rely on
magic strings or hardcoded credentials.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple
from urllib.parse import quote_plus

# --- Base Directory Paths (OS-independent via pathlib) ---
BASE_DIR: Path = Path(__file__).resolve().parent.parent
UPLOADS_DIR: Path = BASE_DIR / "uploads"
LOST_UPLOADS_DIR: Path = UPLOADS_DIR / "lost"
FOUND_UPLOADS_DIR: Path = UPLOADS_DIR / "found"
DATA_DIR: Path = BASE_DIR / "data"
DEFAULT_SQLITE_PATH: Path = DATA_DIR / "campus_lost_found.db"
ASSETS_DIR: Path = BASE_DIR / "assets"
LOGS_DIR: Path = BASE_DIR / "logs"

# Load ONLY the project-local .env file (never walk up into parent directories).
# (Graceful fallback lets Phase 1 tests run even before pip install.)
try:
    from dotenv import load_dotenv

    _ENV_FILE = BASE_DIR / ".env"
    if _ENV_FILE.is_file():
        load_dotenv(dotenv_path=_ENV_FILE)
except ImportError:
    pass


def _get_bool(env_name: str, default: bool = False) -> bool:
    """Convert an environment variable string into a boolean safely."""
    raw = os.getenv(env_name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _get_int(env_name: str, default: int) -> int:
    """Convert an environment variable string into an integer safely."""
    raw = os.getenv(env_name)
    if raw is None or not raw.strip():
        return default
    return int(raw.strip())


def _get_float(env_name: str, default: float) -> float:
    """Convert an environment variable string into a float safely."""
    raw = os.getenv(env_name)
    if raw is None or not raw.strip():
        return default
    return float(raw.strip())


# --- Domain Constants (Single Source of Truth) ---
USER_ROLES: Tuple[str, ...] = ("STUDENT", "ADMIN")

LOST_ITEM_STATUSES: Tuple[str, ...] = (
    "OPEN",
    "POTENTIAL_MATCH",
    "UNDER_VERIFICATION",
    "APPROVED_FOR_HANDOVER",
    "RETURNED",
    "CLOSED",
)

FOUND_ITEM_STATUSES: Tuple[str, ...] = (
    "AVAILABLE",
    "POTENTIAL_MATCH",
    "UNDER_VERIFICATION",
    "APPROVED_FOR_HANDOVER",
    "RETURNED",
    "CLOSED",
)

MATCH_STATUSES: Tuple[str, ...] = (
    "PENDING",
    "NEEDS_MORE_INFO",
    "APPROVED",
    "REJECTED",
    "HANDOVER_COMPLETED",
)

VERIFICATION_DECISIONS: Tuple[str, ...] = (
    "APPROVED",
    "REJECTED",
    "MORE_INFO_REQUESTED",
)

NOTIFICATION_TYPES: Tuple[str, ...] = (
    "NEW_LOST_REPORT",
    "NEW_FOUND_REPORT",
    "NEW_POTENTIAL_MATCH",
    "POSSIBLE_MATCH_FOUND",
    "VERIFICATION_COMPLETED",
    "MORE_INFO_REQUESTED",
    "APPROVED_FOR_HANDOVER",
    "ITEM_RETURNED",
)

ITEM_CATEGORIES: Tuple[str, ...] = (
    "Electronics",
    "Mobile Phone",
    "Laptop / Tablet",
    "Wallet / Purse",
    "ID Card / Documents",
    "Keys",
    "Bag / Backpack",
    "Books / Stationery",
    "Water Bottle / Lunchbox",
    "Watch / Jewellery",
    "Eyewear / Glasses",
    "Headphones / Earbuds",
    "Clothing / Accessories",
    "Sports Equipment",
    "Other",
)

CAMPUS_LOCATIONS: Tuple[str, ...] = (
    "Main Gate",
    "Central Library",
    "Academic Block A",
    "Academic Block B",
    "Academic Block C",
    "Computer Science Lab",
    "Electronics Lab",
    "Auditorium",
    "Cafeteria / Canteen",
    "Sports Ground",
    "Gymnasium",
    "Parking Area",
    "Hostel Block",
    "Bus Stop",
    "Other",
)

ALLOWED_IMAGE_EXTENSIONS: Tuple[str, ...] = (".jpg", ".jpeg", ".png", ".webp")


@dataclass(frozen=True)
class Settings:
    """Immutable application settings loaded from environment variables."""

    # App metadata
    app_name: str = "Smart Campus Lost & Found"
    app_tagline: str = "AI/ML-Powered Campus Recovery System"
    app_env: str = field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    debug: bool = field(default_factory=lambda: _get_bool("APP_DEBUG", True))
    secret_key: str = field(default_factory=lambda: os.getenv("SECRET_KEY", ""))

    # Database configuration (values come strictly from environment variables)
    db_driver: str = field(default_factory=lambda: os.getenv("DB_DRIVER", "mysql+pymysql"))
    db_host: str = field(default_factory=lambda: os.getenv("DB_HOST", "localhost"))
    db_port: int = field(default_factory=lambda: _get_int("DB_PORT", 3306))
    db_name: str = field(default_factory=lambda: os.getenv("DB_NAME", "campus_lost_found"))
    db_user: str = field(default_factory=lambda: os.getenv("DB_USER", ""))
    db_password: str = field(default_factory=lambda: os.getenv("DB_PASSWORD", ""))
    database_url_override: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))

    # Security settings
    password_hash_rounds: int = field(default_factory=lambda: _get_int("PASSWORD_HASH_ROUNDS", 12))
    session_timeout_minutes: int = field(
        default_factory=lambda: _get_int("SESSION_TIMEOUT_MINUTES", 60)
    )

    # Upload settings
    max_image_size_mb: int = field(default_factory=lambda: _get_int("MAX_IMAGE_SIZE_MB", 5))

    # AI/ML Text Matching Configuration (Phase 7)
    matching_weights: Dict[str, float] = field(
        default_factory=lambda: {
            "category": 0.20,
            "name_and_brand": 0.20,
            "description": 0.25,
            "colour": 0.10,
            "location": 0.15,
            "date": 0.10,
        }
    )
    match_min_threshold: float = field(default_factory=lambda: _get_float("MATCH_MIN_THRESHOLD", 0.45))
    match_high_confidence_threshold: float = field(
        default_factory=lambda: _get_float("MATCH_HIGH_CONFIDENCE_THRESHOLD", 0.75)
    )
    date_match_window_days: int = field(
        default_factory=lambda: _get_int("DATE_MATCH_WINDOW_DAYS", 30)
    )

    # Future Feature Flag (Phase 10)
    image_matching_enabled: bool = field(
        default_factory=lambda: _get_bool("IMAGE_MATCHING_ENABLED", False)
    )
    image_blend_weight: float = field(
        default_factory=lambda: _get_float("IMAGE_BLEND_WEIGHT", 0.25)
    )

    # Optional SMTP Email Settings (for Forgot Password & security alerts)
    smtp_host: str = field(default_factory=lambda: os.getenv("SMTP_HOST", ""))
    smtp_port: int = field(default_factory=lambda: _get_int("SMTP_PORT", 587))
    smtp_user: str = field(default_factory=lambda: os.getenv("SMTP_USER", ""))
    smtp_password: str = field(default_factory=lambda: os.getenv("SMTP_PASSWORD", ""))
    smtp_from_email: str = field(
        default_factory=lambda: os.getenv("SMTP_FROM_EMAIL", "noreply@campus.edu")
    )
    smtp_use_tls: bool = field(default_factory=lambda: _get_bool("SMTP_USE_TLS", True))

    def is_smtp_configured(self) -> bool:
        """Return True if SMTP host and credentials are configured."""
        return bool(self.smtp_host.strip() and self.smtp_user.strip() and self.smtp_password)

    def is_db_configured(self) -> bool:
        """Return True if database credentials are supplied via environment."""
        if self.database_url_override.strip():
            return True
        return bool(self.db_user.strip() and self.db_password)

    def get_effective_database_url(self) -> Tuple[str, str]:
        """
        Return `(database_url, backend_name)`.

        Uses MySQL (or DATABASE_URL override) whenever configured via `.env`.
        When MySQL credentials are missing, cleanly falls back to a local
        SQLite database for development so the complete app remains runnable.
        """
        if self.is_db_configured():
            url = self.build_database_url()
            backend = "sqlite" if url.startswith("sqlite") else "mysql"
            return url, backend

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{DEFAULT_SQLITE_PATH.as_posix()}", "sqlite"

    def build_database_url(self) -> str:
        """
        Build a SQLAlchemy database URL safely from environment variables.

        Raises ValueError if required credentials are missing, preventing
        accidental fallback to hardcoded passwords.
        """
        if self.database_url_override.strip():
            return self.database_url_override.strip()

        if not self.is_db_configured():
            raise ValueError(
                "Database credentials are missing. Copy '.env.example' to '.env' "
                "and set DB_USER and DB_PASSWORD (or DATABASE_URL)."
            )

        encoded_user = quote_plus(self.db_user)
        encoded_password = quote_plus(self.db_password)
        return (
            f"{self.db_driver}://{encoded_user}:{encoded_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}?charset=utf8mb4"
        )

    def validate_matching_weights(self) -> bool:
        """
        Ensure all matching weights are non-negative and sum to 1.0 (100%).
        """
        if any(w < 0 for w in self.matching_weights.values()):
            raise ValueError("Matching weights cannot be negative.")
        total = sum(self.matching_weights.values())
        if not abs(total - 1.0) < 1e-6:
            raise ValueError(
                f"Matching weights must sum to 1.0 (100%), but got {total:.4f}."
            )
        return True


# Shared singleton-like instance imported across modules
settings = Settings()
