"""Secure Item Handover & Return Confirmation service."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from database.connection import get_session
from database.models import FoundItem, HandoverRecord, LostItem, PotentialMatch
from services.notification_service import create_notification, notify_admins
from utils.logger import get_logger

logger = get_logger(__name__)


def get_approved_matches_for_handover() -> List[Dict[str, Any]]:
    """Return all APPROVED matches waiting for physical item handover."""
    with get_session() as session:
        stmt = (
            select(PotentialMatch)
            .options(
                joinedload(PotentialMatch.lost_item).joinedload(LostItem.owner),
                joinedload(PotentialMatch.found_item).joinedload(FoundItem.finder),
                joinedload(PotentialMatch.handover),
            )
            .where(PotentialMatch.status == "APPROVED")
            .order_by(PotentialMatch.updated_at.desc())
        )
        rows = session.scalars(stmt).unique().all()
        return [
            {
                "match_id": r.id,
                "overall_score": r.overall_score,
                "lost_item_name": r.lost_item.item_name,
                "lost_item_category": r.lost_item.category,
                "lost_owner_name": r.lost_item.owner.full_name,
                "lost_owner_email": r.lost_item.owner.email,
                "found_item_name": r.found_item.item_name,
                "finder_name": r.found_item.finder.full_name,
                "finder_email": r.found_item.finder.email,
                "handover_code": r.handover.handover_code if r.handover else "",
                "handover_location": r.handover.handover_location if r.handover else "",
                "scheduled_date": r.handover.scheduled_date if r.handover else None,
                "scheduled_time_slot": r.handover.scheduled_time_slot if r.handover else "",
                "schedule_status": r.handover.schedule_status if r.handover else "SCHEDULED",
                "owner_availability": r.handover.owner_availability if r.handover else "PENDING",
                "finder_availability": r.handover.finder_availability if r.handover else "PENDING",
                "reschedule_note": r.handover.reschedule_note if r.handover else "",
                "lost_image_path": r.lost_item.image_path,
                "found_image_path": r.found_item.image_path,
            }
            for r in rows
        ]


def admin_update_handover_schedule(
    match_id: int,
    admin_id: int,
    scheduled_date: Optional[date],
    scheduled_time_slot: str,
    handover_location: str = "",
    note: str = "",
) -> Tuple[bool, str]:
    """Set or reschedule pickup date/time/location and notify BOTH students."""
    clean_slot = (scheduled_time_slot or "").strip()
    if not scheduled_date or not clean_slot:
        return False, "Please select both a pickup date and time slot."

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

        if not match or not match.handover:
            return False, "Approved handover record not found."
        if match.status != "APPROVED":
            return False, "Only approved matches can be scheduled or rescheduled."

        match.handover.scheduled_date = scheduled_date
        match.handover.scheduled_time_slot = clean_slot
        if handover_location.strip():
            match.handover.handover_location = handover_location.strip()
        match.handover.schedule_status = "SCHEDULED"
        match.handover.owner_availability = "PENDING"
        match.handover.finder_availability = "PENDING"
        match.handover.reschedule_note = note.strip() or None

        lost_owner_id = match.lost_item.user_id
        found_owner_id = match.found_item.user_id
        lost_name = match.lost_item.item_name
        final_loc = match.handover.handover_location
        code = match.handover.handover_code

    extra = f" Admin note: {note.strip()}." if note.strip() else ""
    msg = (
        f"Handover schedule updated for '{lost_name}'. "
        f"New Date: {scheduled_date.isoformat()}, Time: {clean_slot}, Location: {final_loc}. "
        f"Handover Code: {code}.{extra} Please confirm if you are free."
    )
    create_notification(
        user_id=lost_owner_id,
        match_id=match_id,
        notification_type="APPROVED_FOR_HANDOVER",
        title="Pickup Timing Updated — Please Confirm",
        message=msg,
    )
    create_notification(
        user_id=found_owner_id,
        match_id=match_id,
        notification_type="APPROVED_FOR_HANDOVER",
        title="Pickup Timing Updated — Please Confirm",
        message=msg,
    )
    logger.info("Admin id=%s updated schedule for match_id=%s", admin_id, match_id)
    return True, f"Pickup schedule updated ({scheduled_date.isoformat()}, {clean_slot}). Both students notified!"


def student_respond_handover_schedule(
    match_id: int,
    student_id: int,
    availability: str,
    preferred_note: str = "",
) -> Tuple[bool, str]:
    """Allow Owner OR Finder to confirm availability or request a reschedule."""
    clean_avail = (availability or "").strip().upper()
    if clean_avail not in {"AVAILABLE", "NOT_FREE"}:
        return False, "Invalid availability response."

    clean_note = (preferred_note or "").strip()
    if clean_avail == "NOT_FREE" and len(clean_note) < 5:
        return False, "Please mention your preferred date/time or reason so Admin can reschedule."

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

        if not match or not match.handover:
            return False, "Handover record not found."
        if match.status != "APPROVED":
            return False, "This handover is no longer pending."

        if student_id == match.lost_item.user_id:
            match.handover.owner_availability = clean_avail
            actor_role = "Owner"
        elif student_id == match.found_item.user_id:
            match.handover.finder_availability = clean_avail
            actor_role = "Finder"
        else:
            return False, "You are not authorized to respond to this handover schedule."

        if clean_avail == "NOT_FREE":
            match.handover.schedule_status = "RESCHEDULE_REQUESTED"
            match.handover.reschedule_note = f"{actor_role}: {clean_note}"
        else:
            if (
                match.handover.owner_availability == "AVAILABLE"
                and match.handover.finder_availability == "AVAILABLE"
            ):
                match.handover.schedule_status = "CONFIRMED"
            elif match.handover.schedule_status != "RESCHEDULE_REQUESTED":
                match.handover.schedule_status = "SCHEDULED"

        lost_name = match.lost_item.item_name
        sched_status = match.handover.schedule_status

    if clean_avail == "NOT_FREE":
        notify_admins(
            notification_type="MORE_INFO_REQUESTED",
            title=f"Reschedule Requested — Match #{match_id}",
            message=(
                f"{actor_role} is NOT FREE for the scheduled handover of '{lost_name}'. "
                f"Request: \"{clean_note}\". Please set a new date/time on Item Return Confirmation."
            ),
            match_id=match_id,
        )
        return True, "Reschedule request sent to the Admin. Both students will be notified once a new slot is set."

    if sched_status == "CONFIRMED":
        notify_admins(
            notification_type="VERIFICATION_COMPLETED",
            title=f"Both Students Confirmed — Match #{match_id}",
            message=f"Both Owner and Finder confirmed availability for '{lost_name}' handover!",
            match_id=match_id,
        )
    return True, "Thank you! Your availability has been confirmed."


def confirm_item_handover(
    match_id: int,
    admin_id: int,
    entered_code: str,
    handover_location: str = "Campus Security / Lost & Found Desk",
    handover_notes: str = "",
) -> Tuple[bool, str]:
    """
    Verify handover code, mark match HANDOVER_COMPLETED, update BOTH items
    to RETURNED, and notify both students.
    """
    clean_code = (entered_code or "").strip().upper()
    if not clean_code:
        return False, "Please enter the handover verification code."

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
            return False, "Match record not found."
        if match.status != "APPROVED":
            return False, f"Match must be APPROVED before handover (current: {match.status})."
        if not match.handover:
            return False, "Handover record missing for this approved match."
        if match.handover.handover_code.upper() != clean_code:
            return False, "Invalid handover code! Please verify the code with the student."

        match.handover.confirmed_by_admin_id = admin_id
        match.handover.handover_location = handover_location.strip() or match.handover.handover_location
        match.handover.handover_notes = handover_notes.strip() or "Confirmed in person with college ID."
        match.handover.handed_over_at = datetime.now(timezone.utc)

        match.status = "HANDOVER_COMPLETED"
        match.lost_item.status = "RETURNED"
        match.found_item.status = "RETURNED"

        lost_owner_id = match.lost_item.user_id
        found_owner_id = match.found_item.user_id
        lost_name = match.lost_item.item_name
        found_name = match.found_item.item_name
        final_loc = match.handover.handover_location

    create_notification(
        user_id=lost_owner_id,
        match_id=match_id,
        notification_type="ITEM_RETURNED",
        title="Item Successfully Returned!",
        message=f"Your lost item '{lost_name}' has been marked RETURNED at {final_loc}.",
    )
    create_notification(
        user_id=found_owner_id,
        match_id=match_id,
        notification_type="ITEM_RETURNED",
        title="Thank You — Item Returned to Owner",
        message=f"Found item '{found_name}' has been safely returned to its verified owner at {final_loc}.",
    )

    logger.info("Admin id=%s confirmed handover for match_id=%s", admin_id, match_id)
    return True, f"Handover confirmed! Both items for Match #{match_id} are now marked RETURNED."


def get_handover_records() -> List[Dict[str, Any]]:
    """Return completed handover records for Admin audit history."""
    with get_session() as session:
        stmt = (
            select(HandoverRecord)
            .options(
                joinedload(HandoverRecord.match)
                .joinedload(PotentialMatch.lost_item)
                .joinedload(LostItem.owner),
                joinedload(HandoverRecord.match)
                .joinedload(PotentialMatch.found_item)
                .joinedload(FoundItem.finder),
                joinedload(HandoverRecord.confirmed_by_admin),
            )
            .where(HandoverRecord.handed_over_at.is_not(None))
            .order_by(HandoverRecord.handed_over_at.desc())
        )
        rows = session.scalars(stmt).unique().all()
        return [
            {
                "id": r.id,
                "match_id": r.match_id,
                "lost_item_name": r.match.lost_item.item_name,
                "found_item_name": r.match.found_item.item_name,
                "owner_name": r.match.lost_item.owner.full_name,
                "finder_name": r.match.found_item.finder.full_name,
                "confirmed_by": r.confirmed_by_admin.full_name if r.confirmed_by_admin else "Admin",
                "handover_location": r.handover_location,
                "handover_notes": r.handover_notes or "",
                "handed_over_at": r.handed_over_at,
            }
            for r in rows
        ]

