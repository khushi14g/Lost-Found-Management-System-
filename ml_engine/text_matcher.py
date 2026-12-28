"""
AI/ML Text Matching Engine using TF-IDF Vectorization & Cosine Similarity.

Compares a Lost Item report and a Found Item report across 6 weighted features:
- Category similarity       (default 20%)
- Item name & brand         (default 20%)
- Description similarity    (default 25%)
- Colour similarity         (default 10%)
- Location similarity       (default 15%)
- Date proximity similarity (default 10%)

All weights are configurable via `config.settings.matching_weights`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from typing import Any, Dict, Optional

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from config.settings import settings

_COLOUR_SYNONYMS: Dict[str, str] = {
    "grey": "gray",
    "charcoal": "gray",
    "ash": "gray",
    "navy": "blue",
    "skyblue": "blue",
    "sky blue": "blue",
    "maroon": "red",
    "crimson": "red",
    "scarlet": "red",
    "beige": "brown",
    "tan": "brown",
    "khaki": "brown",
    "ivory": "white",
    "offwhite": "white",
    "off white": "white",
    "cream": "white",
    "jet black": "black",
    "matte black": "black",
    "rose gold": "pink",
    "violet": "purple",
    "lime": "green",
    "olive": "green",
}

_STOP_FILLER = {"the", "a", "an", "my", "was", "is", "it", "in", "on", "at", "near", "of", "and", "with", "has", "have"}


def normalize_text(text: Optional[str]) -> str:
    """Lowercase, remove punctuation, and collapse whitespace."""
    if not text:
        return ""
    cleaned = text.lower().strip()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", cleaned)
    tokens = [tok for tok in cleaned.split() if tok not in _STOP_FILLER]
    return " ".join(tokens)


def normalize_colour(colour: Optional[str]) -> str:
    """Normalize common colour spellings and shades."""
    cleaned = normalize_text(colour)
    if not cleaned:
        return ""
    for phrase, canonical in _COLOUR_SYNONYMS.items():
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b", canonical, cleaned)
    return cleaned


def tfidf_cosine_score(text_a: str, text_b: str) -> float:
    """
    Compute TF-IDF + Cosine Similarity between two strings.

    Uses both word n-grams (1, 2) and a character-ngram blend for short phrases
    so minor spelling differences (e.g., 'earphone' vs 'earphones') still match.
    """
    clean_a = normalize_text(text_a)
    clean_b = normalize_text(text_b)
    if not clean_a or not clean_b:
        return 0.0
    if clean_a == clean_b:
        return 1.0

    # Word-level TF-IDF cosine similarity
    word_score = 0.0
    try:
        word_vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)
        matrix = word_vec.fit_transform([clean_a, clean_b])
        word_score = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    except ValueError:
        word_score = 0.0

    # Character n-gram TF-IDF handles typos, plurals, and model codes
    char_score = 0.0
    try:
        char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        matrix = char_vec.fit_transform([clean_a, clean_b])
        char_score = float(cosine_similarity(matrix[0:1], matrix[1:2])[0][0])
    except ValueError:
        char_score = 0.0

    blended = 0.65 * word_score + 0.35 * char_score
    return max(0.0, min(1.0, blended))


def compute_category_similarity(cat_a: str, cat_b: str) -> float:
    """Compare item categories (exact match = 1.0, related tokens = partial)."""
    a = normalize_text(cat_a)
    b = normalize_text(cat_b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    # Related electronics buckets share partial compatibility
    electronics_group = {"electronics", "mobile phone", "laptop tablet", "headphones earbuds", "watch jewellery"}
    if a in electronics_group and b in electronics_group:
        return 0.45
    return max(0.0, min(1.0, SequenceMatcher(None, a, b).ratio() * 0.6))


def compute_colour_similarity(colour_a: Optional[str], colour_b: Optional[str]) -> float:
    """Compare normalized colours using token overlap + string similarity."""
    a = normalize_colour(colour_a)
    b = normalize_colour(colour_b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    tokens_a = set(a.split())
    tokens_b = set(b.split())
    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b) if (tokens_a | tokens_b) else 0.0
    if jaccard > 0:
        return max(jaccard, 0.7)
    return max(0.0, min(1.0, SequenceMatcher(None, a, b).ratio() * 0.5))


def compute_location_similarity(loc_a: str, loc_b: str) -> float:
    """Compare campus locations using exact, token overlap, and TF-IDF."""
    a = normalize_text(loc_a)
    b = normalize_text(loc_b)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    # Academic Block A / B / C share partial proximity
    if "academic block" in a and "academic block" in b:
        return 0.65
    if "lab" in a and "lab" in b:
        return 0.55
    return tfidf_cosine_score(a, b)


def compute_date_similarity(lost_date: Optional[date], found_date: Optional[date]) -> float:
    """
    Date proximity decay score.

    - Found same day or 1 day after lost: 1.00
    - Found later within `date_match_window_days`: smooth exponential decay
    - Found 1-2 days BEFORE reported lost (common memory typo): gentle penalty
    - Found much earlier than lost: low score
    """
    if lost_date is None or found_date is None:
        return 0.0

    delta_days = (found_date - lost_date).days
    window = max(7, settings.date_match_window_days)

    if delta_days in (0, 1):
        return 1.0
    if 2 <= delta_days <= window:
        return math.exp(-delta_days / (window * 0.55))
    if delta_days > window:
        return max(0.0, math.exp(-delta_days / (window * 0.4)))
    # Found slightly before reported lost date
    if -3 <= delta_days < 0:
        return max(0.25, 0.85 + delta_days * 0.2)
    return 0.05


@dataclass(frozen=True)
class TextMatchResult:
    """Structured output from the weighted TF-IDF text matching engine."""

    overall_text_score: float
    category_score: float
    name_brand_score: float
    description_score: float
    colour_score: float
    location_score: float
    date_score: float
    weights_used: Dict[str, float]


def compare_items_text(
    lost_item: Dict[str, Any],
    found_item: Dict[str, Any],
    weights: Optional[Dict[str, float]] = None,
) -> TextMatchResult:
    """
    Compare a Lost Item dict and a Found Item dict using weighted NLP/ML scoring.
    """
    w = dict(weights or settings.matching_weights)
    total_w = sum(w.values())
    if total_w <= 0:
        raise ValueError("Matching weights sum must be positive.")
    # Normalize safely if custom weights passed
    norm_w = {k: v / total_w for k, v in w.items()}

    category_score = compute_category_similarity(
        lost_item.get("category", ""),
        found_item.get("category", ""),
    )

    lost_name_brand = f"{lost_item.get('item_name', '')} {lost_item.get('brand', '') or ''}"
    found_name_brand = f"{found_item.get('item_name', '')} {found_item.get('brand', '') or ''}"
    name_brand_score = tfidf_cosine_score(lost_name_brand, found_name_brand)

    description_score = tfidf_cosine_score(
        lost_item.get("description", ""),
        found_item.get("description", ""),
    )

    colour_score = compute_colour_similarity(
        lost_item.get("colour"),
        found_item.get("colour"),
    )

    location_score = compute_location_similarity(
        lost_item.get("lost_location", ""),
        found_item.get("found_location", ""),
    )

    date_score = compute_date_similarity(
        lost_item.get("lost_date"),
        found_item.get("found_date"),
    )

    overall = (
        category_score * norm_w.get("category", 0.0)
        + name_brand_score * norm_w.get("name_and_brand", 0.0)
        + description_score * norm_w.get("description", 0.0)
        + colour_score * norm_w.get("colour", 0.0)
        + location_score * norm_w.get("location", 0.0)
        + date_score * norm_w.get("date", 0.0)
    )

    return TextMatchResult(
        overall_text_score=round(max(0.0, min(1.0, overall)), 4),
        category_score=round(category_score, 4),
        name_brand_score=round(name_brand_score, 4),
        description_score=round(description_score, 4),
        colour_score=round(colour_score, 4),
        location_score=round(location_score, 4),
        date_score=round(date_score, 4),
        weights_used=norm_w,
    )

