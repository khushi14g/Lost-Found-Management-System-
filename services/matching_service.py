"""
AI/ML Matching Orchestration Service.

Connects the real TF-IDF + Cosine Similarity text engine AND the real
MobileNetV2 / OpenCV visual similarity engine to the SQLAlchemy database.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from config.settings import settings
from database.connection import get_session
from database.models import FoundItem, LostItem, PotentialMatch
from ml_engine.explainability import build_match_reasons
from ml_engine.image_matcher import compare_images
from ml_engine.text_matcher import compare_items_text
from services.notification_service import notify_admins
from utils.file_utils import resolve_image_path
from utils.logger import get_logger

logger = get_logger(__name__)

_ACTIVE_LOST_STATUSES = {"OPEN", "POTENTIAL_MATCH", "UNDER_VERIFICATION"}
_ACTIVE_FOUND_STATUSES = {"AVAILABLE", "POTENTIAL_MATCH", "UNDER_VERIFICATION"}


def _lost_to_dict(item: LostItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "item_name": item.item_name,
        "category": item.category,
        "brand": item.brand,
        "colour": item.colour,
        "description": item.description,
        "lost_location": item.lost_location,
        "lost_date": item.lost_date,
        "image_path": item.image_path,
        "status": item.status,
    }


def _found_to_dict(item: FoundItem) -> Dict[str, Any]:
    return {
        "id": item.id,
        "user_id": item.user_id,
        "item_name": item.item_name,
        "category": item.category,
        "brand": item.brand,
        "colour": item.colour,
        "description": item.description,
        "found_location": item.found_location,
        "found_date": item.found_date,
        "current_custody": item.current_custody,
        "image_path": item.image_path,
        "status": item.status,
    }


def _score_pair(
    lost: LostItem,
    found: FoundItem,
    use_images: bool = True,
    allow_download: bool = False,
) -> Dict[str, Any]:
    """Compute real combined text + optional image similarity for one pair."""
    lost_d = _lost_to_dict(lost)
    found_d = _found_to_dict(found)

    text_res = compare_items_text(lost_d, found_d)
    img_score: Optional[float] = None
    img_method = "not_compared"

    if use_images and lost.image_path and found.image_path:
        lost_img_path = resolve_image_path(lost.image_path)
        found_img_path = resolve_image_path(found.image_path)
        img_res = compare_images(lost_img_path, found_img_path, allow_download=allow_download)
        img_score = img_res.score
        img_method = img_res.method

    if img_score is not None:
        img_w = max(0.0, min(0.5, settings.image_blend_weight))
        overall_score = round((1.0 - img_w) * text_res.overall_text_score + img_w * img_score, 4)
    else:
        overall_score = text_res.overall_text_score

    reasons = build_match_reasons(
        text_result=text_res,
        lost_category=lost.category,
        found_category=found.category,
        lost_location=lost.lost_location,
        found_location=found.found_location,
        lost_date=lost.lost_date,
        found_date=found.found_date,
        lost_colour=lost.colour,
        found_colour=found.colour,
        image_score=img_score,
        image_method=img_method,
    )

    return {
        "overall_score": overall_score,
        "text_score": text_res.overall_text_score,
        "image_score": img_score,
        "image_method": img_method,
        "category_score": text_res.category_score,
        "name_brand_score": text_res.name_brand_score,
        "description_score": text_res.description_score,
        "colour_score": text_res.colour_score,
        "location_score": text_res.location_score,
        "date_score": text_res.date_score,
        "match_reasons": reasons,
    }


def _upsert_match(
    session,
    lost: LostItem,
    found: FoundItem,
    scored: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Insert or update a PotentialMatch row; return metadata if newly created."""
    existing = session.scalar(
        select(PotentialMatch).where(
            PotentialMatch.lost_item_id == lost.id,
            PotentialMatch.found_item_id == found.id,
        )
    )
    reasons_json = json.dumps(scored["match_reasons"])

    if existing:
        # Never overwrite admin-reviewed decisions
        if existing.status in {"PENDING", "NEEDS_MORE_INFO"}:
            existing.overall_score = scored["overall_score"]
            existing.text_score = scored["text_score"]
            existing.image_score = scored["image_score"]
            existing.image_method = scored["image_method"]
            existing.category_score = scored["category_score"]
            existing.name_brand_score = scored["name_brand_score"]
            existing.description_score = scored["description_score"]
            existing.colour_score = scored["colour_score"]
            existing.location_score = scored["location_score"]
            existing.date_score = scored["date_score"]
            existing.match_reasons = reasons_json
        return None

    match = PotentialMatch(
        lost_item_id=lost.id,
        found_item_id=found.id,
        overall_score=scored["overall_score"],
        text_score=scored["text_score"],
        image_score=scored["image_score"],
        image_method=scored["image_method"],
        category_score=scored["category_score"],
        name_brand_score=scored["name_brand_score"],
        description_score=scored["description_score"],
        colour_score=scored["colour_score"],
        location_score=scored["location_score"],
        date_score=scored["date_score"],
        match_reasons=reasons_json,
        status="PENDING",
    )
    session.add(match)
    session.flush()

    if lost.status == "OPEN":
        lost.status = "POTENTIAL_MATCH"
    if found.status == "AVAILABLE":
        found.status = "POTENTIAL_MATCH"

    return {
        "match_id": match.id,
        "lost_item_name": lost.item_name,
        "found_item_name": found.item_name,
        "overall_score": match.overall_score,
    }


