"""
Safe image upload & file-path utilities.

Security rules:
- Reject unsupported extensions and oversized files.
- Verify the uploaded bytes are a genuine image using Pillow.
- Store files under random UUID names inside uploads/lost or uploads/found.
- Prevent path traversal when resolving stored relative paths.
"""

from __future__ import annotations

import io
import uuid
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, UnidentifiedImageError

from config.settings import (
    ALLOWED_IMAGE_EXTENSIONS,
    BASE_DIR,
    FOUND_UPLOADS_DIR,
    LOST_UPLOADS_DIR,
    settings,
)


def _get_target_dir(report_type: str) -> Path:
    normalized = report_type.strip().lower()
    if normalized == "lost":
        target = LOST_UPLOADS_DIR
    elif normalized == "found":
        target = FOUND_UPLOADS_DIR
    else:
        raise ValueError(f"Invalid report_type '{report_type}'. Expected 'lost' or 'found'.")
    target.mkdir(parents=True, exist_ok=True)
    return target


def validate_image_bytes(
    filename: str,
    file_bytes: bytes,
) -> Tuple[bool, str]:
    """Validate extension, file size, and real image integrity."""
    if not filename:
        return False, "Missing image filename."

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(ALLOWED_IMAGE_EXTENSIONS)
        return False, f"Unsupported image format '{ext}'. Allowed: {allowed}."

    max_bytes = settings.max_image_size_mb * 1024 * 1024
    if len(file_bytes) == 0:
        return False, "Uploaded image file is empty."
    if len(file_bytes) > max_bytes:
        return False, f"Image exceeds maximum allowed size of {settings.max_image_size_mb} MB."

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError, SyntaxError):
        return False, "The uploaded file is corrupted or is not a valid image."

    return True, ""


def save_uploaded_image(
    filename: str,
    file_bytes: bytes,
    report_type: str,
) -> Tuple[Optional[str], str]:
    """
    Validate and save an uploaded image safely.

    Returns `(relative_posix_path, error_message)`.
    Re-encodes the image via Pillow so disguised payloads or EXIF metadata
    are stripped cleanly before saving.
    """
    is_valid, error = validate_image_bytes(filename, file_bytes)
    if not is_valid:
        return None, error

    target_dir = _get_target_dir(report_type)
    ext = Path(filename).suffix.lower()
    save_ext = ".jpg" if ext in {".jpg", ".jpeg"} else ext
    unique_name = f"{report_type.lower()}_{uuid.uuid4().hex}{save_ext}"
    dest_path = target_dir / unique_name

    try:
        with Image.open(io.BytesIO(file_bytes)) as img:
            if save_ext == ".jpg":
                converted = img.convert("RGB")
                converted.save(dest_path, format="JPEG", quality=88)
            elif save_ext == ".png":
                img.save(dest_path, format="PNG")
            elif save_ext == ".webp":
                img.save(dest_path, format="WEBP", quality=88)
            else:
                img.save(dest_path)
    except Exception as exc:
        return None, f"Failed to save image safely: {exc}"

    rel_path = dest_path.relative_to(BASE_DIR).as_posix()
    return rel_path, ""


def resolve_image_path(relative_path: Optional[str]) -> Optional[Path]:
    """
    Safely resolve a stored relative image path inside BASE_DIR.
    Prevents directory traversal outside uploads/.
    """
    if not relative_path:
        return None
    candidate = (BASE_DIR / relative_path).resolve()
    uploads_root = (BASE_DIR / "uploads").resolve()
    try:
        candidate.relative_to(uploads_root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None

