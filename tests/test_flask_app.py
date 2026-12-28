"""End-to-end Flask web application test suite using Flask test_client."""

from __future__ import annotations

import io
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image

from database.connection import get_engine
from flask_app import create_app
from services import auth_service, handover_service, matching_service, report_service


def _extract_csrf(html_bytes: bytes) -> str:
    match = re.search(rb'name="_csrf_token"\s+value="([^"]+)"', html_bytes)
    if not match:
        raise AssertionError("CSRF token not found in rendered HTML.")
    return match.group(1).decode("utf-8")


class TestFlaskApp(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        db_file = Path(self._tmpdir.name) / "flask_test.db"
        self.app = create_app(
            {
                "TESTING": True,
                "DATABASE_URL": f"sqlite:///{db_file.as_posix()}",
                "CSRF_ENABLED": True,
            }
        )
        self.client = self.app.test_client()
        self.admin, _ = auth_service.ensure_admin_account(
            "admin@flask.edu", "Admin@12345", "Flask Admin"
        )
        self._uploaded_files = []

    def tearDown(self) -> None:
        for p in self._uploaded_files:
            if p.exists():
                p.unlink()
        get_engine().dispose()
        self._tmpdir.cleanup()

    def _login(self, email: str, password: str):
        page = self.client.get("/login")
        csrf = _extract_csrf(page.data)
        return self.client.post(
            "/login",
            data={"_csrf_token": csrf, "email": email, "password": password},
            follow_redirects=True,
        )

    def _logout(self) -> None:
        page = self.client.get("/")
        csrf = _extract_csrf(page.data)
        self.client.post("/logout", data={"_csrf_token": csrf}, follow_redirects=True)

    def test_public_routes_and_health(self) -> None:
        for route in ("/", "/login", "/register", "/about"):
            res = self.client.get(route)
            self.assertEqual(res.status_code, 200, f"Route {route} failed")

        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "ok")

        # About page must honestly report MobileNetV2 status
        about_html = self.client.get("/about").data.decode("utf-8")
        self.assertIn("MobileNetV2 Active:", about_html)

        # 404 handler & traversal protection
        self.assertEqual(self.client.get("/nonexistent-page").status_code, 404)
        self.assertEqual(self.client.get("/uploads/lost/..%2F..%2Fconfig%2Fsettings.py").status_code, 404)
        self.assertEqual(self.client.get("/uploads/other/file.jpg").status_code, 404)

    def test_csrf_and_auth_guards(self) -> None:
        # Unauthenticated redirects to login
        for protected in ("/student/dashboard", "/report-lost", "/my-lost-reports", "/admin"):
            res = self.client.get(protected, follow_redirects=False)
            self.assertEqual(res.status_code, 302)
            self.assertIn("/login", res.headers["Location"])

        # Missing CSRF rejected
        bad = self.client.post(
            "/login",
            data={"email": "admin@flask.edu", "password": "Admin@12345"},
            follow_redirects=True,
        )
        self.assertIn(b"Security check failed", bad.data)

    def test_complete_student_and_admin_workflow(self) -> None:
        # 1. Register Owner Student
        reg_page = self.client.get("/register")
        csrf = _extract_csrf(reg_page.data)
        res = self.client.post(
            "/register",
            data={
                "_csrf_token": csrf,
                "full_name": "Aarav Flask",
                "email": "aarav@flask.edu",
                "student_id": "CS202601",
                "phone": "+91-9876500001",
                "department": "CSE (AIML)",
                "password": "Password123",
                "confirm_password": "Password123",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Registration successful", res.data)

        # Register Finder Student via service
        finder, _ = auth_service.register_student(
            "Priya Flask", "priya@flask.edu", "Password123", "+91-9876500002", "CS202602", "CSE"
        )
        assert finder is not None

        # 2. Login as Owner & check RBAC blocks Admin pages
        dash = self._login("aarav@flask.edu", "Password123")
        self.assertIn(b"Welcome, Aarav Flask", dash.data)
        self.assertEqual(self.client.get("/admin").status_code, 403)
        self.assertEqual(self.client.get("/admin/verification").status_code, 403)
        self.assertEqual(self.client.get("/admin/handover").status_code, 403)

        # 3. Submit Lost Item with REAL image upload
        img_buf = io.BytesIO()
        Image.new("RGB", (180, 180), (30, 90, 220)).save(img_buf, format="PNG")
        img_buf.seek(0)

        lost_page = self.client.get("/report-lost")
        csrf = _extract_csrf(lost_page.data)
        lost_res = self.client.post(
            "/report-lost",
            data={
                "_csrf_token": csrf,
                "item_name": "Milton Blue Water Bottle",
                "category": "Water Bottle / Lunchbox",
                "brand": "Milton",
                "colour": "Blue",
                "lost_location": "Central Library",
                "lost_date": (date.today() - timedelta(days=1)).isoformat(),
                "description": "Blue stainless steel insulated Milton bottle 1L with black cap.",
                "secret_verification_clue": "Yellow dot sticker under cap.",
                "item_image": (img_buf, "bottle.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(lost_res.status_code, 200)
        self.assertIn(b"Milton Blue Water Bottle", lost_res.data)

        lost_items = report_service.get_lost_items()
        self.assertEqual(len(lost_items), 1)
        rel_img = lost_items[0]["image_path"]
        self.assertIsNotNone(rel_img)
        self._uploaded_files.append(Path(self.app.root_path) / rel_img)
        img_resp = self.client.get(f"/{rel_img}")
        self.assertEqual(img_resp.status_code, 200)
        img_resp.close()

        # 4. Finder logs in & reports matching Found Item -> triggers auto AI match
        self._logout()
        self._login("priya@flask.edu", "Password123")
        found_page = self.client.get("/report-found")
        csrf = _extract_csrf(found_page.data)
        found_res = self.client.post(
            "/report-found",
            data={
                "_csrf_token": csrf,
                "item_name": "Blue Milton Insulated Bottle",
                "category": "Water Bottle / Lunchbox",
                "brand": "Milton",
                "colour": "Navy Blue",
                "found_location": "Central Library",
                "found_date": date.today().isoformat(),
                "current_custody": "Central Library Help Desk",
                "description": "Navy blue stainless steel Milton insulated water bottle with black cap.",
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(found_res.status_code, 200)
        self.assertIn(b"potential match", found_res.data.lower())

        matches = matching_service.get_matches(include_private=True)
        self.assertEqual(len(matches), 1)
        match_id = matches[0]["id"]

        # Student cannot see pending match yet
        m_page = self.client.get("/matches")
        self.assertIn(b"No Admin-shared match updates yet", m_page.data)
        self._logout()

        # 5. Admin logs in, views dashboard tabs, requests more info
        adm_dash = self._login("admin@flask.edu", "Admin@12345")
        self.assertIn(b"Admin Dashboard", adm_dash.data)
        for tab in ("analytics", "lost", "found", "users"):
            self.assertEqual(self.client.get(f"/admin?tab={tab}").status_code, 200)

        ver_page = self.client.get("/admin/verification")
        self.assertIn(b"Yellow dot sticker under cap.", ver_page.data)
        csrf = _extract_csrf(ver_page.data)
        info_res = self.client.post(
            f"/admin/verification/{match_id}/request-info",
            data={"_csrf_token": csrf, "notes": "What sticker is under the cap?"},
            follow_redirects=True,
        )
        self.assertIn(b"Verification request sent", info_res.data)
        self._logout()

        # 6. Owner replies to verification request
        self._login("aarav@flask.edu", "Password123")
        notif_page = self.client.get("/notifications")
        self.assertIn(b"Additional Verification Requested", notif_page.data)
        st_match = self.client.get("/matches")
        csrf = _extract_csrf(st_match.data)
        reply_res = self.client.post(
            f"/matches/{match_id}/respond",
            data={"_csrf_token": csrf, "response_text": "Tiny yellow dot sticker under the cap."},
            follow_redirects=True,
        )
        self.assertIn(b"verification response has been submitted", reply_res.data.lower())
        self._logout()

        # 7. Admin approves match -> gets 6-char handover code -> confirms return
        self._login("admin@flask.edu", "Admin@12345")
        ver_info = self.client.get("/admin/verification?status=NEEDS_MORE_INFO")
        self.assertIn(b"Tiny yellow dot sticker", ver_info.data)
        csrf = _extract_csrf(ver_info.data)
        approve_res = self.client.post(
            f"/admin/verification/{match_id}/approve",
            data={
                "_csrf_token": csrf,
                "notes": "Sticker verified!",
                "handover_location": "Central Library Help Desk",
                "scheduled_date": (date.today() + timedelta(days=1)).isoformat(),
                "scheduled_time_slot": "02:00 PM - 03:00 PM",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Handover code generated:", approve_res.data)
        self.assertIn(b"02:00 PM - 03:00 PM", approve_res.data)
        code = handover_service.get_approved_matches_for_handover()[0]["handover_code"]

        # 7b. Owner is NOT FREE -> requests reschedule -> Admin updates timing -> both confirm AVAILABLE
        self._logout()
        self._login("aarav@flask.edu", "Password123")
        owner_matches = self.client.get("/matches")
        self.assertIn(b"02:00 PM - 03:00 PM", owner_matches.data)
        csrf = _extract_csrf(owner_matches.data)
        nf_res = self.client.post(
            f"/matches/{match_id}/schedule-response",
            data={
                "_csrf_token": csrf,
                "availability": "NOT_FREE",
                "preferred_note": "Lab exam at 2 PM, free tomorrow 11:30 AM - 12:30 PM.",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Reschedule request sent", nf_res.data)
        self.assertEqual(
            handover_service.get_approved_matches_for_handover()[0]["schedule_status"],
            "RESCHEDULE_REQUESTED",
        )
        self._logout()

        # Admin sees reschedule note & sets new slot
        self._login("admin@flask.edu", "Admin@12345")
        hand_sched = self.client.get("/admin/handover")
        self.assertIn(b"Lab exam at 2 PM", hand_sched.data)
        csrf = _extract_csrf(hand_sched.data)
        new_date = (date.today() + timedelta(days=2)).isoformat()
        upd_res = self.client.post(
            f"/admin/handover/{match_id}/schedule",
            data={
                "_csrf_token": csrf,
                "scheduled_date": new_date,
                "scheduled_time_slot": "11:30 AM - 12:30 PM",
                "handover_location": "Central Library Help Desk",
                "schedule_note": "Updated timing for both students.",
            },
            follow_redirects=True,
        )
        self.assertIn(b"Both students notified", upd_res.data)
        self._logout()

        # Both students confirm AVAILABLE -> status becomes CONFIRMED
        self._login("aarav@flask.edu", "Password123")
        csrf = _extract_csrf(self.client.get("/matches").data)
        self.client.post(
            f"/matches/{match_id}/schedule-response",
            data={"_csrf_token": csrf, "availability": "AVAILABLE"},
            follow_redirects=True,
        )
        self._logout()

        self._login("priya@flask.edu", "Password123")
        csrf = _extract_csrf(self.client.get("/matches").data)
        self.client.post(
            f"/matches/{match_id}/schedule-response",
            data={"_csrf_token": csrf, "availability": "AVAILABLE"},
            follow_redirects=True,
        )
        self._logout()

        self.assertEqual(
            handover_service.get_approved_matches_for_handover()[0]["schedule_status"],
            "CONFIRMED",
        )

        # Admin completes handover
        self._login("admin@flask.edu", "Admin@12345")
        hand_page = self.client.get("/admin/handover")
        csrf = _extract_csrf(hand_page.data)
        wrong_res = self.client.post(
            f"/admin/handover/{match_id}/confirm",
            data={"_csrf_token": csrf, "handover_code": "BAD999"},
            follow_redirects=True,
        )
        self.assertIn(b"Invalid handover code", wrong_res.data)

        csrf = _extract_csrf(wrong_res.data)
        ok_res = self.client.post(
            f"/admin/handover/{match_id}/confirm",
            data={
                "_csrf_token": csrf,
                "handover_code": code,
                "handover_location": "Central Library Help Desk",
                "handover_notes": "ID checked and handed over.",
            },
            follow_redirects=True,
        )
        self.assertIn(b"RETURNED", ok_res.data)
        self.assertEqual(report_service.get_lost_items()[0]["status"], "RETURNED")
        self.assertEqual(report_service.get_found_items()[0]["status"], "RETURNED")

        # Mark all admin notifications read
        csrf = _extract_csrf(self.client.get("/notifications").data)
        read_res = self.client.post(
            "/notifications/read-all",
            data={"_csrf_token": csrf},
            follow_redirects=True,
        )
        self.assertIn(b"as read", read_res.data)

    def test_forgot_email_and_forgot_password_flows(self) -> None:
        from services import email_service, notification_service

        student, _ = auth_service.register_student(
            "Meera Test", "meera@flask.edu", "OldPass123", "+91-9876511111", "CS202699", "CSE"
        )
        assert student is not None

        # Isolate outbox inside test temp dir
        orig_outbox = email_service.MAIL_OUTBOX_DIR
        email_service.MAIL_OUTBOX_DIR = Path(self._tmpdir.name) / "mail_outbox"
        try:
            # 1. Forgot Email — wrong full name or phone rejected
            fe_page = self.client.get("/forgot-email")
            self.assertEqual(fe_page.status_code, 200)
            csrf = _extract_csrf(fe_page.data)
            bad_fe = self.client.post(
                "/forgot-email",
                data={
                    "_csrf_token": csrf,
                    "full_name": "Wrong Name",
                    "student_id": "CS202699",
                    "phone": "9876511111",
                },
                follow_redirects=True,
            )
            self.assertIn(b"find an active account matching", bad_fe.data)

            # Correct Full Name + Student ID + phone returns masked email
            csrf = _extract_csrf(bad_fe.data)
            ok_fe = self.client.post(
                "/forgot-email",
                data={
                    "_csrf_token": csrf,
                    "full_name": "meera test",
                    "student_id": "cs202699",
                    "phone": "9876511111",
                },
                follow_redirects=True,
            )
            self.assertIn(b"me***@flask.edu", ok_fe.data)

            # 2. Forgot Password -> NEVER leaks token in public HTML, writes email to outbox
            fp_page = self.client.get("/forgot-password")
            self.assertEqual(fp_page.status_code, 200)
            csrf = _extract_csrf(fp_page.data)
            fp_res = self.client.post(
                "/forgot-password",
                data={"_csrf_token": csrf, "email": "meera@flask.edu"},
                follow_redirects=True,
            )
            self.assertNotIn(b"/reset-password/", fp_res.data)
            self.assertIn(b"Check Your Email", fp_res.data)

            # Extract reset link from generated email in local outbox
            sent_files = sorted(email_service.MAIL_OUTBOX_DIR.glob("*.html"))
            self.assertEqual(len(sent_files), 1)
            email_html = sent_files[0].read_text(encoding="utf-8")
            m = re.search(r"(/reset-password/[A-Za-z0-9_\-]+)", email_html)
            self.assertIsNotNone(m, "Expected reset URL inside outgoing email HTML.")
            reset_url = m.group(1)

            # Cooldown throttles immediate duplicate request (still 1 email)
            csrf = _extract_csrf(fp_res.data)
            self.client.post(
                "/forgot-password",
                data={"_csrf_token": csrf, "email": "meera@flask.edu"},
                follow_redirects=True,
            )
            self.assertEqual(len(list(email_service.MAIL_OUTBOX_DIR.glob("*.html"))), 1)

            # 3. Reset Password form -> mismatch rejected
            rp_page = self.client.get(reset_url)
            self.assertEqual(rp_page.status_code, 200)
            csrf = _extract_csrf(rp_page.data)
            mismatch = self.client.post(
                reset_url,
                data={"_csrf_token": csrf, "new_password": "NewPass456", "confirm_password": "DiffPass456"},
                follow_redirects=True,
            )
            self.assertIn(b"Passwords do not match", mismatch.data)

            # Valid reset succeeds + sends confirmation email + in-app security alert
            csrf = _extract_csrf(mismatch.data)
            reset_ok = self.client.post(
                reset_url,
                data={"_csrf_token": csrf, "new_password": "NewPass456", "confirm_password": "NewPass456"},
                follow_redirects=True,
            )
            self.assertIn(b"password has been updated", reset_ok.data)
            self.assertEqual(len(list(email_service.MAIL_OUTBOX_DIR.glob("*.html"))), 2)
            self.assertEqual(notification_service.get_unread_count(student["id"]), 1)

            # 4. Old password fails, new password succeeds
            old_login = self._login("meera@flask.edu", "OldPass123")
            self.assertIn(b"Invalid email address or password", old_login.data)
            new_login = self._login("meera@flask.edu", "NewPass456")
            self.assertIn(b"Welcome, Meera Test", new_login.data)
            self._logout()

            # 5. Reusing the same reset token fails
            reused = self.client.get(reset_url)
            self.assertIn(b"invalid, expired, or has already been used", reused.data)
        finally:
            email_service.MAIL_OUTBOX_DIR = orig_outbox


if __name__ == "__main__":
    unittest.main()
