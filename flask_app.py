"""
Smart Campus Lost & Found Management System (Using AI/ML) — Flask Web App.

Reuses all verified backend layers:
- config/     : Settings, constants, matching weights
- database/   : SQLAlchemy 2.x engine, 7 relational models, idempotent seeder
- auth/       : bcrypt password hashing, RBAC, handover codes
- services/   : Registration, reporting, matching, verification, notifications, handover, analytics
- ml_engine/  : TF-IDF + Cosine Similarity text matcher + OpenCV/MobileNetV2 image matcher
- utils/      : Validators, safe image uploads, logging

Run with:
    python flask_app.py
"""

from __future__ import annotations

import hmac
import secrets
from datetime import date, datetime, timedelta, timezone
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)

from config.settings import (
    BASE_DIR,
    CAMPUS_LOCATIONS,
    FOUND_ITEM_STATUSES,
    ITEM_CATEGORIES,
    LOST_ITEM_STATUSES,
    MATCH_STATUSES,
    settings,
)
from database.connection import check_db_connection, get_db_backend_info, init_db
from database.seed import DEMO_ADMIN_EMAIL, DEMO_ADMIN_PASSWORD, seed_database
from ml_engine.explainability import OWNERSHIP_DISCLAIMER
from ml_engine.image_matcher import get_image_backend_info
from services import (
    analytics_service,
    auth_service,
    email_service,
    handover_service,
    matching_service,
    notification_service,
    report_service,
    verification_service,
)
from utils.file_utils import resolve_image_path, save_uploaded_image
from utils.logger import get_logger

logger = get_logger("flask_app")

_DEPARTMENTS = [
    "CSE (AIML)",
    "Computer Science & Engg",
    "Information Technology",
    "Electronics & Comm",
    "Electrical Engineering",
    "Mechanical Engineering",
    "Civil Engineering",
    "BBA / MBA",
    "Other",
]

_CUSTODY_OPTIONS = [
    "Campus Security / Lost & Found Desk",
    "Central Library Help Desk",
    "Canteen Manager Counter",
    "Department Office",
    "Gym Reception Desk",
    "With Finder (Safe Custody)",
]


def _get_or_create_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


def _validate_csrf() -> bool:
    session_token = session.get("_csrf_token", "")
    form_token = request.form.get("_csrf_token", "")
    if not session_token or not form_token:
        return False
    return hmac.compare_digest(session_token, form_token)


def _current_user() -> Optional[Dict[str, Any]]:
    user = session.get("user")
    if not user:
        return None
    raw_ts = session.get("last_active")
    if raw_ts:
        try:
            last_active = datetime.fromisoformat(raw_ts)
            if datetime.now(timezone.utc) - last_active > timedelta(
                minutes=settings.session_timeout_minutes
            ):
                session.clear()
                flash("Your session expired due to inactivity. Please log in again.", "warning")
                return None
        except ValueError:
            session.clear()
            return None
    session["last_active"] = datetime.now(timezone.utc).isoformat()
    return user


def _status_badge_class(status: str) -> str:
    return {
        "OPEN": "badge-blue",
        "AVAILABLE": "badge-teal",
        "POTENTIAL_MATCH": "badge-purple",
        "PENDING": "badge-amber",
        "UNDER_VERIFICATION": "badge-amber",
        "NEEDS_MORE_INFO": "badge-amber",
        "APPROVED": "badge-green",
        "APPROVED_FOR_HANDOVER": "badge-green",
        "RETURNED": "badge-green",
        "HANDOVER_COMPLETED": "badge-green",
        "REJECTED": "badge-red",
        "CLOSED": "badge-slate",
    }.get(status, "badge-slate")


def _status_label(status: str) -> str:
    return {
        "PENDING": "Pending Admin Review",
        "APPROVED_FOR_HANDOVER": "Approved for Handover",
        "HANDOVER_COMPLETED": "Handover Completed",
        "NEEDS_MORE_INFO": "Needs More Info",
        "UNDER_VERIFICATION": "Under Verification",
        "POTENTIAL_MATCH": "Potential Match",
    }.get(status, status.replace("_", " ").title())


