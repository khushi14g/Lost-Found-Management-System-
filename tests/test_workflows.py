"""End-to-end integration tests for auth, RBAC, reporting, AI matching, verification & handover."""

from __future__ import annotations

import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image
from sqlalchemy import inspect

from auth.rbac import can_access_page, can_view_private_contact
from auth.security import hash_password, verify_password
from database.connection import get_engine, init_db
from services import (
    analytics_service,
    auth_service,
    handover_service,
    matching_service,
    notification_service,
    report_service,
    verification_service,
)
from utils.file_utils import resolve_image_path, save_uploaded_image


class TestCompleteWorkflows(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(self._tmpdir.name) / "test_campus.db"
        self.db_url = f"sqlite:///{db_file.as_posix()}"
        init_db(custom_url=self.db_url, force=True)

    def tearDown(self) -> None:
        get_engine().dispose()
        self._tmpdir.cleanup()

    def test_all_seven_tables_created(self) -> None:
        tables = set(inspect(get_engine()).get_table_names())
        expected = {
            "users",
            "lost_items",
            "found_items",
            "potential_matches",
            "notifications",
            "verification_records",
            "handover_records",
        }
        self.assertTrue(expected.issubset(tables))

    def test_password_hashing_and_upload_validation(self) -> None:
        hashed = hash_password("SecurePass99")
        self.assertNotEqual(hashed, "SecurePass99")
        self.assertTrue(verify_password("SecurePass99", hashed))
        self.assertFalse(verify_password("WrongPass", hashed))

        # Disguised non-image rejected
        path, err = save_uploaded_image("fake.jpg", b"not-an-image", "lost")
        self.assertIsNone(path)
        self.assertTrue(err)

        # Path traversal rejected
        self.assertIsNone(resolve_image_path("../../config/settings.py"))

        # Valid image saved safely
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (20, 90, 200)).save(buf, format="PNG")
        saved, err2 = save_uploaded_image("bottle.png", buf.getvalue(), "lost")
        self.assertIsNotNone(saved)
        self.assertEqual(err2, "")
        resolved = resolve_image_path(saved)
        self.assertIsNotNone(resolved)
        if resolved and resolved.exists():
            resolved.unlink()

    def test_full_lost_found_match_verify_handover_flow(self) -> None:
        # 1. Create Admin & two Students
        admin, created = auth_service.ensure_admin_account("adm@test.edu", "AdminPass1")
        self.assertTrue(created)
        assert admin is not None

        owner, msg1 = auth_service.register_student(
            "Aarav Test", "aarav@test.edu", "Pass1234", "+91-9999900001", "CS101", "CSE"
        )
        finder, msg2 = auth_service.register_student(
            "Priya Test", "priya@test.edu", "Pass1234", "+91-9999900002", "CS102", "CSE"
        )
        self.assertIsNotNone(owner, msg1)
        self.assertIsNotNone(finder, msg2)
        assert owner is not None and finder is not None

        # Duplicate email rejected
        dup, _ = auth_service.register_student("Dup", "aarav@test.edu", "Pass1234")
        self.assertIsNone(dup)

        # RBAC check
        self.assertFalse(can_access_page("STUDENT", "Admin Dashboard"))
        self.assertTrue(can_access_page("ADMIN", "Admin Verification Panel"))
        self.assertFalse(can_view_private_contact(owner["id"], "STUDENT", owner["id"], finder["id"], "PENDING"))
        self.assertTrue(can_view_private_contact(owner["id"], "STUDENT", owner["id"], finder["id"], "APPROVED"))

        # 2. Submit Lost report
        lost, lost_matches, _ = report_service.create_lost_item(
            user_id=owner["id"],
            item_name="Milton Blue Water Bottle",
            category="Water Bottle / Lunchbox",
            brand="Milton",
            colour="Blue",
            description="Blue stainless steel insulated water bottle 1L with black lid and dent near base.",
            lost_location="Central Library",
            lost_date=date.today() - timedelta(days=1),
            secret_verification_clue="Tiny yellow sticker under the cap.",
        )
        self.assertIsNotNone(lost)
        self.assertEqual(lost_matches, [])

        # 3. Submit Found report -> automatic AI match created + Admin notified
        found, found_matches, _ = report_service.create_found_item(
            user_id=finder["id"],
            item_name="Blue Milton Steel Bottle",
            category="Water Bottle / Lunchbox",
            brand="Milton",
            colour="Navy Blue",
            description="Navy blue insulated stainless steel Milton water bottle with black cap and slight dent.",
            found_location="Central Library",
            found_date=date.today(),
        )
        self.assertIsNotNone(found)
        self.assertEqual(len(found_matches), 1)
        match_id = found_matches[0]["match_id"]

        # Admin got notifications; student has NOT been notified before review
        self.assertGreaterEqual(notification_service.get_unread_count(admin["id"]), 3)
        self.assertEqual(notification_service.get_unread_count(owner["id"]), 0)
        self.assertEqual(matching_service.get_matches_for_student(owner["id"]), [])

        # 4. Admin requests additional verification
        ok, _ = verification_service.admin_request_more_info(
            match_id, admin["id"], "What sticker is under the bottle cap?"
        )
        self.assertTrue(ok)
        self.assertEqual(notification_service.get_unread_count(owner["id"]), 1)

        # Student replies
        ok, _ = verification_service.student_submit_verification_response(
            match_id, owner["id"], "A tiny circular yellow sticker under the cap."
        )
        self.assertTrue(ok)

        # 5. Admin approves match
        ok, approve_msg = verification_service.admin_approve_match(
            match_id, admin["id"], notes="Sticker clue verified.", handover_location="Central Library Help Desk"
        )
        self.assertTrue(ok, approve_msg)
        student_view = matching_service.get_matches_for_student(owner["id"])
        self.assertEqual(len(student_view), 1)
        handover_code = student_view[0]["handover"]["handover_code"]
        self.assertEqual(len(handover_code), 6)
        self.assertIsNotNone(student_view[0]["found_item"]["finder_email"])

        # 6. Handover rejects wrong code, succeeds with correct code
        bad_ok, _ = handover_service.confirm_item_handover(match_id, admin["id"], "WRONG1")
        self.assertFalse(bad_ok)

        good_ok, _ = handover_service.confirm_item_handover(
            match_id, admin["id"], handover_code, "Central Library Help Desk", "ID checked."
        )
        self.assertTrue(good_ok)

        # Verify BOTH items are now RETURNED and analytics updated
        all_lost = report_service.get_lost_items()
        all_found = report_service.get_found_items()
        self.assertEqual(all_lost[0]["status"], "RETURNED")
        self.assertEqual(all_found[0]["status"], "RETURNED")

        stats = analytics_service.get_public_stats()
        self.assertEqual(stats["returned"], 1)
        self.assertEqual(stats["recovery_rate"], 100.0)


if __name__ == "__main__":
    unittest.main()

