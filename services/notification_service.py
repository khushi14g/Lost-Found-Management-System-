"""In-app database-backed notification service."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy import func, select, update

from database.connection import get_session
from database.models import Notification, User


def create_notification(
    user_id: int,
    notification_type: str,
    title: str,
    message: str,
    match_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Persist a new notification for a specific user."""
    with get_session() as session:
        notif = Notification(
            user_id=user_id,
            match_id=match_id,
            notification_type=notification_type,
            title=title,
            message=message,
            is_read=False,
        )
        session.add(notif)
        session.flush()
        return {
            "id": notif.id,
            "user_id": notif.user_id,
            "match_id": notif.match_id,
            "notification_type": notif.notification_type,
            "title": notif.title,
            "message": notif.message,
            "is_read": notif.is_read,
            "created_at": notif.created_at,
        }


def notify_admins(
    notification_type: str,
    title: str,
    message: str,
    match_id: Optional[int] = None,
) -> int:
    """Create a notification for every active Admin user."""
    with get_session() as session:
        admins = session.scalars(
            select(User).where(User.role == "ADMIN", User.is_active.is_(True))
        ).all()
        for admin in admins:
            session.add(
                Notification(
                    user_id=admin.id,
                    match_id=match_id,
                    notification_type=notification_type,
                    title=title,
                    message=message,
                    is_read=False,
                )
            )
        return len(admins)


def get_user_notifications(
    user_id: int,
    unread_only: bool = False,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """Fetch notifications for a user ordered newest first."""
    with get_session() as session:
        stmt = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            stmt = stmt.where(Notification.is_read.is_(False))
        stmt = stmt.order_by(Notification.created_at.desc()).limit(limit)
        rows = session.scalars(stmt).all()
        return [
            {
                "id": r.id,
                "user_id": r.user_id,
                "match_id": r.match_id,
                "notification_type": r.notification_type,
                "title": r.title,
                "message": r.message,
                "is_read": r.is_read,
                "created_at": r.created_at,
            }
            for r in rows
        ]


def get_unread_count(user_id: int) -> int:
    """Return count of unread notifications for a user."""
    with get_session() as session:
        count = session.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        return int(count or 0)


def mark_as_read(notification_id: int, user_id: int) -> bool:
    """Mark a single notification as read (scoped strictly to owner)."""
    with get_session() as session:
        result = session.execute(
            update(Notification)
            .where(Notification.id == notification_id, Notification.user_id == user_id)
            .values(is_read=True)
        )
        return bool(result.rowcount)


def mark_all_as_read(user_id: int) -> int:
    """Mark all unread notifications for a user as read."""
    with get_session() as session:
        result = session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        return int(result.rowcount or 0)