def _parse_date(raw: str) -> Optional[date]:
    try:
        return datetime.strptime((raw or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    """Application factory creating a fully wired Flask instance."""
    app = Flask(
        __name__,
        template_folder=str(BASE_DIR / "templates"),
        static_folder=str(BASE_DIR / "static"),
    )

    secret = settings.secret_key.strip() or secrets.token_hex(32)
    app.config.update(
        SECRET_KEY=secret,
        MAX_CONTENT_LENGTH=(settings.max_image_size_mb + 1) * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        CSRF_ENABLED=True,
    )
    if test_config:
        app.config.update(test_config)

    # Ensure database schema exists unless caller passed a custom DB URL
    custom_db = app.config.get("DATABASE_URL")
    init_db(custom_url=custom_db, force=bool(custom_db))

    # --- Template helpers & global context ---
    @app.context_processor
    def inject_globals() -> Dict[str, Any]:
        user = _current_user()
        unread = notification_service.get_unread_count(user["id"]) if user else 0
        db_info = get_db_backend_info()
        return {
            "app_name": settings.app_name,
            "app_tagline": settings.app_tagline,
            "current_user": user,
            "unread_count": unread,
            "db_info": db_info,
            "csrf_token": _get_or_create_csrf_token,
            "status_badge_class": _status_badge_class,
            "status_label": _status_label,
            "ownership_disclaimer": OWNERSHIP_DISCLAIMER,
            "today_iso": date.today().isoformat(),
        }

    @app.template_filter("pct")
    def pct_filter(value: Optional[float]) -> str:
        if value is None:
            return "N/A"
        return f"{int(round(float(value) * 100))}%"

    @app.template_filter("fmt_dt")
    def fmt_dt_filter(value: Any) -> str:
        if not value:
            return ""
        if hasattr(value, "strftime"):
            return value.strftime("%Y-%m-%d %H:%M")
        return str(value)

    @app.before_request
    def csrf_protect() -> None:
        if request.method == "POST" and app.config.get("CSRF_ENABLED", True):
            if not _validate_csrf():
                flash("Security check failed (invalid or expired form token). Please try again.", "error")
                return redirect(request.referrer or url_for("home"))

    # --- Auth Decorators ---
    def login_required(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = _current_user()
            if not user:
                flash("Please log in to access that page.", "warning")
                return redirect(url_for("login", next=request.path))
            return fn(*args, **kwargs)
        return wrapper

    def admin_required(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = _current_user()
            if not user:
                flash("Please log in as an Administrator.", "warning")
                return redirect(url_for("login", next=request.path))
            if user["role"] != "ADMIN":
                return render_template(
                    "error.html",
                    code=403,
                    title="Access Denied",
                    message="This section is restricted to Campus Administrators.",
                ), 403
            return fn(*args, **kwargs)
        return wrapper

    # --- Health & Safe Media Serving ---
    @app.route("/health")
    def health():
        ok, msg = check_db_connection()
        return jsonify({"status": "ok" if ok else "error", "database": msg}), (200 if ok else 500)

    @app.route("/uploads/<kind>/<filename>")
    def serve_upload(kind: str, filename: str):
        if kind not in {"lost", "found"}:
            abort(404)
        safe_name = Path(filename).name
        resolved = resolve_image_path(f"uploads/{kind}/{safe_name}")
        if not resolved:
            abort(404)
        return send_from_directory(str(resolved.parent), resolved.name)

    # --- Public Routes ---
    @app.route("/")
    def home():
        stats = analytics_service.get_public_stats()
        img_info = get_image_backend_info()
        return render_template("home.html", stats=stats, img_info=img_info)

    @app.route("/about")
    def about():
        img_info = get_image_backend_info()
        return render_template(
            "about.html",
            img_info=img_info,
            weights=settings.matching_weights,
            image_blend_weight=settings.image_blend_weight,
        )

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if _current_user():
            return redirect(url_for("dashboard_redirect"))

        form_data: Dict[str, str] = {}
        if request.method == "POST":
            form_data = {
                "full_name": request.form.get("full_name", "").strip(),
                "email": request.form.get("email", "").strip(),
                "student_id": request.form.get("student_id", "").strip(),
                "phone": request.form.get("phone", "").strip(),
                "department": request.form.get("department", "CSE (AIML)").strip(),
            }
            password = request.form.get("password", "")
            confirm_password = request.form.get("confirm_password", "")

            if password != confirm_password:
                flash("Passwords do not match. Please try again.", "error")
            else:
                user, msg = auth_service.register_student(
                    full_name=form_data["full_name"],
                    email=form_data["email"],
                    password=password,
                    phone=form_data["phone"],
                    student_id=form_data["student_id"],
                    department=form_data["department"],
                )
                if user:
                    flash(f"{msg} Please sign in with {user['email']}.", "success")
                    return redirect(url_for("login"))
                flash(msg, "error")

        return render_template("register.html", departments=_DEPARTMENTS, form_data=form_data)

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if _current_user():
            return redirect(url_for("dashboard_redirect"))

        email_val = ""
        if request.method == "POST":
            email_val = request.form.get("email", "").strip()
            password = request.form.get("password", "")
            user, msg = auth_service.authenticate_user(email_val, password)
            if user:
                session.clear()
                session["user"] = {
                    "id": user["id"],
                    "full_name": user["full_name"],
                    "email": user["email"],
                    "role": user["role"],
                    "student_id": user.get("student_id"),
                    "department": user.get("department"),
                    "phone": user.get("phone"),
                }
                session["last_active"] = datetime.now(timezone.utc).isoformat()
                _get_or_create_csrf_token()
                flash(f"Welcome back, {user['full_name']}!", "success")

                next_url = request.args.get("next", "")
                if next_url and next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                return redirect(
                    url_for("admin_dashboard" if user["role"] == "ADMIN" else "student_dashboard")
                )
            flash(msg, "error")

        return render_template(
            "login.html",
            email_val=email_val,
            demo_admin_email=DEMO_ADMIN_EMAIL,
            demo_admin_password=DEMO_ADMIN_PASSWORD,
        )

    @app.route("/seed-demo", methods=["POST"])
    def seed_demo():
        res = seed_database()
        if res.get("skipped"):
            flash("Sample campus data is already loaded in the database.", "info")
        else:
            flash(
                f"Loaded {res['lost_created']} lost and {res['found_created']} found sample reports "
                "with real AI matching!",
                "success",
            )
        return redirect(url_for("login"))

    @app.route("/forgot-email", methods=["GET", "POST"])
    def forgot_email():
        if _current_user():
            return redirect(url_for("dashboard_redirect"))

        masked_email: Optional[str] = None
        full_name_val = ""
        student_id_val = ""
        phone_val = ""
        if request.method == "POST":
            full_name_val = request.form.get("full_name", "").strip()
            student_id_val = request.form.get("student_id", "").strip()
            phone_val = request.form.get("phone", "").strip()
            masked_email, msg = auth_service.find_email_by_student_details(
                student_id=student_id_val,
                full_name=full_name_val,
                phone=phone_val,
            )
            flash(msg, "success" if masked_email else "error")

        return render_template(
            "forgot_email.html",
            masked_email=masked_email,
            full_name_val=full_name_val,
            student_id_val=student_id_val,
            phone_val=phone_val,
        )

    @app.route("/forgot-password", methods=["GET", "POST"])
    def forgot_password():
        if _current_user():
            return redirect(url_for("dashboard_redirect"))

        email_val = ""
        submitted = False
        if request.method == "POST":
            email_val = request.form.get("email", "").strip()
            raw_token, full_name, msg = auth_service.create_password_reset_token(email_val)
            if raw_token and full_name:
                reset_url = url_for("reset_password", token=raw_token, _external=True)
                email_service.send_password_reset_email(
                    to_email=email_val.lower(),
                    full_name=full_name,
                    reset_url=reset_url,
                    expires_minutes=15,
                )
            if "valid email" in msg.lower():
                flash(msg, "error")
            else:
                submitted = True
                flash(msg, "info")

        return render_template(
            "forgot_password.html",
            email_val=email_val,
            submitted=submitted,
            smtp_configured=settings.is_smtp_configured(),
        )

    @app.route("/reset-password/<token>", methods=["GET", "POST"])
    def reset_password(token: str):
        if _current_user():
            return redirect(url_for("dashboard_redirect"))

        valid = auth_service.validate_reset_token(token)
        if request.method == "POST":
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            if new_password != confirm_password:
                flash("Passwords do not match. Please try again.", "error")
            else:
                ok, msg, user_info = auth_service.reset_password_with_token(token, new_password)
                if ok:
                    if user_info:
                        notification_service.create_notification(
                            user_id=user_info["id"],
                            notification_type="VERIFICATION_COMPLETED",
                            title="Security Alert: Password Changed",
                            message=(
                                "Your account password was changed via a reset link. "
                                "If this was not you, contact the Campus Admin immediately."
                            ),
                        )
                        email_service.send_password_changed_email(
                            to_email=user_info["email"],
                            full_name=user_info["full_name"],
                        )
                    flash(msg, "success")
                    return redirect(url_for("login"))
                flash(msg, "error")
                valid = auth_service.validate_reset_token(token)

        return render_template("reset_password.html", token=token, valid_token=valid)

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        flash("You have been logged out securely.", "info")
        return redirect(url_for("home"))

    @app.route("/dashboard")
    @login_required
    def dashboard_redirect():
        user = _current_user()
        if user and user["role"] == "ADMIN":
            return redirect(url_for("admin_dashboard"))
        return redirect(url_for("student_dashboard"))

    # --- Student Dashboard & Reporting ---
    @app.route("/student/dashboard")
    @login_required
    def student_dashboard():
        user = _current_user()
        assert user is not None
        stats = analytics_service.get_student_stats(user["id"])
        recent_lost = report_service.get_lost_items(user_id=user["id"])[:5]
        recent_found = report_service.get_found_items(user_id=user["id"])[:5]
        active_matches = matching_service.get_matches_for_student(user["id"])[:4]
        recent_notifs = notification_service.get_user_notifications(user["id"], limit=5)
        return render_template(
            "student_dashboard.html",
            stats=stats,
            recent_lost=recent_lost,
            recent_found=recent_found,
            active_matches=active_matches,
            recent_notifs=recent_notifs,
        )

    @app.route("/report-lost", methods=["GET", "POST"])
    @login_required
    def report_lost():
        user = _current_user()
        assert user is not None
        form_data: Dict[str, str] = {}

        if request.method == "POST":
            form_data = {
                "item_name": request.form.get("item_name", "").strip(),
                "category": request.form.get("category", ITEM_CATEGORIES[0]).strip(),
                "brand": request.form.get("brand", "").strip(),
                "colour": request.form.get("colour", "").strip(),
                "lost_location": request.form.get("lost_location", CAMPUS_LOCATIONS[0]).strip(),
                "lost_date": request.form.get("lost_date", date.today().isoformat()).strip(),
                "description": request.form.get("description", "").strip(),
                "secret_verification_clue": request.form.get("secret_verification_clue", "").strip(),
            }
            parsed_date = _parse_date(form_data["lost_date"])
            if parsed_date is None:
                flash("Please enter a valid lost date.", "error")
                return render_template(
                    "report_lost.html",
                    categories=ITEM_CATEGORIES,
                    locations=CAMPUS_LOCATIONS,
                    form_data=form_data,
                )

            image_path: Optional[str] = None
            file_obj = request.files.get("item_image")
            if file_obj and file_obj.filename:
                saved_path, err = save_uploaded_image(
                    filename=file_obj.filename,
                    file_bytes=file_obj.read(),
                    report_type="lost",
                )
                if err:
                    flash(err, "error")
                    return render_template(
                        "report_lost.html",
                        categories=ITEM_CATEGORIES,
                        locations=CAMPUS_LOCATIONS,
                        form_data=form_data,
                    )
                image_path = saved_path

            item, matches, msg = report_service.create_lost_item(
                user_id=user["id"],
                item_name=form_data["item_name"],
                category=form_data["category"],
                brand=form_data["brand"],
                colour=form_data["colour"],
                description=form_data["description"],
                lost_location=form_data["lost_location"],
                lost_date=parsed_date,
                secret_verification_clue=form_data["secret_verification_clue"],
                image_path=image_path,
                run_matching=True,
            )
            if item:
                if matches:
                    flash(
                        f"{msg} (Report #{item['id']}). AI flagged {len(matches)} potential match(es) "
                        "and notified the Campus Admin for verification.",
                        "success",
                    )
                else:
                    flash(
                        f"{msg} (Report #{item['id']}). No strong matches yet — future Found reports "
                        "will be compared automatically.",
                        "success",
                    )
                return redirect(url_for("my_lost_reports"))
            flash(msg, "error")

        return render_template(
            "report_lost.html",
            categories=ITEM_CATEGORIES,
            locations=CAMPUS_LOCATIONS,
            form_data=form_data,
        )

    @app.route("/report-found", methods=["GET", "POST"])
    @login_required
    def report_found():
        user = _current_user()
        assert user is not None
        form_data: Dict[str, str] = {}

        if request.method == "POST":
            form_data = {
                "item_name": request.form.get("item_name", "").strip(),
                "category": request.form.get("category", ITEM_CATEGORIES[0]).strip(),
                "brand": request.form.get("brand", "").strip(),
                "colour": request.form.get("colour", "").strip(),
                "found_location": request.form.get("found_location", CAMPUS_LOCATIONS[0]).strip(),
                "found_date": request.form.get("found_date", date.today().isoformat()).strip(),
                "current_custody": request.form.get("current_custody", _CUSTODY_OPTIONS[0]).strip(),
                "description": request.form.get("description", "").strip(),
            }
            parsed_date = _parse_date(form_data["found_date"])
            if parsed_date is None:
                flash("Please enter a valid found date.", "error")
                return render_template(
                    "report_found.html",
                    categories=ITEM_CATEGORIES,
                    locations=CAMPUS_LOCATIONS,
                    custody_options=_CUSTODY_OPTIONS,
                    form_data=form_data,
                )

            image_path: Optional[str] = None
            file_obj = request.files.get("item_image")
            if file_obj and file_obj.filename:
                saved_path, err = save_uploaded_image(
                    filename=file_obj.filename,
                    file_bytes=file_obj.read(),
                    report_type="found",
                )
                if err:
                    flash(err, "error")
                    return render_template(
                        "report_found.html",
                        categories=ITEM_CATEGORIES,
                        locations=CAMPUS_LOCATIONS,
                        custody_options=_CUSTODY_OPTIONS,
                        form_data=form_data,
                    )
                image_path = saved_path

            item, matches, msg = report_service.create_found_item(
                user_id=user["id"],
                item_name=form_data["item_name"],
                category=form_data["category"],
                brand=form_data["brand"],
                colour=form_data["colour"],
                description=form_data["description"],
                found_location=form_data["found_location"],
                found_date=parsed_date,
                current_custody=form_data["current_custody"],
                image_path=image_path,
                run_matching=True,
            )
            if item:
                if matches:
                    flash(
                        f"{msg} (Report #{item['id']}). AI flagged {len(matches)} potential match(es) "
                        "and notified the Campus Admin for verification.",
                        "success",
                    )
                else:
                    flash(
                        f"{msg} (Report #{item['id']}). Future Lost reports will be compared automatically.",
                        "success",
                    )
                return redirect(url_for("my_found_reports"))
            flash(msg, "error")

        return render_template(
            "report_found.html",
            categories=ITEM_CATEGORIES,
            locations=CAMPUS_LOCATIONS,
            custody_options=_CUSTODY_OPTIONS,
            form_data=form_data,
        )

    @app.route("/my-lost-reports")
    @login_required
    def my_lost_reports():
        user = _current_user()
        assert user is not None
        search = request.args.get("search", "").strip()
        category = request.args.get("category", "ALL").strip()
        status = request.args.get("status", "ALL").strip()
        items = report_service.get_lost_items(
            search=search,
            category=category,
            status=status,
            user_id=user["id"],
            include_clue=True,
        )
        return render_template(
            "my_lost_reports.html",
            items=items,
            categories=ITEM_CATEGORIES,
            statuses=LOST_ITEM_STATUSES,
            filters={"search": search, "category": category, "status": status},
        )

    @app.route("/lost-reports/<int:item_id>/close", methods=["POST"])
    @login_required
    def close_lost(item_id: int):
        user = _current_user()
        assert user is not None
        ok, msg = report_service.close_lost_item(item_id, user["id"], is_admin=(user["role"] == "ADMIN"))
        flash(msg, "success" if ok else "error")
        return redirect(request.referrer or url_for("my_lost_reports"))

    @app.route("/my-found-reports")
    @login_required
    def my_found_reports():
        user = _current_user()
        assert user is not None
        search = request.args.get("search", "").strip()
        category = request.args.get("category", "ALL").strip()
        status = request.args.get("status", "ALL").strip()
        items = report_service.get_found_items(
            search=search,
            category=category,
            status=status,
            user_id=user["id"],
        )
        return render_template(
            "my_found_reports.html",
            items=items,
            categories=ITEM_CATEGORIES,
            statuses=FOUND_ITEM_STATUSES,
            filters={"search": search, "category": category, "status": status},
        )

    @app.route("/found-reports/<int:item_id>/close", methods=["POST"])
    @login_required
    def close_found(item_id: int):
        user = _current_user()
        assert user is not None
        ok, msg = report_service.close_found_item(item_id, user["id"], is_admin=(user["role"] == "ADMIN"))
        flash(msg, "success" if ok else "error")
        return redirect(request.referrer or url_for("my_found_reports"))

    # --- AI Matching Results ---
    @app.route("/matches")
    @login_required
    def ai_matches():
        user = _current_user()
        assert user is not None
        is_admin = user["role"] == "ADMIN"
        img_info = get_image_backend_info()

        if is_admin:
            status_filter = request.args.get("status", "ALL").strip()
            try:
                min_pct = int(request.args.get("min_pct", int(settings.match_min_threshold * 100)))
            except ValueError:
                min_pct = int(settings.match_min_threshold * 100)
            min_pct = max(0, min(100, min_pct))
            matches = matching_service.get_matches(
                status=status_filter,
                min_score=min_pct / 100.0,
                include_private=True,
            )
            histories = {m["id"]: verification_service.get_verification_history(m["id"]) for m in matches}
            return render_template(
                "ai_matching_results.html",
                matches=matches,
                histories=histories,
                is_admin=True,
                img_info=img_info,
                statuses=MATCH_STATUSES,
                status_filter=status_filter,
                min_pct=min_pct,
            )

        matches = matching_service.get_matches_for_student(user["id"])
        histories = {m["id"]: verification_service.get_verification_history(m["id"]) for m in matches}
        return render_template(
            "ai_matching_results.html",
            matches=matches,
            histories=histories,
            is_admin=False,
            img_info=img_info,
            statuses=MATCH_STATUSES,
            status_filter="ALL",
            min_pct=0,
        )

    @app.route("/matches/rematch", methods=["POST"])
    @admin_required
    def rematch_all():
        try:
            min_pct = int(request.form.get("min_pct", int(settings.match_min_threshold * 100)))
        except ValueError:
            min_pct = int(settings.match_min_threshold * 100)
        use_images = request.form.get("use_images") == "1"
        created = matching_service.rematch_all_open_items(
            min_threshold=max(0, min(100, min_pct)) / 100.0,
            use_images=use_images,
        )
        flash(f"AI matching re-run complete! {created} new potential match(es) added.", "success")
        return redirect(url_for("ai_matches", min_pct=min_pct))

    @app.route("/matches/<int:match_id>/respond", methods=["POST"])
    @login_required
    def respond_verification(match_id: int):
        user = _current_user()
        assert user is not None
        response_text = request.form.get("response_text", "").strip()
        ok, msg = verification_service.student_submit_verification_response(
            match_id, user["id"], response_text
        )
        flash(msg, "success" if ok else "error")
        return redirect(url_for("ai_matches"))

    # --- Notifications ---
    @app.route("/notifications")
    @login_required
    def notifications():
        user = _current_user()
        assert user is not None
        unread_only = request.args.get("unread") == "1"
        items = notification_service.get_user_notifications(user["id"], unread_only=unread_only)
        return render_template("notifications.html", notifications=items, unread_only=unread_only)

    @app.route("/notifications/<int:notif_id>/read", methods=["POST"])
    @login_required
    def mark_notification_read(notif_id: int):
        user = _current_user()
        assert user is not None
        notification_service.mark_as_read(notif_id, user["id"])
        return redirect(request.referrer or url_for("notifications"))

    @app.route("/notifications/read-all", methods=["POST"])
    @login_required
    def mark_all_notifications_read():
        user = _current_user()
        assert user is not None
        updated = notification_service.mark_all_as_read(user["id"])
        flash(f"Marked {updated} notification(s) as read.", "success")
        return redirect(url_for("notifications"))

    # --- Admin Dashboard, Verification & Handover ---
    @app.route("/admin")
    @admin_required
    def admin_dashboard():
        tab = request.args.get("tab", "analytics").strip()
        data = analytics_service.get_admin_analytics()

        search = request.args.get("search", "").strip()
        category = request.args.get("category", "ALL").strip()
        status = request.args.get("status", "ALL").strip()
        u_search = request.args.get("u_search", "").strip()
        u_role = request.args.get("u_role", "ALL").strip()

        all_lost = report_service.get_lost_items(
            search=search if tab == "lost" else "",
            category=category if tab == "lost" else "ALL",
            status=status if tab == "lost" else "ALL",
            include_owner=True,
            include_clue=True,
        )
        all_found = report_service.get_found_items(
            search=search if tab == "found" else "",
            category=category if tab == "found" else "ALL",
            status=status if tab == "found" else "ALL",
            include_finder=True,
        )
        users = auth_service.get_all_users(search=u_search, role=u_role)

        # Pre-compute chart rows with max value for pure CSS responsive bar charts
        all_cats = sorted(set(data["lost_by_category"]) | set(data["found_by_category"]))
        max_cat = max(
            [max(data["lost_by_category"].get(c, 0), data["found_by_category"].get(c, 0)) for c in all_cats],
            default=1,
        )
        cat_rows = [
            {
                "name": c,
                "lost": data["lost_by_category"].get(c, 0),
                "found": data["found_by_category"].get(c, 0),
                "lost_pct": round((data["lost_by_category"].get(c, 0) / max_cat) * 100),
                "found_pct": round((data["found_by_category"].get(c, 0) / max_cat) * 100),
            }
            for c in all_cats
        ]
        max_loc = max(data["top_locations"].values(), default=1)
        loc_rows = [
            {"name": k, "count": v, "pct": round((v / max_loc) * 100)}
            for k, v in data["top_locations"].items()
        ]
        max_ms = max(data["match_by_status"].values(), default=1)
        match_rows = [
            {"name": k, "count": v, "pct": round((v / max_ms) * 100)}
            for k, v in data["match_by_status"].items()
        ]

        return render_template(
            "admin_dashboard.html",
            tab=tab,
            data=data,
            cat_rows=cat_rows,
            loc_rows=loc_rows,
            match_rows=match_rows,
            all_lost=all_lost,
            all_found=all_found,
            users=users,
            categories=ITEM_CATEGORIES,
            lost_statuses=LOST_ITEM_STATUSES,
            found_statuses=FOUND_ITEM_STATUSES,
            filters={"search": search, "category": category, "status": status, "u_search": u_search, "u_role": u_role},
        )

    @app.route("/admin/users/<int:user_id>/toggle", methods=["POST"])
    @admin_required
    def toggle_user(user_id: int):
        admin = _current_user()
        assert admin is not None
        new_active = request.form.get("is_active") == "1"
        ok, msg = auth_service.toggle_user_active(user_id, new_active, admin["id"])
        flash(msg, "success" if ok else "error")
        return redirect(url_for("admin_dashboard", tab="users"))

    @app.route("/admin/verification")
    @admin_required
    def admin_verification():
        status_filter = request.args.get("status", "PENDING").strip()
        matches = matching_service.get_matches(status=status_filter, min_score=0.0, include_private=True)
        histories = {m["id"]: verification_service.get_verification_history(m["id"]) for m in matches}
        return render_template(
            "admin_verification.html",
            matches=matches,
            histories=histories,
            status_filter=status_filter,
            statuses=("PENDING", "NEEDS_MORE_INFO", "APPROVED", "REJECTED", "HANDOVER_COMPLETED", "ALL"),
            locations=["Campus Security / Lost & Found Desk"] + list(CAMPUS_LOCATIONS),
        )

    @app.route("/admin/verification/<int:match_id>/approve", methods=["POST"])
    @admin_required
    def verify_approve(match_id: int):
        admin = _current_user()
        assert admin is not None
        notes = request.form.get("notes", "")
        handover_location = request.form.get("handover_location", "Campus Security / Lost & Found Desk")
        scheduled_date_raw = request.form.get("scheduled_date", "").strip()
        scheduled_date = _parse_date(scheduled_date_raw) if scheduled_date_raw else None
        scheduled_time_slot = request.form.get("scheduled_time_slot", "").strip()
        ok, msg = verification_service.admin_approve_match(
            match_id,
            admin["id"],
            notes=notes,
            handover_location=handover_location,
            scheduled_date=scheduled_date,
            scheduled_time_slot=scheduled_time_slot,
        )
        flash(msg, "success" if ok else "error")
        return redirect(url_for("admin_verification", status="PENDING"))

    @app.route("/admin/verification/<int:match_id>/request-info", methods=["POST"])
    @admin_required
    def verify_request_info(match_id: int):
        admin = _current_user()
        assert admin is not None
        notes = request.form.get("notes", "")
        ok, msg = verification_service.admin_request_more_info(match_id, admin["id"], question=notes)
        flash(msg, "success" if ok else "error")
        return redirect(url_for("admin_verification", status="PENDING"))

    @app.route("/admin/verification/<int:match_id>/reject", methods=["POST"])
    @admin_required
    def verify_reject(match_id: int):
        admin = _current_user()
        assert admin is not None
        notes = request.form.get("notes", "")
        ok, msg = verification_service.admin_reject_match(match_id, admin["id"], notes=notes)
        flash(msg, "info" if ok else "error")
        return redirect(url_for("admin_verification", status="PENDING"))

    @app.route("/admin/handover")
    @admin_required
    def item_return():
        tab = request.args.get("tab", "pending").strip()
        approved = handover_service.get_approved_matches_for_handover()
        completed = handover_service.get_handover_records()
        return render_template("item_return.html", tab=tab, approved=approved, completed=completed)

    @app.route("/admin/handover/<int:match_id>/schedule", methods=["POST"])
    @admin_required
    def update_handover_schedule(match_id: int):
        admin = _current_user()
        assert admin is not None
        sched_date = _parse_date(request.form.get("scheduled_date", ""))
        time_slot = request.form.get("scheduled_time_slot", "").strip()
        handover_location = request.form.get("handover_location", "").strip()
        note = request.form.get("schedule_note", "").strip()
        ok, msg = handover_service.admin_update_handover_schedule(
            match_id=match_id,
            admin_id=admin["id"],
            scheduled_date=sched_date,
            scheduled_time_slot=time_slot,
            handover_location=handover_location,
            note=note,
        )
        flash(msg, "success" if ok else "error")
        return redirect(url_for("item_return", tab="pending"))

    @app.route("/matches/<int:match_id>/schedule-response", methods=["POST"])
    @login_required
    def respond_handover_schedule(match_id: int):
        user = _current_user()
        assert user is not None
        availability = request.form.get("availability", "").strip()
        preferred_note = request.form.get("preferred_note", "").strip()
        ok, msg = handover_service.student_respond_handover_schedule(
            match_id=match_id,
            student_id=user["id"],
            availability=availability,
            preferred_note=preferred_note,
        )
        flash(msg, "success" if ok else "error")
        return redirect(url_for("ai_matches"))

    @app.route("/admin/handover/<int:match_id>/confirm", methods=["POST"])
    @admin_required
    def confirm_handover(match_id: int):
        admin = _current_user()
        assert admin is not None
        entered_code = request.form.get("handover_code", "")
        handover_location = request.form.get("handover_location", "Campus Security / Lost & Found Desk")
        handover_notes = request.form.get("handover_notes", "")
        ok, msg = handover_service.confirm_item_handover(
            match_id=match_id,
            admin_id=admin["id"],
            entered_code=entered_code,
            handover_location=handover_location,
            handover_notes=handover_notes,
        )
        flash(msg, "success" if ok else "error")
        return redirect(url_for("item_return", tab="done" if ok else "pending"))

    # --- Error Handlers ---
    @app.errorhandler(404)
    def not_found(_err):
        return render_template(
            "error.html",
            code=404,
            title="Page Not Found",
            message="The page you requested does not exist.",
        ), 404

    @app.errorhandler(413)
    def too_large(_err):
        flash(f"Uploaded file is too large. Maximum allowed size is {settings.max_image_size_mb} MB.", "error")
        return redirect(request.referrer or url_for("home"))

    @app.errorhandler(500)
    def server_error(err):
        logger.error("Unhandled 500 error: %s", err)
        return render_template(
            "error.html",
            code=500,
            title="Something Went Wrong",
            message="An unexpected server error occurred. Please check logs/app.log.",
        ), 500

    return app


app = create_app()

if __name__ == "__main__":
    print(f"Starting {settings.app_name} (Flask) on http://127.0.0.1:5000")
    app.run(host="127.0.0.1", port=5000, debug=False, load_dotenv=False)
