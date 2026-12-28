"""Real SQL analytics aggregations for Home, Student, and Admin dashboards."""

from __future__ import annotations

from typing import Any, Dict

from sqlalchemy import func, select

from database.connection import get_session
from database.models import FoundItem, LostItem, Notification, PotentialMatch, User


def get_public_stats() -> Dict[str, Any]:
    """Aggregate privacy-safe campus statistics for the Home Dashboard."""
    with get_session() as session:
        total_lost = int(session.scalar(select(func.count(LostItem.id))) or 0)
        total_found = int(session.scalar(select(func.count(FoundItem.id))) or 0)
        returned = int(
            session.scalar(select(func.count(LostItem.id)).where(LostItem.status == "RETURNED")) or 0
        )
        pending_matches = int(
            session.scalar(
                select(func.count(PotentialMatch.id)).where(PotentialMatch.status == "PENDING")
            )
            or 0
        )
        approved_matches = int(
            session.scalar(
                select(func.count(PotentialMatch.id)).where(
                    PotentialMatch.status.in_({"APPROVED", "HANDOVER_COMPLETED"})
                )
            )
            or 0
        )
        total_students = int(
            session.scalar(select(func.count(User.id)).where(User.role == "STUDENT")) or 0
        )
        recovery_rate = round((returned / total_lost) * 100, 1) if total_lost > 0 else 0.0
        return {
            "total_lost": total_lost,
            "total_found": total_found,
            "returned": returned,
            "pending_matches": pending_matches,
            "approved_matches": approved_matches,
            "total_students": total_students,
            "recovery_rate": recovery_rate,
        }


def get_student_stats(student_id: int) -> Dict[str, Any]:
    """Aggregate personal dashboard counts for a single student."""
    with get_session() as session:
        my_lost = int(
            session.scalar(select(func.count(LostItem.id)).where(LostItem.user_id == student_id)) or 0
        )
        my_found = int(
            session.scalar(select(func.count(FoundItem.id)).where(FoundItem.user_id == student_id)) or 0
        )
        my_returned = int(
            session.scalar(
                select(func.count(LostItem.id)).where(
                    LostItem.user_id == student_id, LostItem.status == "RETURNED"
                )
            )
            or 0
        )
        unread_notifs = int(
            session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.user_id == student_id, Notification.is_read.is_(False)
                )
            )
            or 0
        )
        action_needed = int(
            session.scalar(
                select(func.count(PotentialMatch.id))
                .join(LostItem, PotentialMatch.lost_item_id == LostItem.id)
                .where(
                    LostItem.user_id == student_id,
                    PotentialMatch.status == "NEEDS_MORE_INFO",
                )
            )
            or 0
        )
        return {
            "my_lost": my_lost,
            "my_found": my_found,
            "my_returned": my_returned,
            "unread_notifs": unread_notifs,
            "action_needed": action_needed,
        }


def get_admin_analytics() -> Dict[str, Any]:
    """Detailed category, status, and match breakdowns for Admin charts."""
    stats = get_public_stats()
    with get_session() as session:
        lost_by_cat = session.execute(
            select(LostItem.category, func.count(LostItem.id)).group_by(LostItem.category)
        ).all()
        found_by_cat = session.execute(
            select(FoundItem.category, func.count(FoundItem.id)).group_by(FoundItem.category)
        ).all()
        lost_by_status = session.execute(
            select(LostItem.status, func.count(LostItem.id)).group_by(LostItem.status)
        ).all()
        found_by_status = session.execute(
            select(FoundItem.status, func.count(FoundItem.id)).group_by(FoundItem.status)
        ).all()
        match_by_status = session.execute(
            select(PotentialMatch.status, func.count(PotentialMatch.id)).group_by(
                PotentialMatch.status
            )
        ).all()
        top_locations = session.execute(
            select(LostItem.lost_location, func.count(LostItem.id))
            .group_by(LostItem.lost_location)
            .order_by(func.count(LostItem.id).desc())
            .limit(8)
        ).all()

    return {
        **stats,
        "lost_by_category": {cat: int(cnt) for cat, cnt in lost_by_cat},
        "found_by_category": {cat: int(cnt) for cat, cnt in found_by_cat},
        "lost_by_status": {st: int(cnt) for st, cnt in lost_by_status},
        "found_by_status": {st: int(cnt) for st, cnt in found_by_status},
        "match_by_status": {st: int(cnt) for st, cnt in match_by_status},
        "top_locations": {loc: int(cnt) for loc, cnt in top_locations},
    }

