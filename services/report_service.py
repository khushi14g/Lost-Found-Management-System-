"""Lost & Found item reporting service with automatic AI matching & notifications."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from database.connection import get_session
from database.models import FoundItem, LostItem
from services.matching_service import match_new_found_item, match_new_lost_item
from services.notification_service import notify_admins
from utils.logger import get_logger
from utils.validators import validate_item_date, validate_report_text

logger = get_logger(__name__)


def _serialize_lost(item: LostItem, include_owner: bool = False, include_clue: bool = False) -> Dict[str, Any]:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "item_name": item.item_name,
        "category": item.category,
        "brand": item.brand or "",
        "colour": item.colour or "",
        "description": item.description,
        "secret_verification_clue": item.secret_verification_clue if include_clue else None,
        "lost_location": item.lost_location,
        "lost_date": item.lost_date,
        "image_path": item.image_path,
        "status": item.status,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "owner_name": item.owner.full_name if include_owner else "Protected Student",
        "owner_email": item.owner.email if include_owner else None,
        "owner_phone": item.owner.phone if include_owner else None,
    }


def _serialize_found(item: FoundItem, include_finder: bool = False) -> Dict[str, Any]:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "item_name": item.item_name,
        "category": item.category,
        "brand": item.brand or "",
        "colour": item.colour or "",
        "description": item.description,
        "found_location": item.found_location,
        "found_date": item.found_date,
        "current_custody": item.current_custody,
        "image_path": item.image_path,
        "status": item.status,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "finder_name": item.finder.full_name if include_finder else "Protected Student",
        "finder_email": item.finder.email if include_finder else None,
        "finder_phone": item.finder.phone if include_finder else None,
    }


def create_lost_item(
    user_id: int,
    item_name: str,
    category: str,
    brand: str,
    colour: str,
    description: str,
    lost_location: str,
    lost_date: date,
    secret_verification_clue: str = "",
    image_path: Optional[str] = None,
    run_matching: bool = True,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Validate, persist a Lost Item report, notify Admins, and run AI matching."""
    checks = [
        validate_report_text(item_name, "Item name", min_len=2, max_len=140),
        validate_report_text(category, "Category", min_len=2, max_len=80),
        validate_report_text(brand, "Brand", min_len=1, max_len=80, required=False),
        validate_report_text(colour, "Colour", min_len=2, max_len=60, required=False),
        validate_report_text(description, "Description", min_len=10, max_len=1500),
        validate_report_text(lost_location, "Lost location", min_len=2, max_len=120),
        validate_item_date(lost_date, "Lost date"),
    ]
    for ok, msg in checks:
        if not ok:
            return None, [], msg

    with get_session() as session:
        item = LostItem(
            user_id=user_id,
            item_name=item_name.strip(),
            category=category.strip(),
            brand=brand.strip() or None,
            colour=colour.strip() or None,
            description=description.strip(),
            secret_verification_clue=secret_verification_clue.strip() or None,
            lost_location=lost_location.strip(),
            lost_date=lost_date,
            image_path=image_path,
            status="OPEN",
        )
        session.add(item)
        session.flush()
        item_id = item.id
        serialized = _serialize_lost(item, include_clue=True)

    notify_admins(
        notification_type="NEW_LOST_REPORT",
        title="New Lost Item Report",
        message=f"Lost report #{item_id}: '{item_name.strip()}' ({category}) near {lost_location}.",
    )

    matches: List[Dict[str, Any]] = []
    if run_matching:
        matches = match_new_lost_item(item_id)

    logger.info("Created lost report #%s (matches found: %d)", item_id, len(matches))
    return serialized, matches, "Lost item report submitted successfully."


