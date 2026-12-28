"""
Realistic campus sample data seeder (idempotent).

- Creates 1 Admin and 4 Student accounts (bcrypt hashed).
- Generates clean sample item images into `uploads/lost/` and `uploads/found/`
  so image previews and real image similarity work out of the box.
- Submits realistic Lost & Found reports through `report_service`, which runs
  the REAL TF-IDF + image similarity engine and creates REAL DB notifications.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from typing import Dict, List, Tuple

from PIL import Image, ImageDraw
from sqlalchemy import func, select

from config.settings import FOUND_UPLOADS_DIR, LOST_UPLOADS_DIR
from database.connection import get_session, init_db
from database.models import FoundItem, LostItem
from services.auth_service import ensure_admin_account, register_student
from services.report_service import create_found_item, create_lost_item
from utils.logger import get_logger

logger = get_logger(__name__)

# Local development sample credentials (override via .env in production!)
DEMO_ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@campus.edu")
DEMO_ADMIN_PASSWORD = os.getenv("ADMIN_INITIAL_PASSWORD", "Admin@12345")

DEMO_STUDENTS: List[Tuple[str, str, str, str, str, str]] = [
    ("Aarav Sharma", "aarav@campus.edu", "Student@123", "+91-9876543210", "CS202401", "CSE (AIML)"),
    ("Priya Nair", "priya@campus.edu", "Student@123", "+91-9876543211", "CS202418", "CSE (AIML)"),
    ("Rohan Verma", "rohan@campus.edu", "Student@123", "+91-9876543212", "EC202409", "Electronics"),
    ("Sneha Patel", "sneha@campus.edu", "Student@123", "+91-9876543213", "IT202427", "Information Tech"),
]


def _make_item_image(
    filename: str,
    folder,
    bg_rgb: Tuple[int, int, int],
    primary_rgb: Tuple[int, int, int],
    accent_rgb: Tuple[int, int, int],
    shape: str,
    variant_shift: int = 0,
) -> str:
    """Create a realistic clean product-style sample image for testing visual matching."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / filename

    img = Image.new("RGB", (320, 320), bg_rgb)
    draw = ImageDraw.Draw(img)
    s = variant_shift

    # Subtle surface shadow
    draw.ellipse((65 + s, 250, 255 + s, 285), fill=(max(0, bg_rgb[0] - 28), max(0, bg_rgb[1] - 28), max(0, bg_rgb[2] - 28)))

    if shape == "bottle":
        draw.rounded_rectangle((112 + s, 85, 208 + s, 260), radius=24, fill=primary_rgb, outline=accent_rgb, width=4)
        draw.rectangle((132 + s, 50, 188 + s, 88), fill=accent_rgb)
        draw.rounded_rectangle((124 + s, 140, 196 + s, 185), radius=8, fill=accent_rgb)
    elif shape == "backpack":
        draw.rounded_rectangle((78 + s, 68, 242 + s, 258), radius=34, fill=primary_rgb, outline=accent_rgb, width=5)
        draw.rounded_rectangle((102 + s, 148, 218 + s, 232), radius=16, fill=accent_rgb)
        draw.arc((122 + s, 40, 198 + s, 96), start=180, end=360, fill=accent_rgb, width=8)
    elif shape == "earbuds":
        draw.rounded_rectangle((88 + s, 96, 232 + s, 224), radius=48, fill=primary_rgb, outline=accent_rgb, width=4)
        draw.line((90 + s, 148, 230 + s, 148), fill=accent_rgb, width=4)
        draw.ellipse((150 + s, 172, 170 + s, 192), fill=(34, 197, 94))
    elif shape == "wallet":
        draw.rounded_rectangle((62 + s, 102, 258 + s, 226), radius=18, fill=primary_rgb, outline=accent_rgb, width=5)
        draw.rounded_rectangle((196 + s, 146, 258 + s, 184), radius=10, fill=accent_rgb)
        draw.ellipse((208 + s, 156, 226 + s, 174), fill=(250, 204, 21))
    elif shape == "laptop":
        draw.rounded_rectangle((56 + s, 82, 264 + s, 210), radius=10, fill=primary_rgb, outline=accent_rgb, width=5)
        draw.rectangle((72 + s, 98, 248 + s, 194), fill=(30, 41, 59))
        draw.polygon([(38 + s, 214), (282 + s, 214), (264 + s, 238), (56 + s, 238)], fill=primary_rgb)
    elif shape == "watch":
        draw.rectangle((140 + s, 46, 180 + s, 274), fill=accent_rgb)
        draw.rounded_rectangle((112 + s, 104, 208 + s, 216), radius=24, fill=primary_rgb, outline=(148, 163, 184), width=5)
        draw.ellipse((134 + s, 134, 186 + s, 186), outline=(56, 189, 248), width=4)
    elif shape == "keys":
        draw.ellipse((104 + s, 72, 196 + s, 164), outline=accent_rgb, width=9)
        draw.rectangle((142 + s, 160, 160 + s, 254), fill=primary_rgb)
        draw.rectangle((160 + s, 218, 184 + s, 230), fill=primary_rgb)
        draw.rectangle((160 + s, 238, 190 + s, 250), fill=primary_rgb)
    else:
        draw.rounded_rectangle((90 + s, 88, 230 + s, 232), radius=22, fill=primary_rgb, outline=accent_rgb, width=5)

    img.save(path, format="JPEG", quality=90)
    folder_name = "lost" if folder == LOST_UPLOADS_DIR else "found"
    return f"uploads/{folder_name}/{filename}"


