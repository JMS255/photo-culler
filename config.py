from pathlib import Path

# ------- Folders -------
WATCH_FOLDER  = str(Path.home() / "Pictures" / "culling_inbox")
OUTPUT_FOLDER = str(Path.home() / "Pictures" / "culled")

# ------- Supported formats -------
SUPPORTED_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp", ".webp",
    ".arw", ".cr2", ".cr3", ".nef", ".nrw", ".dng", ".raf", ".orf", ".rw2",
}

# ------- Hard reject thresholds -------
# Photos that fail ANY of these go straight to reject/ — no scoring needed

# Exposure: mean pixel brightness on 0-255 grayscale
HARD_REJECT_MIN_BRIGHTNESS = 32    # below this = too dark to recover
HARD_REJECT_MAX_BRIGHTNESS = 238   # above this = blown out

# Sharpness: Laplacian variance — below this = completely unusable blur
HARD_REJECT_MIN_SHARPNESS = 25.0

# Motion blur: Sobel directional energy ratio — above this = subject was moving
MOTION_BLUR_RATIO = 5.0

# Blink detection: only applied when face is large enough to reliably detect eyes
# Face must cover at least this fraction of the frame before blink check runs
BLINK_MIN_FACE_COVERAGE = 0.04     # 4% of frame

# ------- Scoring weights (must sum to 1.0) -------
# Applied only to photos that pass hard reject
WEIGHTS = {
    "face_coverage":   0.35,   # how much of frame is face — rewards portraits
    "face_vs_bg":      0.30,   # face sharper than background — subject in focus
    "exposure":        0.20,   # well-exposed for the scene
    "noise":           0.15,   # low grain
}

# ------- Scoring thresholds -------
DELIVER_MIN_SCORE = 0.52    # above this → deliver/
MAYBE_MIN_SCORE   = 0.28    # above this → maybe/  (below → reject/)

# ------- Face scoring helpers -------
# Face coverage fraction → face score
FACE_COVERAGE_EXCELLENT = 0.10   # 10%+ of frame = close portrait
FACE_COVERAGE_GOOD      = 0.04   # 4-10% = decent subject presence
FACE_COVERAGE_WEAK      = 0.01   # 1-4% = subject is small
# Below FACE_COVERAGE_WEAK = no significant face in frame

# Face vs background sharpness ratio → in-focus bonus
# ratio > 1.0 means face is sharper than background (good)
FACE_VS_BG_RATIO_GOOD = 1.5      # face clearly sharper than background

# Exposure scoring: indoor events are darker — use a wider acceptable range
EXPOSURE_IDEAL  = 110.0          # slightly darker than 128 for indoor events
EXPOSURE_RANGE  = 90.0           # acceptable deviation

# Noise: Gaussian-residual std-dev
NOISE_MAX = 20.0

# ------- Burst / duplicate detection -------
SIMILARITY_THRESHOLD = 8
