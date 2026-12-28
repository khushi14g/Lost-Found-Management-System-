"""Database package: SQLAlchemy engine, sessions, and 7 relational ORM models."""

from database.connection import (
    check_db_connection,
    configure_database,
    get_db_backend_info,
    get_engine,
    get_session,
    init_db,
)
from database.models import (
    Base,
    FoundItem,
    HandoverRecord,
    LostItem,
    Notification,
    PasswordResetToken,
    PotentialMatch,
    User,
    VerificationRecord,
)

__all__ = [
    "Base",
    "User",
    "LostItem",
    "FoundItem",
    "PotentialMatch",
    "Notification",
    "VerificationRecord",
    "HandoverRecord",
    "PasswordResetToken",
    "configure_database",
    "get_engine",
    "get_session",
    "init_db",
    "check_db_connection",
    "get_db_backend_info",
]