def _notify_new_matches(new_matches: List[Dict[str, Any]]) -> None:
    """Notify Admin(s) only — students are NOT notified until Admin approves."""
    for m in new_matches:
        pct = int(round(m["overall_score"] * 100))
        notify_admins(
            notification_type="NEW_POTENTIAL_MATCH",
            title=f"New Potential Match ({pct}%)",
            message=(
                f"AI flagged a potential match between Lost '{m['lost_item_name']}' "
                f"and Found '{m['found_item_name']}' (score: {pct}%). "
                "Please review in the Admin Verification Panel."
            ),
            match_id=m["match_id"],
        )


def match_new_lost_item(
    lost_item_id: int,
    min_threshold: Optional[float] = None,
    use_images: bool = True,
) -> List[Dict[str, Any]]:
    """Compare one newly submitted Lost Item against all active Found Items."""
    threshold = settings.match_min_threshold if min_threshold is None else min_threshold
    created_meta: List[Dict[str, Any]] = []

    with get_session() as session:
        lost = session.get(LostItem, lost_item_id)
        if not lost or lost.status not in _ACTIVE_LOST_STATUSES:
            return []

        found_items = session.scalars(
            select(FoundItem).where(FoundItem.status.in_(_ACTIVE_FOUND_STATUSES))
        ).all()

        for found in found_items:
            if found.user_id == lost.user_id:
                continue  # A student shouldn't auto-match their own lost & found entries
            scored = _score_pair(lost, found, use_images=use_images)
            if scored["overall_score"] >= threshold:
                info = _upsert_match(session, lost, found, scored)
                if info:
                    created_meta.append(info)

    _notify_new_matches(created_meta)
    logger.info("Matched lost_item_id=%s -> %d new matches", lost_item_id, len(created_meta))
    return created_meta


def match_new_found_item(
    found_item_id: int,
    min_threshold: Optional[float] = None,
    use_images: bool = True,
) -> List[Dict[str, Any]]:
    """Compare one newly submitted Found Item against all active Lost Items."""
    threshold = settings.match_min_threshold if min_threshold is None else min_threshold
    created_meta: List[Dict[str, Any]] = []

    with get_session() as session:
        found = session.get(FoundItem, found_item_id)
        if not found or found.status not in _ACTIVE_FOUND_STATUSES:
            return []

        lost_items = session.scalars(
            select(LostItem).where(LostItem.status.in_(_ACTIVE_LOST_STATUSES))
        ).all()

        for lost in lost_items:
            if lost.user_id == found.user_id:
                continue
            scored = _score_pair(lost, found, use_images=use_images)
            if scored["overall_score"] >= threshold:
                info = _upsert_match(session, lost, found, scored)
                if info:
                    created_meta.append(info)

    _notify_new_matches(created_meta)
    logger.info("Matched found_item_id=%s -> %d new matches", found_item_id, len(created_meta))
    return created_meta


def rematch_all_open_items(
    min_threshold: Optional[float] = None,
    use_images: bool = True,
) -> int:
    """Admin action: re-run AI matching across all active Lost & Found reports."""
    threshold = settings.match_min_threshold if min_threshold is None else min_threshold
    created_meta: List[Dict[str, Any]] = []

    with get_session() as session:
        lost_items = session.scalars(
            select(LostItem).where(LostItem.status.in_(_ACTIVE_LOST_STATUSES))
        ).all()
        found_items = session.scalars(
            select(FoundItem).where(FoundItem.status.in_(_ACTIVE_FOUND_STATUSES))
        ).all()

        for lost in lost_items:
            for found in found_items:
                if lost.user_id == found.user_id:
                    continue
                scored = _score_pair(lost, found, use_images=use_images)
                if scored["overall_score"] >= threshold:
                    info = _upsert_match(session, lost, found, scored)
                    if info:
                        created_meta.append(info)

    _notify_new_matches(created_meta)
    return len(created_meta)


