import logging
import numpy as np
import cv2
from pathlib import Path

try:
    import rawpy
    RAWPY_AVAILABLE = True
except ImportError:
    RAWPY_AVAILABLE = False

try:
    import imagehash
    import PIL.Image
    IMAGEHASH_AVAILABLE = True
except ImportError:
    IMAGEHASH_AVAILABLE = False

RAW_EXTENSIONS = {".arw", ".cr2", ".cr3", ".nef", ".nrw", ".dng", ".raf", ".orf", ".rw2"}

from config import (
    HARD_REJECT_MIN_BRIGHTNESS, HARD_REJECT_MAX_BRIGHTNESS,
    HARD_REJECT_MIN_SHARPNESS, MOTION_BLUR_RATIO,
    BLINK_MIN_FACE_COVERAGE,
    WEIGHTS,
    DELIVER_MIN_SCORE, MAYBE_MIN_SCORE,
    FACE_COVERAGE_EXCELLENT, FACE_COVERAGE_GOOD, FACE_COVERAGE_WEAK,
    FACE_VS_BG_RATIO_GOOD,
    EXPOSURE_IDEAL, EXPOSURE_RANGE,
    NOISE_MAX,
    SUPPORTED_EXTENSIONS,
)

log = logging.getLogger(__name__)

_face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
)
_eye_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_eye.xml"
)


# ── Hard reject checks ────────────────────────────────────────────────────────

def _is_too_dark_or_blown(gray: np.ndarray) -> str | None:
    mean = float(np.mean(gray))
    if mean < HARD_REJECT_MIN_BRIGHTNESS:
        return "too_dark"
    if mean > HARD_REJECT_MAX_BRIGHTNESS:
        return "overexposed"
    return None


def _is_too_blurry(gray: np.ndarray) -> bool:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var()) < HARD_REJECT_MIN_SHARPNESS


def _has_motion_blur(gray: np.ndarray) -> bool:
    """Detect directional motion blur via Sobel energy ratio."""
    sobelx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
    sobely = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
    energy_x = float(np.mean(sobelx ** 2))
    energy_y = float(np.mean(sobely ** 2))
    ratio = max(energy_x, energy_y) / (min(energy_x, energy_y) + 1e-6)
    # Only flag as motion blur if the image is also somewhat blurry overall
    overall_sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    return ratio > MOTION_BLUR_RATIO and overall_sharpness < 300.0


def _detect_faces(gray: np.ndarray) -> list:
    return list(_face_cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(40, 40)
    ))


def _face_coverage_ratio(faces: list, gray: np.ndarray) -> float:
    if not faces:
        return 0.0
    total_face_area = sum(w * h for (_, _, w, h) in faces)
    image_area = gray.shape[0] * gray.shape[1]
    return min(1.0, total_face_area / image_area)


def _has_blink(faces: list, gray: np.ndarray, coverage: float) -> bool:
    """
    Returns True if faces are detected but no open eyes found.
    Only runs when faces are large enough to reliably detect eyes.
    """
    if not faces or coverage < BLINK_MIN_FACE_COVERAGE:
        return False

    for (x, y, w, h) in faces:
        # Search in upper 60% of the face region for eyes
        upper = gray[y : y + int(h * 0.6), x : x + w]
        min_eye_size = max(12, int(w * 0.12))
        eyes = _eye_cascade.detectMultiScale(
            upper, scaleFactor=1.1, minNeighbors=3,
            minSize=(min_eye_size, min_eye_size)
        )
        if len(eyes) > 0:
            return False  # at least one face has open eyes — keep the shot

    return True  # all large faces had no detectable eyes


def hard_reject(gray: np.ndarray) -> str | None:
    """
    Returns a reject reason string if photo should be immediately rejected,
    or None if it should proceed to scoring.
    """
    reason = _is_too_dark_or_blown(gray)
    if reason:
        return reason
    if _is_too_blurry(gray):
        return "too_blurry"
    if _has_motion_blur(gray):
        return "motion_blur"
    faces = _detect_faces(gray)
    coverage = _face_coverage_ratio(faces, gray)
    if _has_blink(faces, gray, coverage):
        return "eyes_closed"
    return None


# ── Scoring (for photos that passed hard reject) ──────────────────────────────

def _score_face_coverage(coverage: float) -> float:
    """Map face coverage ratio to a 0-1 score."""
    if coverage >= FACE_COVERAGE_EXCELLENT:
        return 1.0
    if coverage >= FACE_COVERAGE_GOOD:
        # Linear from 0.6 to 1.0
        return 0.6 + 0.4 * (coverage - FACE_COVERAGE_GOOD) / (FACE_COVERAGE_EXCELLENT - FACE_COVERAGE_GOOD)
    if coverage >= FACE_COVERAGE_WEAK:
        # Linear from 0.2 to 0.6
        return 0.2 + 0.4 * (coverage - FACE_COVERAGE_WEAK) / (FACE_COVERAGE_GOOD - FACE_COVERAGE_WEAK)
    # No meaningful face presence — could still be a scene/venue shot
    return 0.15


