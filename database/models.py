"""
SQLAlchemy ORM models for all 7 relational tables.

Compatible with both MySQL (production target) and SQLite (local dev fallback).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    """Base declarative class for all ORM models."""


class User(Base):
    """1. Users table (Students and Admins)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    student_id: Mapped[Optional[str]] = mapped_column(String(40), unique=True, nullable=True)
    department: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="STUDENT", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    lost_items: Mapped[List["LostItem"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan"
    )
    found_items: Mapped[List["FoundItem"]] = relationship(
        back_populates="finder", cascade="all, delete-orphan"
    )
    notifications: Mapped[List["Notification"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class LostItem(Base):
    """2. Lost_Items table."""

    __tablename__ = "lost_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    brand: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    colour: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # Kept strictly private (visible only to the owner and Admins during verification)
    secret_verification_clue: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    lost_location: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    lost_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    owner: Mapped["User"] = relationship(back_populates="lost_items")
    potential_matches: Mapped[List["PotentialMatch"]] = relationship(
        back_populates="lost_item", cascade="all, delete-orphan"
    )


class FoundItem(Base):
    """3. Found_Items table."""

    __tablename__ = "found_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    item_name: Mapped[str] = mapped_column(String(140), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    brand: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    colour: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    found_location: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    found_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    current_custody: Mapped[str] = mapped_column(
        String(120), nullable=False, default="Campus Security / Lost & Found Desk"
    )
    image_path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="AVAILABLE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    finder: Mapped["User"] = relationship(back_populates="found_items")
    potential_matches: Mapped[List["PotentialMatch"]] = relationship(
        back_populates="found_item", cascade="all, delete-orphan"
    )


class PotentialMatch(Base):
    """4. Potential_Matches table (AI/ML suggested Lost–Found pairs)."""

    __tablename__ = "potential_matches"
    __table_args__ = (
        UniqueConstraint("lost_item_id", "found_item_id", name="uq_lost_found_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    lost_item_id: Mapped[int] = mapped_column(
        ForeignKey("lost_items.id", ondelete="CASCADE"), nullable=False, index=True
    )
    found_item_id: Mapped[int] = mapped_column(
        ForeignKey("found_items.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Aggregate & component scores (0.0 to 1.0)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    text_score: Mapped[float] = mapped_column(Float, nullable=False)
    image_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    image_method: Mapped[str] = mapped_column(String(60), nullable=False, default="not_compared")

    category_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    name_brand_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    description_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    colour_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    location_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    date_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    match_reasons: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )

    lost_item: Mapped["LostItem"] = relationship(back_populates="potential_matches")
    found_item: Mapped["FoundItem"] = relationship(back_populates="potential_matches")
    verifications: Mapped[List["VerificationRecord"]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    handover: Mapped[Optional["HandoverRecord"]] = relationship(
        back_populates="match", uselist=False, cascade="all, delete-orphan"
    )


class Notification(Base):
    """5. Notifications table (persistent in-app notifications)."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("potential_matches.id", ondelete="SET NULL"), nullable=True
    )
    notification_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship(back_populates="notifications")


class VerificationRecord(Base):
    """6. Verification_Records table (audit log of Admin reviews & student responses)."""

    __tablename__ = "verification_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("potential_matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    admin_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    student_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decision: Mapped[str] = mapped_column(String(40), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    match: Mapped["PotentialMatch"] = relationship(back_populates="verifications")
    admin: Mapped[Optional["User"]] = relationship(foreign_keys=[admin_id])
    student: Mapped[Optional["User"]] = relationship(foreign_keys=[student_id])


class HandoverRecord(Base):
    """7. Handover_Records table (tracks approval codes & final item returns)."""

    __tablename__ = "handover_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[int] = mapped_column(
        ForeignKey("potential_matches.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    confirmed_by_admin_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    handover_code: Mapped[str] = mapped_column(String(16), nullable=False)
    handover_location: Mapped[str] = mapped_column(
        String(140), nullable=False, default="Campus Security / Lost & Found Desk"
    )
    scheduled_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    scheduled_time_slot: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    schedule_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="SCHEDULED"
    )
    owner_availability: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING"
    )
    finder_availability: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING"
    )
    reschedule_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handover_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    handed_over_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    match: Mapped["PotentialMatch"] = relationship(back_populates="handover")
    confirmed_by_admin: Mapped[Optional["User"]] = relationship(foreign_keys=[confirmed_by_admin_id])


class PasswordResetToken(Base):
    """8. Password_Reset_Tokens table (single-use, expiring SHA-256 hashed tokens)."""

    __tablename__ = "password_reset_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    user: Mapped["User"] = relationship()

