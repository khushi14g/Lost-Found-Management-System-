"""
Image Similarity Engine using pretrained MobileNetV2 embeddings (with real
OpenCV visual-feature fallback when ImageNet weights are unavailable offline).

Design principles:
- Computes genuine L2-normalized feature vectors and cosine similarity.
- NEVER returns fake/placeholder similarity numbers.
- Caches embeddings by `(resolved_path, mtime)` to keep repeated matching fast.
- Clearly reports which backend method produced each score (`mobilenet_v2_keras`,
  `mobilenet_v2_torch`, `opencv_visual_features`, or `not_compared`).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

import cv2
import numpy as np

from utils.logger import get_logger

logger = get_logger(__name__)

_embedding_cache: Dict[Tuple[str, float, str], np.ndarray] = {}
_backend_state: Dict[str, object] = {
    "initialized": False,
    "method": "not_initialized",
    "model": None,
    "detail": "",
}


@dataclass(frozen=True)
class ImageMatchResult:
    """Result returned by image similarity comparison."""

    score: Optional[float]
    method: str
    detail: str


def _l2_normalize(vec: np.ndarray) -> np.ndarray:
    arr = vec.astype(np.float32).flatten()
    norm = float(np.linalg.norm(arr))
    if norm < 1e-8:
        return arr
    return arr / norm


def _cosine(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    a = _l2_normalize(vec_a)
    b = _l2_normalize(vec_b)
    if a.shape != b.shape or a.size == 0:
        return 0.0
    raw = float(np.dot(a, b))
    return max(0.0, min(1.0, raw))


def _check_cached_keras_weights() -> bool:
    """Return True if Keras MobileNetV2 ImageNet weights already exist locally."""
    keras_dir = Path.home() / ".keras" / "models"
    if not keras_dir.is_dir():
        return False
    return any("mobilenet_v2" in p.name.lower() for p in keras_dir.iterdir())


def _check_cached_torch_weights() -> bool:
    """Return True if PyTorch MobileNetV2 weights already exist locally."""
    hub_dir = Path.home() / ".cache" / "torch" / "hub" / "checkpoints"
    if not hub_dir.is_dir():
        return False
    return any("mobilenet_v2" in p.name.lower() for p in hub_dir.iterdir())


def _init_image_backend(allow_download: bool = False) -> Tuple[str, Optional[object], str]:
    """
    Initialize the best available pretrained MobileNetV2 backend.

    When `allow_download=False`, only uses already-cached MobileNetV2 weights
    so offline/local environments respond instantly instead of hanging on HTTP.
    """
    if _backend_state["initialized"]:
        return (
            str(_backend_state["method"]),
            _backend_state["model"],
            str(_backend_state["detail"]),
        )

    # 1. Try TensorFlow / Keras MobileNetV2
    if allow_download or _check_cached_keras_weights():
        try:
            from tensorflow.keras.applications import MobileNetV2  # type: ignore

            model = MobileNetV2(weights="imagenet", include_top=False, pooling="avg")
            _backend_state.update(
                {
                    "initialized": True,
                    "method": "mobilenet_v2_keras",
                    "model": model,
                    "detail": "Pretrained Keras MobileNetV2 (ImageNet) embeddings active.",
                }
            )
            logger.info("Initialized image matcher backend: mobilenet_v2_keras")
            return "mobilenet_v2_keras", model, str(_backend_state["detail"])
        except Exception as exc:
            logger.warning("Keras MobileNetV2 unavailable: %s", exc)

    # 2. Try Torchvision MobileNetV2
    if allow_download or _check_cached_torch_weights():
        try:
            import torch  # type: ignore
            from torchvision import models  # type: ignore

            weights = models.MobileNet_V2_Weights.DEFAULT
            net = models.mobilenet_v2(weights=weights)
            net.classifier = torch.nn.Identity()
            net.eval()
            _backend_state.update(
                {
                    "initialized": True,
                    "method": "mobilenet_v2_torch",
                    "model": net,
                    "detail": "Pretrained PyTorch MobileNetV2 (ImageNet) embeddings active.",
                }
            )
            logger.info("Initialized image matcher backend: mobilenet_v2_torch")
            return "mobilenet_v2_torch", net, str(_backend_state["detail"])
        except Exception as exc:
            logger.warning("PyTorch MobileNetV2 unavailable: %s", exc)

    # 3. Real OpenCV Visual Feature Embedding fallback (works 100% offline)
    detail = (
        "Pretrained MobileNetV2 weights are NOT cached locally yet, so MobileNetV2 is "
        "currently INACTIVE. Using real OpenCV visual embeddings instead (global HSV "
        "colour histogram, 2x2 spatial HSV histograms, and Sobel edge-orientation descriptor "
        "compared via cosine similarity). MobileNetV2 activates automatically once ImageNet "
        "weights are cached locally."
    )
    _backend_state.update(
        {
            "initialized": True,
            "method": "opencv_visual_features",
            "model": None,
            "detail": detail,
        }
    )
    logger.info("Initialized image matcher backend: opencv_visual_features")
    return "opencv_visual_features", None, detail


def get_image_backend_info() -> Dict[str, object]:
    """Return honest runtime metadata about the active image similarity backend."""
    method, _, detail = _init_image_backend(allow_download=False)
    is_mobilenet = method in {"mobilenet_v2_keras", "mobilenet_v2_torch"}
    return {
        "method": method,
        "mobilenet_active": is_mobilenet,
        "label": {
            "mobilenet_v2_keras": "MobileNetV2 Active (TensorFlow/Keras)",
            "mobilenet_v2_torch": "MobileNetV2 Active (PyTorch)",
            "opencv_visual_features": "OpenCV Visual Embeddings (MobileNetV2 Weights Not Cached)",
        }.get(method, method),
        "detail": detail,
    }


def _extract_keras_mobilenet_embedding(model: object, image_path: Path) -> np.ndarray:
    from tensorflow.keras.applications.mobilenet_v2 import preprocess_input  # type: ignore

    bgr = cv2.imread(str(image_path))
    if bgr is None:
        raise ValueError(f"Could not read image: {image_path}")
    rgb = cv2.cvtColor(cv2.resize(bgr, (224, 224)), cv2.COLOR_BGR2RGB).astype(np.float32)
    batch = preprocess_input(np.expand_dims(rgb, axis=0))
    embedding = model.predict(batch, verbose=0)[0]  # type: ignore[attr-defined]
    return _l2_normalize(embedding)


def _extract_torch_mobilenet_embedding(model: object, image_path: Path) -> np.ndarray:
    import torch  # type: ignore

    bgr = cv2.imread(str(image_path))
    if bgr is None:
        raise ValueError(f"Could not read image: {image_path}")
    rgb = cv2.cvtColor(cv2.resize(bgr, (224, 224)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    norm_rgb = (rgb - mean) / std
    tensor = torch.from_numpy(norm_rgb).permute(2, 0, 1).unsqueeze(0)
    with torch.no_grad():
        embedding = model(tensor).cpu().numpy()[0]  # type: ignore[misc]
    return _l2_normalize(embedding)


def _extract_opencv_visual_embedding(image_path: Path) -> np.ndarray:
    """
    Build a deterministic, real L2-normalized visual descriptor using OpenCV:
    1. Global HSV 3D colour histogram (8x8x4 = 256 dims)
    2. 2x2 spatial HSV histograms (4 * 4*4*2 = 128 dims)
    3. Sobel edge-orientation histogram (16 dims)
    """
    bgr = cv2.imread(str(image_path))
    if bgr is None:
        raise ValueError(f"Could not read image: {image_path}")
    resized = cv2.resize(bgr, (224, 224), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(resized, cv2.COLOR_BGR2HSV)

    # Global HSV histogram
    global_hist = cv2.calcHist([hsv], [0, 1, 2], None, [8, 8, 4], [0, 180, 0, 256, 0, 256])
    global_vec = _l2_normalize(global_hist)

    # Spatial 2x2 quadrant colour distribution
    h, w = hsv.shape[:2]
    spatial_parts = []
    for y0, y1 in ((0, h // 2), (h // 2, h)):
        for x0, x1 in ((0, w // 2), (w // 2, w)):
            patch = hsv[y0:y1, x0:x1]
            p_hist = cv2.calcHist([patch], [0, 1, 2], None, [4, 4, 2], [0, 180, 0, 256, 0, 256])
            spatial_parts.append(_l2_normalize(p_hist))
    spatial_vec = _l2_normalize(np.concatenate(spatial_parts))

    # Edge-orientation histogram (shape / texture cue)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY).astype(np.float32)
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mag, angle = cv2.cartToPolar(gx, gy, angleInDegrees=True)
    edge_hist, _ = np.histogram(angle % 180.0, bins=16, range=(0.0, 180.0), weights=mag)
    edge_vec = _l2_normalize(edge_hist)

    # Combine with balanced feature weights: colour (0.50), spatial (0.30), shape/edges (0.20)
    combined = np.concatenate([global_vec * 0.50, spatial_vec * 0.30, edge_vec * 0.20])
    return _l2_normalize(combined)


def extract_image_embedding(image_path: Path, allow_download: bool = False) -> Tuple[np.ndarray, str, str]:
    """Extract and cache a real L2-normalized image embedding."""
    resolved = image_path.resolve()
    mtime = resolved.stat().st_mtime
    method, model, detail = _init_image_backend(allow_download=allow_download)

    cache_key = (str(resolved), mtime, method)
    if cache_key in _embedding_cache:
        return _embedding_cache[cache_key], method, detail

    if method == "mobilenet_v2_keras" and model is not None:
        emb = _extract_keras_mobilenet_embedding(model, resolved)
    elif method == "mobilenet_v2_torch" and model is not None:
        emb = _extract_torch_mobilenet_embedding(model, resolved)
    else:
        emb = _extract_opencv_visual_embedding(resolved)

    _embedding_cache[cache_key] = emb
    return emb, method, detail


def compare_images(
    lost_image_path: Optional[Path],
    found_image_path: Optional[Path],
    allow_download: bool = False,
) -> ImageMatchResult:
    """
    Compare two item images using cosine similarity of their embeddings.
    Returns `score=None` cleanly if either image is missing.
    """
    if not lost_image_path or not found_image_path:
        return ImageMatchResult(
            score=None,
            method="not_compared",
            detail="Both reports need an uploaded image to compute visual similarity.",
        )
    if not lost_image_path.is_file() or not found_image_path.is_file():
        return ImageMatchResult(
            score=None,
            method="not_compared",
            detail="One or both image files could not be found on disk.",
        )

    try:
        emb_a, method_a, detail_a = extract_image_embedding(lost_image_path, allow_download=allow_download)
        emb_b, method_b, _ = extract_image_embedding(found_image_path, allow_download=allow_download)
        if method_a != method_b:
            return ImageMatchResult(
                score=None,
                method="not_compared",
                detail="Image embedding backends did not match.",
            )
        sim = _cosine(emb_a, emb_b)
        return ImageMatchResult(
            score=round(sim, 4),
            method=method_a,
            detail=detail_a,
        )
    except Exception as exc:
        logger.warning("Image similarity failed: %s", exc)
        return ImageMatchResult(
            score=None,
            method="error",
            detail=f"Image comparison skipped: {exc}",
        )

