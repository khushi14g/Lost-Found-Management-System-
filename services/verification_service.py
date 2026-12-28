"""
Mandatory Admin Verification Workflow service.

Enforces the strict sequence:
- Pending AI match -> Admin reviews Lost & Found reports + owner secret clue
- Admin can APPROVE, REJECT, or REQUEST ADDITIONAL VERIFICATION
- Only AFTER approval are both students notified and given handover instructions
- Verification audit trail is stored in `verification_records`
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from auth.security import generate_handover_code
from database.connection import get_session
from database.models import HandoverRecord, PotentialMatch, VerificationRecord
from services.notification_service import create_notification, notify_admins
from utils.logger import get_logger

logger = get_logger(__name__)


def admin_approve_match(
    match_id: int,
    admin_id: int,
    notes: str = "",
    handover_location: str = "Campus Security / Lost & Found Desk",
    scheduled_date: Optional[date] = None,
    scheduled_time_slot: str = "",
) -> Tuple[bool, str]:
    """Approve a potential match, set handover schedule & code, and notify both students."""
    clean_notes = (notes or "").strip() or "Ownership details verified by Admin."
    clean_loc = (handover_location or "").strip() or "Campus Security / Lost & Found Desk"
    clean_slot = (scheduled_time_slot or "").strip() or None

    with get_session() as session:
        match = session.scalars(
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item),
                joinedload(PotentialMatch.found_item),
                joinedload(PotentialMatch.handover),
            )
            .where(PotentialMatch.id == match_id)
        ).unique().first()

        if not match:
            return False, "Potential match record not found."
        if match.status == "HANDOVER_COMPLETED":
            return False, "This match has already been returned and closed."

        match.status = "APPROVED"
        match.lost_item.status = "APPROVED_FOR_HANDOVER"
        match.found_item.status = "APPROVED_FOR_HANDOVER"

        session.add(
            VerificationRecord(
                match_id=match.id,
                admin_id=admin_id,
                decision="APPROVED",
                notes=clean_notes,
            )
        )

        if match.handover is None:
            code = generate_handover_code(6)
            session.add(
                HandoverRecord(
                    match_id=match.id,
                    handover_code=code,
                    handover_location=clean_loc,
                    scheduled_date=scheduled_date,
                    scheduled_time_slot=clean_slot,
                    schedule_status="SCHEDULED",
                    owner_availability="PENDING",
                    finder_availability="PENDING",
                )
            )
        else:
            code = match.handover.handover_code
            match.handover.handover_location = clean_loc
            match.handover.scheduled_date = scheduled_date
            match.handover.scheduled_time_slot = clean_slot
            match.handover.schedule_status = "SCHEDULED"
            match.handover.owner_availability = "PENDING"
            match.handover.finder_availability = "PENDING"

        lost_owner_id = match.lost_item.user_id
        found_owner_id = match.found_item.user_id
        lost_name = match.lost_item.item_name
        found_name = match.found_item.item_name

    schedule_text = ""
    if scheduled_date and clean_slot:
        schedule_text = f" Pickup Date: {scheduled_date.isoformat()}, Time: {clean_slot}."
    elif scheduled_date:
        schedule_text = f" Pickup Date: {scheduled_date.isoformat()}."
    elif clean_slot:
        schedule_text = f" Pickup Time: {clean_slot}."

    create_notification(
        user_id=lost_owner_id,
        match_id=match_id,
        notification_type="APPROVED_FOR_HANDOVER",
        title="Item Approved for Handover!",
        message=(
            f"Admin verified a match for your lost item '{lost_name}'. "
            f"Handover Location: {clean_loc}.{schedule_text} Your handover code: {code}. "
            "Bring your college ID card. Not free at this timing? Request a reschedule from AI Matching Results."
        ),
    )
    create_notification(
        user_id=found_owner_id,
        match_id=match_id,
        notification_type="APPROVED_FOR_HANDOVER",
        title="Match Approved — Pickup Timing Shared",
        message=(
            f"Admin approved the match for found item '{found_name}'. "
            f"Handover Location: {clean_loc}.{schedule_text} "
            f"Not free at this timing? Request a reschedule from AI Matching Results. Handover code: {code}."
        ),
    )

    logger.info("Admin id=%s approved match_id=%s", admin_id, match_id)
    return True, f"Match #{match_id} approved!{schedule_text} Handover code generated: {code}"


def admin_reject_match(match_id: int, admin_id: int, notes: str = "") -> Tuple[bool, str]:
    """Reject a potential match and safely reopen items if no other active match exists."""
    clean_notes = (notes or "").strip() or "Insufficient evidence that these items match."

    with get_session() as session:
        match = session.scalars(
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item),
                joinedload(PotentialMatch.found_item),
            )
            .where(PotentialMatch.id == match_id)
        ).unique().first()

        if not match:
            return False, "Potential match record not found."
        if match.status == "HANDOVER_COMPLETED":
            return False, "Cannot reject a completed handover."

        match.status = "REJECTED"
        session.add(
            VerificationRecord(
                match_id=match.id,
                admin_id=admin_id,
                decision="REJECTED",
                notes=clean_notes,
            )
        )

        # Reopen lost/found items only if no other active match remains
        other_lost_active = session.scalar(
            select(PotentialMatch.id).where(
                PotentialMatch.lost_item_id == match.lost_item_id,
                PotentialMatch.id != match.id,
                PotentialMatch.status.in_({"PENDING", "NEEDS_MORE_INFO", "APPROVED"}),
            )
        )
        if not other_lost_active and match.lost_item.status != "RETURNED":
            match.lost_item.status = "OPEN"

        other_found_active = session.scalar(
            select(PotentialMatch.id).where(
                PotentialMatch.found_item_id == match.found_item_id,
                PotentialMatch.id != match.id,
                PotentialMatch.status.in_({"PENDING", "NEEDS_MORE_INFO", "APPROVED"}),
            )
        )
        if not other_found_active and match.found_item.status != "RETURNED":
            match.found_item.status = "AVAILABLE"

    logger.info("Admin id=%s rejected match_id=%s", admin_id, match_id)
    return True, f"Match #{match_id} rejected and audit note recorded."


def admin_request_more_info(
    match_id: int,
    admin_id: int,
    question: str,
) -> Tuple[bool, str]:
    """Ask the lost-item owner for additional proof without revealing private details."""
    clean_q = (question or "").strip()
    if len(clean_q) < 5:
        return False, "Please write a clear verification question (at least 5 characters)."

    with get_session() as session:
        match = session.scalars(
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item),
                joinedload(PotentialMatch.found_item),
            )
            .where(PotentialMatch.id == match_id)
        ).unique().first()

        if not match:
            return False, "Potential match record not found."
        if match.status in {"APPROVED", "HANDOVER_COMPLETED"}:
            return False, "This match is already approved or completed."

        match.status = "NEEDS_MORE_INFO"
        match.lost_item.status = "UNDER_VERIFICATION"
        match.found_item.status = "UNDER_VERIFICATION"

        session.add(
            VerificationRecord(
                match_id=match.id,
                admin_id=admin_id,
                decision="MORE_INFO_REQUESTED",
                notes=clean_q,
            )
        )
        owner_id = match.lost_item.user_id
        lost_name = match.lost_item.item_name

    create_notification(
        user_id=owner_id,
        match_id=match_id,
        notification_type="MORE_INFO_REQUESTED",
        title="Additional Verification Requested",
        message=(
            f"Admin found a possible match for '{lost_name}' and requested extra "
            f"verification before approval: \"{clean_q}\". "
            "Please reply from your AI Matching Results page."
        ),
    )

    logger.info("Admin id=%s requested info on match_id=%s", admin_id, match_id)
    return True, f"Verification request sent to student for Match #{match_id}."


def student_submit_verification_response(
    match_id: int,
    student_id: int,
    response_text: str,
) -> Tuple[bool, str]:
    """Allow the owning student to respond to an Admin verification question."""
    clean_resp = (response_text or "").strip()
    if len(clean_resp) < 5:
        return False, "Please provide a meaningful response (at least 5 characters)."

    with get_session() as session:
        match = session.scalars(
            select(PotentialMatch)
            .options(joinedload(PotentialMatch.lost_item))
            .where(PotentialMatch.id == match_id)
        ).unique().first()

        if not match:
            return False, "Match record not found."
        if match.lost_item.user_id != student_id:
            return False, "Only the owner of the lost item can respond to this request."
        if match.status != "NEEDS_MORE_INFO":
            return False, "This match is not currently awaiting verification info."

        session.add(
            VerificationRecord(
                match_id=match.id,
                student_id=student_id,
                decision="STUDENT_RESPONSE",
                notes=clean_resp,
            )
        )
        item_name = match.lost_item.item_name

    notify_admins(
        notification_type="VERIFICATION_COMPLETED",
        title="Student Verification Response Received",
        message=(
            f"The owner responded to verification for Match #{match_id} ('{item_name}'): "
            f"\"{clean_resp[:160]}\". Please review in the Admin Verification Panel."
        ),
        match_id=match_id,
    )
    return True, "Your verification response has been submitted to the Admin."


def get_verification_history(match_id: int) -> List[Dict[str, Any]]:
    """Return ordered audit trail of Admin reviews and student responses."""
    with get_session() as session:
        stmt = (
            select(VerificationRecord)
            .options(
                joinedload(VerificationRecord.admin),
                joinedload(VerificationRecord.student),
            )
            .where(VerificationRecord.match_id == match_id)
            .order_by(VerificationRecord.created_at.asc())
        )
        rows = session.scalars(stmt).all()
        return [
            {
                "id": r.id,
                "decision": r.decision,
                "notes": r.notes,
                "actor_name": (
                    r.admin.full_name
                    if r.admin
                    else (r.student.full_name if r.student else "System")
                ),
                "actor_role": "ADMIN" if r.admin else "STUDENT",
                "created_at": r.created_at,
            }
            for r in rows
        ]

