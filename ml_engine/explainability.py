"""
Explainability helpers for AI/ML matching results.

Generates human-readable reasons behind every match score while always
enforcing the rule that similarity scores NEVER prove ownership.
"""

from __future__ import annotations

from datetime import date
from typing import List, Optional

from ml_engine.text_matcher import TextMatchResult

OWNERSHIP_DISCLAIMER = (
    "Note: This similarity score only highlights a potential match for Admin review. "
    "It does NOT prove ownership. Final verification requires Admin approval."
)


def build_match_reasons(
    text_result: TextMatchResult,
    lost_category: str,
    found_category: str,
    lost_location: str,
    found_location: str,
    lost_date: Optional[date],
    found_date: Optional[date],
    lost_colour: Optional[str],
    found_colour: Optional[str],
    image_score: Optional[float] = None,
    image_method: str = "not_compared",
) -> List[str]:
    """Produce concise, transparent explanations for a Lost–Found score."""
    reasons: List[str] = []

    if text_result.category_score >= 0.99:
        reasons.append(f"Exact category match ({lost_category}).")
    elif text_result.category_score >= 0.40:
        reasons.append(f"Related categories ({lost_category} vs. {found_category}).")

    if text_result.name_brand_score >= 0.65:
        reasons.append(
            f"Strong item name/brand similarity ({int(round(text_result.name_brand_score * 100))}%)."
        )
    elif text_result.name_brand_score >= 0.35:
        reasons.append(
            f"Partial item name/brand overlap ({int(round(text_result.name_brand_score * 100))}%)."
        )

    if text_result.description_score >= 0.55:
        reasons.append(
            f"High description similarity via TF-IDF ({int(round(text_result.description_score * 100))}%)."
        )
    elif text_result.description_score >= 0.25:
        reasons.append(
            f"Moderate description keyword overlap ({int(round(text_result.description_score * 100))}%)."
        )

    if text_result.colour_score >= 0.75 and lost_colour and found_colour:
        reasons.append(f"Matching colour description ({lost_colour} / {found_colour}).")

    if text_result.location_score >= 0.95:
        reasons.append(f"Same campus location ({lost_location}).")
    elif text_result.location_score >= 0.50:
        reasons.append(f"Nearby campus area ({lost_location} vs. {found_location}).")

    if lost_date and found_date:
        delta = (found_date - lost_date).days
        if delta == 0:
            reasons.append("Found on the exact same day it was reported lost.")
        elif 1 <= delta <= 3:
            reasons.append(f"Found {delta} day(s) after being reported lost.")
        elif 4 <= delta <= 14:
            reasons.append(f"Found {delta} days after being reported lost.")
        elif -3 <= delta < 0:
            reasons.append(f"Found date is {abs(delta)} day(s) before reported lost date.")

    if image_score is not None:
        method_label = {
            "mobilenet_v2_keras": "MobileNetV2 (Keras)",
            "mobilenet_v2_torch": "MobileNetV2 (PyTorch)",
            "opencv_visual_features": "OpenCV visual embeddings",
        }.get(image_method, image_method)
        pct = int(round(image_score * 100))
        if image_score >= 0.70:
            reasons.append(f"Strong image similarity ({pct}%) using {method_label}.")
        elif image_score >= 0.45:
            reasons.append(f"Moderate image similarity ({pct}%) using {method_label}.")
        else:
            reasons.append(f"Low image similarity ({pct}%) using {method_label}.")

    if not reasons:
        reasons.append("Combined weighted similarity met the screening threshold.")

    return reasons


def get_confidence_label(score: float) -> str:
    """Map numeric match score (0-1) to a review-priority label."""
    if score >= 0.75:
        return "High Similarity"
    if score >= 0.55:
        return "Medium Similarity"
    return "Low Similarity"

