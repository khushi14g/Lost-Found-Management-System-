"""Unit tests for the AI/ML text and image matching engine."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

from ml_engine.explainability import OWNERSHIP_DISCLAIMER, build_match_reasons
from ml_engine.image_matcher import compare_images
from ml_engine.text_matcher import (
    compare_items_text,
    compute_date_similarity,
    compute_location_similarity,
    tfidf_cosine_score,
)


class TestMatchingEngine(unittest.TestCase):
    def test_tfidf_similar_vs_unrelated(self) -> None:
        high = tfidf_cosine_score(
            "Blue stainless steel Milton insulated water bottle with black cap",
            "Milton blue steel water bottle insulated with black lid",
        )
        low = tfidf_cosine_score(
            "Blue stainless steel Milton insulated water bottle with black cap",
            "Brown leather wallet containing metro card and receipts",
        )
        self.assertGreater(high, 0.45)
        self.assertLess(low, 0.20)
        self.assertGreater(high, low)

    def test_full_weighted_match_beats_mismatch(self) -> None:
        today = date.today()
        lost = {
            "item_name": "Wildcraft Black Laptop Backpack",
            "category": "Bag / Backpack",
            "brand": "Wildcraft",
            "colour": "Black",
            "description": "Matte black backpack with three zip compartments and blue keychain.",
            "lost_location": "Academic Block A",
            "lost_date": today - timedelta(days=2),
        }
        good_found = {
            "item_name": "Black Wildcraft Backpack",
            "category": "Bag / Backpack",
            "brand": "Wildcraft",
            "colour": "Matte Black",
            "description": "Black Wildcraft laptop bag with three zip pockets and blue keychain.",
            "found_location": "Academic Block A",
            "found_date": today - timedelta(days=1),
        }
        bad_found = {
            "item_name": "White Earbuds Case",
            "category": "Headphones / Earbuds",
            "brand": "Apple",
            "colour": "White",
            "description": "White AirPods charging case found near canteen.",
            "found_location": "Cafeteria / Canteen",
            "found_date": today - timedelta(days=1),
        }

        good_res = compare_items_text(lost, good_found)
        bad_res = compare_items_text(lost, bad_found)
        self.assertGreater(good_res.overall_text_score, 0.70)
        self.assertLess(bad_res.overall_text_score, 0.25)

        reasons = build_match_reasons(
            good_res,
            lost["category"],
            good_found["category"],
            lost["lost_location"],
            good_found["found_location"],
            lost["lost_date"],
            good_found["found_date"],
            lost["colour"],
            good_found["colour"],
        )
        self.assertTrue(len(reasons) >= 3)
        self.assertIn("does NOT prove ownership", OWNERSHIP_DISCLAIMER)

    def test_date_and_location_scoring(self) -> None:
        today = date.today()
        same_day = compute_date_similarity(today - timedelta(days=2), today - timedelta(days=2))
        next_day = compute_date_similarity(today - timedelta(days=2), today - timedelta(days=1))
        much_later = compute_date_similarity(today - timedelta(days=35), today)
        self.assertEqual(same_day, 1.0)
        self.assertEqual(next_day, 1.0)
        self.assertLess(much_later, 0.35)

        self.assertEqual(compute_location_similarity("Central Library", "Central Library"), 1.0)
        self.assertGreater(
            compute_location_similarity("Academic Block A", "Academic Block B"),
            0.50,
        )

    def test_real_image_similarity_ranking(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            img_blue_a = t / "blue_a.jpg"
            img_blue_b = t / "blue_b.jpg"
            img_red = t / "red.jpg"

            for path, bg, fg, shift in (
                (img_blue_a, (235, 245, 255), (30, 80, 220), 0),
                (img_blue_b, (228, 238, 250), (35, 85, 215), 6),
                (img_red, (255, 240, 230), (200, 30, 30), 0),
            ):
                im = Image.new("RGB", (224, 224), bg)
                d = ImageDraw.Draw(im)
                d.rounded_rectangle((70 + shift, 50, 154 + shift, 190), radius=18, fill=fg)
                im.save(path, format="JPEG")

            sim_same = compare_images(img_blue_a, img_blue_b)
            sim_diff = compare_images(img_blue_a, img_red)
            self.assertIsNotNone(sim_same.score)
            self.assertIsNotNone(sim_diff.score)
            self.assertGreater(sim_same.score, sim_diff.score)  # type: ignore[arg-type]
            self.assertGreater(sim_same.score, 0.70)  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()

