"""
SQLAlchemy database engine, session factory, and initialization helpers.

Uses MySQL when DB credentials are configured in `.env`.
Automatically uses a local SQLite database (`data/campus_lost_found.db`) for
frictionless local development when MySQL credentials are not yet supplied.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Dict, Generator, Optional, Tuple

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from config.settings import settings
from database.models import Base
from utils.logger import get_logger

logger = get_logger(__name__)

_engine: Optional[Engine] = None
_SessionLocal: Optional[sessionmaker[Session]] = None
_backend_name: str = "uninitialized"
_active_url: str = ""


def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """SQLite disables FK constraints by default; turn them ON per connection."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def configure_database(custom_url: Optional[str] = None, force: bool = False) -> Tuple[Engine, str]:
    """Create or return the singleton SQLAlchemy engine and backend label."""
    global _engine, _SessionLocal, _backend_name, _active_url

    if _engine is not None and not force and custom_url is None:
        return _engine, _backend_name

    if custom_url:
        url = custom_url
        backend = "sqlite" if url.startswith("sqlite") else "mysql"
    else:
        url, backend = settings.get_effective_database_url()

    connect_args = {"check_same_thread": False} if backend == "sqlite" else {}
    engine_kwargs = {
        "pool_pre_ping": True,
        "future": True,
        "connect_args": connect_args,
    }
    if backend != "sqlite":
        engine_kwargs["pool_recycle"] = 1800

    engine = create_engine(url, **engine_kwargs)
    if backend == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)

    _engine = engine
    _SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _backend_name = backend
    _active_url = url
    logger.info("Configured database engine using backend=%s", backend)
    return _engine, _backend_name


def get_engine() -> Engine:
    """Return the active SQLAlchemy engine, initializing it if needed."""
    engine, _ = configure_database()
    return engine


def _ensure_handover_schedule_columns(engine: Engine) -> None:
    """Safely add handover scheduling columns to existing DBs without data loss."""
    inspector = inspect(engine)
    if "handover_records" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("handover_records")}
    needed = {
        "scheduled_date": "DATE NULL",
        "scheduled_time_slot": "VARCHAR(60) NULL",
        "schedule_status": "VARCHAR(32) NOT NULL DEFAULT 'SCHEDULED'",
        "owner_availability": "VARCHAR(32) NOT NULL DEFAULT 'PENDING'",
        "finder_availability": "VARCHAR(32) NOT NULL DEFAULT 'PENDING'",
        "reschedule_note": "TEXT NULL",
    }
    with engine.begin() as conn:
        for col_name, col_ddl in needed.items():
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE handover_records ADD COLUMN {col_name} {col_ddl}"))
                logger.info("Migrated handover_records: added column %s", col_name)


def init_db(custom_url: Optional[str] = None, force: bool = False) -> str:
    """Create all tables safely (idempotent) and return backend name."""
    engine, backend = configure_database(custom_url=custom_url, force=force)
    Base.metadata.create_all(bind=engine)
    _ensure_handover_schedule_columns(engine)
    logger.info("Database schema verified/created on backend=%s", backend)
    return backend


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session with automatic rollback on error."""
    if _SessionLocal is None:
        configure_database()
    assert _SessionLocal is not None
    session = _SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_db_connection() -> Tuple[bool, str]:
    """Execute a lightweight SELECT 1 probe against the active database."""
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True, f"Connected ({_backend_name.upper()})"
    except Exception as exc:
        logger.error("Database health check failed: %s", exc)
        return False, str(exc)


def get_db_backend_info() -> Dict[str, str]:
    """Return human-readable database backend metadata (no passwords exposed)."""
    if _engine is None:
        configure_database()
    if _backend_name == "sqlite":
        return {
            "backend": "SQLite (Local Dev Fallback)",
            "code": "sqlite",
            "note": "Set DB_USER and DB_PASSWORD in .env (with PyMySQL installed) to switch to MySQL.",
        }
    return {
        "backend": "MySQL (SQLAlchemy)",
        "code": "mysql",
        "note": f"Host: {settings.db_host}:{settings.db_port} / DB: {settings.db_name}",
    }