def _score_face_vs_bg(faces: list, gray: np.ndarray) -> float:
    """
    How much sharper is the face than the background?
    > 1.0 = face is sharper (subject in focus — good)
    < 1.0 = background is sharper (missed focus — bad)
    """
    if not faces:
        return 0.5  # neutral: no face to compare against

    face_mask = np.zeros(gray.shape, dtype=np.uint8)
    for (x, y, w, h) in faces:
        face_mask[y : y + h, x : x + w] = 255
    bg_mask = cv2.bitwise_not(face_mask)

    lap = np.abs(cv2.Laplacian(gray, cv2.CV_64F))
    face_pixels = lap[face_mask > 0]
    bg_pixels   = lap[bg_mask > 0]

    if len(face_pixels) < 100 or len(bg_pixels) < 100:
        return 0.5

    face_sharp = float(np.mean(face_pixels))
    bg_sharp   = float(np.mean(bg_pixels))

    if bg_sharp < 1.0:
        return 1.0

    ratio = face_sharp / bg_sharp
    # ratio >= FACE_VS_BG_RATIO_GOOD → score 1.0; ratio = 1.0 → score 0.6; ratio < 0.5 → score 0
    if ratio >= FACE_VS_BG_RATIO_GOOD:
        return 1.0
    if ratio >= 1.0:
        return 0.6 + 0.4 * (ratio - 1.0) / (FACE_VS_BG_RATIO_GOOD - 1.0)
    return max(0.0, 0.6 * (ratio / 1.0))


def _score_exposure(gray: np.ndarray) -> float:
    mean = float(np.mean(gray))
    return max(0.0, 1.0 - abs(mean - EXPOSURE_IDEAL) / EXPOSURE_RANGE)


def _score_noise(gray: np.ndarray) -> float:
    blurred  = cv2.GaussianBlur(gray, (5, 5), 0)
    residual = gray.astype(np.float32) - blurred.astype(np.float32)
    noise    = float(np.std(residual))
    return max(0.0, 1.0 - noise / NOISE_MAX)


def _categorize(score: float) -> str:
    if score >= DELIVER_MIN_SCORE:
        return "deliver"
    if score >= MAYBE_MIN_SCORE:
        return "maybe"
    return "reject"


# ── Perceptual hash ───────────────────────────────────────────────────────────

def _perceptual_hash(img_bgr: np.ndarray):
    if not IMAGEHASH_AVAILABLE:
        return None
    try:
        rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        return imagehash.phash(PIL.Image.fromarray(rgb))
    except Exception:
        return None


# ── Image loader ──────────────────────────────────────────────────────────────

def _load_image(path: Path):
    if path.suffix.lower() in RAW_EXTENSIONS:
        if not RAWPY_AVAILABLE:
            log.error("rawpy not installed — run: pip install rawpy")
            return None
        try:
            with rawpy.imread(str(path)) as raw:
                rgb = raw.postprocess(
                    use_camera_wb=True, half_size=True,
                    no_auto_bright=False, output_bps=8,
                )
            return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except Exception as exc:
            log.warning("RAW decode failed for %s: %s", path.name, exc)
            return None
    return cv2.imread(str(path))


# ── Main entry ────────────────────────────────────────────────────────────────

def analyze_image(image_path) -> tuple[str | None, float | None, dict | None]:
    """
    Analyze a single image.
    Returns (category, score, metrics) where category is 'deliver', 'maybe', or 'reject'.
    Returns (None, None, None) if the file cannot be read.
    """
    path = Path(image_path)
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        return None, None, None

    img = _load_image(path)
    if img is None:
        log.warning("Could not read: %s", path.name)
        return None, None, None

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # ── Step 1: hard reject ──────────────────────────────────────────────────
    reject_reason = hard_reject(gray)
    if reject_reason:
        metrics = {
            "reject_reason": reject_reason,
            "raw_exposure":  round(float(np.mean(gray)), 1),
            "raw_sharpness": round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1),
            "phash":         _perceptual_hash(img),
        }
        return "reject", 0.0, metrics

    # ── Step 2: score ────────────────────────────────────────────────────────
    faces    = _detect_faces(gray)
    coverage = _face_coverage_ratio(faces, gray)

    s_face_cov  = _score_face_coverage(coverage)
    s_face_bg   = _score_face_vs_bg(faces, gray)
    s_exposure  = _score_exposure(gray)
    s_noise     = _score_noise(gray)

    total = (
        s_face_cov  * WEIGHTS["face_coverage"] +
        s_face_bg   * WEIGHTS["face_vs_bg"]    +
        s_exposure  * WEIGHTS["exposure"]      +
        s_noise     * WEIGHTS["noise"]
    )

    category = _categorize(total)

    metrics = {
        "category":          category,
        "score":             round(total, 3),
        "face_coverage_pct": round(coverage * 100, 1),
        "face_count":        len(faces),
        "face_cov_score":    round(s_face_cov, 3),
        "face_bg_score":     round(s_face_bg, 3),
        "exposure_score":    round(s_exposure, 3),
        "noise_score":       round(s_noise, 3),
        "raw_exposure":      round(float(np.mean(gray)), 1),
        "raw_sharpness":     round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1),
        "raw_noise":         round(float(np.std(
            gray.astype(np.float32) - cv2.GaussianBlur(gray, (5, 5), 0).astype(np.float32)
        )), 2),
        "phash":             _perceptual_hash(img),
    }

    return category, total, metrics