def seed_database(force: bool = False) -> Dict[str, int]:
    """
    Populate the database with realistic sample users, items, images, and REAL matches.
    Skips inserting sample items if data already exists (unless empty).
    """
    init_db()

    admin, _ = ensure_admin_account(
        email=DEMO_ADMIN_EMAIL,
        password=DEMO_ADMIN_PASSWORD,
        full_name="Dr. Rajesh Mehta (Campus Admin)",
    )
    assert admin is not None

    student_ids: Dict[str, int] = {}
    for name, email, pwd, phone, sid, dept in DEMO_STUDENTS:
        user, _ = register_student(name, email, pwd, phone, sid, dept)
        if user is None:
            # Already exists — look up ID
            from services.auth_service import authenticate_user

            existing, _ = authenticate_user(email, pwd)
            if existing:
                student_ids[email] = existing["id"]
        else:
            student_ids[email] = user["id"]

    with get_session() as session:
        existing_lost = int(session.scalar(select(func.count(LostItem.id))) or 0)
        existing_found = int(session.scalar(select(func.count(FoundItem.id))) or 0)

    if (existing_lost > 0 or existing_found > 0) and not force:
        return {"lost_created": 0, "found_created": 0, "skipped": 1}

    today = date.today()

    # Sample product images (Lost & Found pairs use slightly shifted/lit versions to test real similarity)
    img_bottle_lost = _make_item_image("sample_bottle_lost.jpg", LOST_UPLOADS_DIR, (236, 244, 255), (37, 99, 235), (15, 23, 42), "bottle", 0)
    img_bottle_found = _make_item_image("sample_bottle_found.jpg", FOUND_UPLOADS_DIR, (226, 236, 248), (30, 92, 224), (30, 41, 59), "bottle", 8)

    img_bag_lost = _make_item_image("sample_backpack_lost.jpg", LOST_UPLOADS_DIR, (241, 245, 249), (30, 41, 59), (71, 85, 105), "backpack", 0)
    img_bag_found = _make_item_image("sample_backpack_found.jpg", FOUND_UPLOADS_DIR, (235, 240, 246), (25, 35, 52), (90, 102, 122), "backpack", -6)

    img_earbuds_lost = _make_item_image("sample_earbuds_lost.jpg", LOST_UPLOADS_DIR, (243, 244, 246), (248, 250, 252), (100, 116, 139), "earbuds", 0)
    img_earbuds_found = _make_item_image("sample_earbuds_found.jpg", FOUND_UPLOADS_DIR, (236, 238, 242), (240, 244, 248), (110, 120, 140), "earbuds", 6)

    img_wallet_lost = _make_item_image("sample_wallet_lost.jpg", LOST_UPLOADS_DIR, (254, 243, 199), (120, 53, 15), (180, 83, 9), "wallet", 0)
    img_wallet_found = _make_item_image("sample_wallet_found.jpg", FOUND_UPLOADS_DIR, (250, 238, 195), (112, 48, 16), (170, 76, 12), "wallet", -4)

    img_laptop_lost = _make_item_image("sample_laptop_lost.jpg", LOST_UPLOADS_DIR, (226, 232, 240), (148, 163, 184), (71, 85, 105), "laptop", 0)
    img_watch_found = _make_item_image("sample_watch_found.jpg", FOUND_UPLOADS_DIR, (240, 253, 250), (15, 23, 42), (13, 148, 136), "watch", 0)
    img_keys_lost = _make_item_image("sample_keys_lost.jpg", LOST_UPLOADS_DIR, (248, 250, 252), (100, 116, 139), (202, 138, 4), "keys", 0)

    aarav_id = student_ids.get("aarav@campus.edu", admin["id"])
    priya_id = student_ids.get("priya@campus.edu", admin["id"])
    rohan_id = student_ids.get("rohan@campus.edu", admin["id"])
    sneha_id = student_ids.get("sneha@campus.edu", admin["id"])

    lost_specs = [
        (
            aarav_id, "Milton Thermosteel Water Bottle", "Water Bottle / Lunchbox", "Milton", "Blue",
            "Stainless steel insulated blue water bottle 1 litre with small dent near base and black cap.",
            "Central Library", today - timedelta(days=3),
            "Has a tiny circular yellow sticker under the cap and initials 'AS' scratched on bottom.",
            img_bottle_lost,
        ),
        (
            priya_id, "Wildcraft Black Laptop Backpack", "Bag / Backpack", "Wildcraft", "Black",
            "Matte black Wildcraft backpack with 3 zip compartments, laptop sleeve, and blue keychain on front zip.",
            "Academic Block A", today - timedelta(days=5),
            "Contains a spiral Data Structures notebook with roll number CS202418 on the first page.",
            img_bag_lost,
        ),
        (
            rohan_id, "Apple AirPods Pro Case", "Headphones / Earbuds", "Apple", "White",
            "White wireless earbuds charging case with light scratches on the back hinge and green LED indicator.",
            "Cafeteria / Canteen", today - timedelta(days=2),
            "Engraved initials 'RV' faintly inside the top lid.",
            img_earbuds_lost,
        ),
        (
            sneha_id, "Brown Leather Bi-fold Wallet", "Wallet / Purse", "Woodland", "Brown",
            "Dark brown Woodland leather wallet containing metro card, library slip, and folded receipts.",
            "Auditorium", today - timedelta(days=4),
            "Has a torn inner coin-pocket lining and a blue metro smartcard inside.",
            img_wallet_lost,
        ),
        (
            aarav_id, "HP Pavilion 15 Silver Laptop", "Laptop / Tablet", "HP", "Silver",
            "Silver 15-inch HP Pavilion laptop with Python and PyTorch stickers near the trackpad.",
            "Computer Science Lab", today - timedelta(days=6),
            "Wallpaper is a dark mountain landscape and BIOS username starts with aarav.",
            img_laptop_lost,
        ),
        (
            priya_id, "Hostel Room Keys with Brass Ring", "Keys", "Godrej", "Silver",
            "Set of three silver hostel and cupboard keys attached to a round brass keyring.",
            "Sports Ground", today - timedelta(days=1),
            "One key has a small red rubber cap on top.",
            img_keys_lost,
        ),
    ]

    found_specs = [
        (
            priya_id, "Blue Steel Insulated Bottle", "Water Bottle / Lunchbox", "Milton", "Navy Blue",
            "Found a navy blue stainless steel Milton insulated water bottle with black cap and slight dent near bottom.",
            "Central Library", today - timedelta(days=2),
            "Central Library Help Desk", img_bottle_found,
        ),
        (
            rohan_id, "Black Laptop Backpack", "Bag / Backpack", "Wildcraft", "Black",
            "Black Wildcraft backpack left near seminar hall row 4, three zip compartments with small blue keychain.",
            "Academic Block A", today - timedelta(days=4),
            "Campus Security / Lost & Found Desk", img_bag_found,
        ),
        (
            sneha_id, "White Wireless Earbuds Case", "Headphones / Earbuds", "Apple", "White",
            "Found white AirPods wireless earbuds charging case with minor scratches near canteen table 6.",
            "Cafeteria / Canteen", today - timedelta(days=1),
            "Canteen Manager Counter", img_earbuds_found,
        ),
        (
            aarav_id, "Woodland Dark Brown Wallet", "Wallet / Purse", "Woodland", "Brown",
            "Brown leather Woodland bi-fold wallet picked up near Auditorium exit seats, contains cards and slips.",
            "Auditorium", today - timedelta(days=3),
            "Campus Security / Lost & Found Desk", img_wallet_found,
        ),
        (
            sneha_id, "Black Digital Smartwatch", "Watch / Jewellery", "Noise", "Black",
            "Black square Noise smartwatch with teal silicone strap found near gymnasium locker benches.",
            "Gymnasium", today - timedelta(days=2),
            "Gym Reception Desk", img_watch_found,
        ),
    ]

    lost_count = 0
    for uid, name, cat, brand, colour, desc, loc, dt, clue, img in lost_specs:
        item, _, _ = create_lost_item(
            user_id=uid, item_name=name, category=cat, brand=brand,
            colour=colour, description=desc, lost_location=loc,
            lost_date=dt, secret_verification_clue=clue,
            image_path=img, run_matching=False,
        )
        if item:
            lost_count += 1

    found_count = 0
    for uid, name, cat, brand, colour, desc, loc, dt, custody, img in found_specs:
        item, _, _ = create_found_item(
            user_id=uid, item_name=name, category=cat, brand=brand,
            colour=colour, description=desc, found_location=loc,
            found_date=dt, current_custody=custody,
            image_path=img, run_matching=True,
        )
        if item:
            found_count += 1

    logger.info("Seed completed: %d lost, %d found", lost_count, found_count)
    return {"lost_created": lost_count, "found_created": found_count, "skipped": 0}


if __name__ == "__main__":
    result = seed_database()
    print("Seed result:", result)

