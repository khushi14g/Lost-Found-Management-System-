"""
Phase 1 verification tests.

Uses Python's built-in unittest module so it runs immediately without needing
external packages installed yet.
"""

from __future__ import annotations

import importlib
import unittest
from pathlib import Path

from config.settings import BASE_DIR, Settings, settings


class TestPhase1Architecture(unittest.TestCase):
    """Verify folder structure, required files, package imports, and settings."""

    def test_required_directories_exist(self) -> None:
        required_dirs = [
            "config",
            "database",
            "auth",
            "services",
            "ml_engine",
            "ui",
            "ui/components",
            "ui/pages",
            "utils",
            "uploads/lost",
            "uploads/found",
            "assets/images",
            "logs",
            "tests",
        ]
        for rel_path in required_dirs:
            full_path: Path = BASE_DIR / rel_path
            self.assertTrue(
                full_path.is_dir(),
                f"Missing required directory: {rel_path}",
            )

    def test_required_root_files_exist(self) -> None:
        required_files = [
            ".env.example",
            ".gitignore",
            "requirements.txt",
            "README.md",
            "PROJECT_TRACKER.md",
            "config/settings.py",
        ]
        for rel_path in required_files:
            full_path: Path = BASE_DIR / rel_path
            self.assertTrue(
                full_path.is_file(),
                f"Missing required file: {rel_path}",
            )

    def test_packages_are_importable(self) -> None:
        packages = [
            "config",
            "database",
            "auth",
            "services",
            "ml_engine",
            "ui",
            "ui.components",
            "ui.pages",
            "utils",
        ]
        for pkg in packages:
            module = importlib.import_module(pkg)
            self.assertIsNotNone(module)

    def test_matching_weights_sum_to_one(self) -> None:
        self.assertTrue(settings.validate_matching_weights())
        expected_keys = {
            "category",
            "name_and_brand",
            "description",
            "colour",
            "location",
            "date",
        }
        self.assertEqual(set(settings.matching_weights.keys()), expected_keys)

    def test_invalid_weights_raise_error(self) -> None:
        bad_settings = Settings(matching_weights={"category": 0.5, "description": 0.2})
        with self.assertRaises(ValueError):
            bad_settings.validate_matching_weights()

    def test_missing_db_credentials_raise_clear_error(self) -> None:
        unconfigured = Settings(
            db_user="",
            db_password="",
            database_url_override="",
        )
        self.assertFalse(unconfigured.is_db_configured())
        with self.assertRaises(ValueError):
            unconfigured.build_database_url()

    def test_db_url_escapes_special_characters(self) -> None:
        configured = Settings(
            db_driver="mysql+pymysql",
            db_host="localhost",
            db_port=3306,
            db_name="campus_lost_found",
            db_user="student",
            db_password="p@ss:word#1",
            database_url_override="",
        )
        url = configured.build_database_url()
        self.assertIn("p%40ss%3Aword%231", url)
        self.assertTrue(url.startswith("mysql+pymysql://student:"))

    def test_image_matching_disabled_by_default(self) -> None:
        self.assertFalse(settings.image_matching_enabled)


if __name__ == "__main__":
    unittest.main()