def create_found_item(
    user_id: int,
    item_name: str,
    category: str,
    brand: str,
    colour: str,
    description: str,
    found_location: str,
    found_date: date,
    current_custody: str = "Campus Security / Lost & Found Desk",
    image_path: Optional[str] = None,
    run_matching: bool = True,
) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], str]:
    """Validate, persist a Found Item report, notify Admins, and run AI matching."""
    checks = [
        validate_report_text(item_name, "Item name", min_len=2, max_len=140),
        validate_report_text(category, "Category", min_len=2, max_len=80),
        validate_report_text(brand, "Brand", min_len=1, max_len=80, required=False),
        validate_report_text(colour, "Colour", min_len=2, max_len=60, required=False),
        validate_report_text(description, "Description", min_len=10, max_len=1500),
        validate_report_text(found_location, "Found location", min_len=2, max_len=120),
        validate_item_date(found_date, "Found date"),
    ]
    for ok, msg in checks:
        if not ok:
            return None, [], msg

    with get_session() as session:
        item = FoundItem(
            user_id=user_id,
            item_name=item_name.strip(),
            category=category.strip(),
            brand=brand.strip() or None,
            colour=colour.strip() or None,
            description=description.strip(),
            found_location=found_location.strip(),
            found_date=found_date,
            current_custody=current_custody.strip() or "Campus Security / Lost & Found Desk",
            image_path=image_path,
            status="AVAILABLE",
        )
        session.add(item)
        session.flush()
        item_id = item.id
        serialized = _serialize_found(item)

    notify_admins(
        notification_type="NEW_FOUND_REPORT",
        title="New Found Item Report",
        message=f"Found report #{item_id}: '{item_name.strip()}' ({category}) near {found_location}.",
    )

    matches: List[Dict[str, Any]] = []
    if run_matching:
        matches = match_new_found_item(item_id)

    logger.info("Created found report #%s (matches found: %d)", item_id, len(matches))
    return serialized, matches, "Found item report submitted successfully."


def get_lost_items(
    search: str = "",
    category: str = "ALL",
    status: str = "ALL",
    user_id: Optional[int] = None,
    include_owner: bool = False,
    include_clue: bool = False,
) -> List[Dict[str, Any]]:
    """Query Lost Items with optional search, category, status, and owner filters."""
    with get_session() as session:
        stmt = select(LostItem).options(joinedload(LostItem.owner)).order_by(LostItem.created_at.desc())
        if user_id is not None:
            stmt = stmt.where(LostItem.user_id == user_id)
        if category and category != "ALL":
            stmt = stmt.where(LostItem.category == category)
        if status and status != "ALL":
            stmt = stmt.where(LostItem.status == status)
        rows = session.scalars(stmt).all()

        term = search.strip().lower()
        out: List[Dict[str, Any]] = []
        for r in rows:
            if term and not any(
                term in (val or "").lower()
                for val in (r.item_name, r.brand, r.colour, r.description, r.lost_location, r.category)
            ):
                continue
            out.append(_serialize_lost(r, include_owner=include_owner, include_clue=include_clue))
        return out


def get_found_items(
    search: str = "",
    category: str = "ALL",
    status: str = "ALL",
    user_id: Optional[int] = None,
    include_finder: bool = False,
) -> List[Dict[str, Any]]:
    """Query Found Items with optional search, category, status, and finder filters."""
    with get_session() as session:
        stmt = select(FoundItem).options(joinedload(FoundItem.finder)).order_by(FoundItem.created_at.desc())
        if user_id is not None:
            stmt = stmt.where(FoundItem.user_id == user_id)
        if category and category != "ALL":
            stmt = stmt.where(FoundItem.category == category)
        if status and status != "ALL":
            stmt = stmt.where(FoundItem.status == status)
        rows = session.scalars(stmt).all()

        term = search.strip().lower()
        out: List[Dict[str, Any]] = []
        for r in rows:
            if term and not any(
                term in (val or "").lower()
                for val in (r.item_name, r.brand, r.colour, r.description, r.found_location, r.category)
            ):
                continue
            out.append(_serialize_found(r, include_finder=include_finder))
        return out


def close_lost_item(item_id: int, acting_user_id: int, is_admin: bool = False) -> Tuple[bool, str]:
    with get_session() as session:
        item = session.get(LostItem, item_id)
        if not item:
            return False, "Lost report not found."
        if not is_admin and item.user_id != acting_user_id:
            return False, "You are not authorized to close this report."
        if item.status == "RETURNED":
            return False, "Returned items cannot be closed manually."
        item.status = "CLOSED"
        return True, f"Lost report #{item_id} marked as CLOSED."


def close_found_item(item_id: int, acting_user_id: int, is_admin: bool = False) -> Tuple[bool, str]:
    with get_session() as session:
        item = session.get(FoundItem, item_id)
        if not item:
            return False, "Found report not found."
        if not is_admin and item.user_id != acting_user_id:
            return False, "You are not authorized to close this report."
        if item.status == "RETURNED":
            return False, "Returned items cannot be closed manually."
        item.status = "CLOSED"
        return True, f"Found report #{item_id} marked as CLOSED."

