"""AI/ML Matching Engine package (TF-IDF + Cosine Similarity + MobileNet/OpenCV)."""

from ml_engine.explainability import (
    OWNERSHIP_DISCLAIMER,
    build_match_reasons,
    get_confidence_label,
)
from ml_engine.image_matcher import (
    ImageMatchResult,
    compare_images,
    get_image_backend_info,
)
from ml_engine.text_matcher import TextMatchResult, compare_items_text, normalize_text

__all__ = [
    "OWNERSHIP_DISCLAIMER",
    "TextMatchResult",
    "ImageMatchResult",
    "compare_items_text",
    "compare_images",
    "get_image_backend_info",
    "build_match_reasons",
    "get_confidence_label",
    "normalize_text",
]