def _serialize_match(match: PotentialMatch, include_private: bool = False) -> Dict[str, Any]:
    """Serialize PotentialMatch with strict privacy controls."""
    lost = match.lost_item
    found = match.found_item
    try:
        reasons = json.loads(match.match_reasons or "[]")
    except json.JSONDecodeError:
        reasons = []

    data: Dict[str, Any] = {
        "id": match.id,
        "status": match.status,
        "overall_score": match.overall_score,
        "text_score": match.text_score,
        "image_score": match.image_score,
        "image_method": match.image_method,
        "category_score": match.category_score,
        "name_brand_score": match.name_brand_score,
        "description_score": match.description_score,
        "colour_score": match.colour_score,
        "location_score": match.location_score,
        "date_score": match.date_score,
        "match_reasons": reasons,
        "created_at": match.created_at,
        "updated_at": match.updated_at,
        "lost_item": {
            "id": lost.id,
            "user_id": lost.user_id,
            "item_name": lost.item_name,
            "category": lost.category,
            "brand": lost.brand,
            "colour": lost.colour,
            "description": lost.description,
            "lost_location": lost.lost_location,
            "lost_date": lost.lost_date,
            "image_path": lost.image_path,
            "status": lost.status,
            "owner_name": lost.owner.full_name if include_private else "Protected Student",
            "owner_email": lost.owner.email if include_private else None,
            "owner_phone": lost.owner.phone if include_private else None,
            "owner_student_id": lost.owner.student_id if include_private else None,
            "secret_verification_clue": lost.secret_verification_clue if include_private else None,
        },
        "found_item": {
            "id": found.id,
            "user_id": found.user_id,
            "item_name": found.item_name,
            "category": found.category,
            "brand": found.brand,
            "colour": found.colour,
            "description": found.description,
            "found_location": found.found_location,
            "found_date": found.found_date,
            "current_custody": found.current_custody,
            "image_path": found.image_path,
            "status": found.status,
            "finder_name": found.finder.full_name if include_private else "Protected Student",
            "finder_email": found.finder.email if include_private else None,
            "finder_phone": found.finder.phone if include_private else None,
            "finder_student_id": found.finder.student_id if include_private else None,
        },
        "handover": None,
    }

    if match.handover:
        data["handover"] = {
            "id": match.handover.id,
            "handover_code": match.handover.handover_code if include_private else None,
            "handover_location": match.handover.handover_location,
            "scheduled_date": match.handover.scheduled_date,
            "scheduled_time_slot": match.handover.scheduled_time_slot,
            "schedule_status": match.handover.schedule_status,
            "owner_availability": match.handover.owner_availability,
            "finder_availability": match.handover.finder_availability,
            "reschedule_note": match.handover.reschedule_note,
            "handover_notes": match.handover.handover_notes,
            "handed_over_at": match.handover.handed_over_at,
        }

    return data


def get_matches(
    status: str = "ALL",
    min_score: float = 0.0,
    include_private: bool = False,
) -> List[Dict[str, Any]]:
    """Retrieve PotentialMatches ordered by highest overall score."""
    with get_session() as session:
        stmt = (
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item).joinedload(LostItem.owner),
                joinedload(PotentialMatch.found_item).joinedload(FoundItem.finder),
                joinedload(PotentialMatch.handover),
            )
            .where(PotentialMatch.overall_score >= min_score)
            .order_by(PotentialMatch.overall_score.desc(), PotentialMatch.created_at.desc())
        )
        if status and status != "ALL":
            stmt = stmt.where(PotentialMatch.status == status)
        rows = session.scalars(stmt).unique().all()
        return [_serialize_match(r, include_private=include_private) for r in rows]


def get_matches_for_student(student_id: int) -> List[Dict[str, Any]]:
    """
    Return matches involving the student that Admin has surfaced
    (`NEEDS_MORE_INFO`, `APPROVED`, `HANDOVER_COMPLETED`).

    Pending/rejected matches stay hidden from students until Admin review!
    Private contact details unlock ONLY when status is `APPROVED` or `HANDOVER_COMPLETED`.
    """
    visible_statuses = {"NEEDS_MORE_INFO", "APPROVED", "HANDOVER_COMPLETED"}
    with get_session() as session:
        stmt = (
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item).joinedload(LostItem.owner),
                joinedload(PotentialMatch.found_item).joinedload(FoundItem.finder),
                joinedload(PotentialMatch.handover),
            )
            .where(PotentialMatch.status.in_(visible_statuses))
            .order_by(PotentialMatch.updated_at.desc())
        )
        rows = session.scalars(stmt).unique().all()
        output: List[Dict[str, Any]] = []
        for r in rows:
            if student_id not in {r.lost_item.user_id, r.found_item.user_id}:
                continue
            allow_contact = r.status in {"APPROVED", "HANDOVER_COMPLETED"}
            serialized = _serialize_match(r, include_private=allow_contact)
            # Only the owner sees their own secret verification clue
            if r.lost_item.user_id != student_id:
                serialized["lost_item"]["secret_verification_clue"] = None
            output.append(serialized)
        return output


def get_match_by_id(match_id: int, include_private: bool = False) -> Optional[Dict[str, Any]]:
    with get_session() as session:
        stmt = (
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item).joinedload(LostItem.owner),
                joinedload(PotentialMatch.found_item).joinedload(FoundItem.finder),
                joinedload(PotentialMatch.handover),
            )
            .where(PotentialMatch.id == match_id)
        )
        row = session.scalars(stmt).unique().first()
        return _serialize_match(row, include_private=include_private) if row else None
