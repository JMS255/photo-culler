"""
Gemini AI photo review — runs after the main culling pass.
Sends photos from deliver/ and maybe/ to Gemini Vision and moves them
based on whether Gemini considers them client-deliverable.
"""

import io
import json
import logging
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import PIL.Image

log = logging.getLogger(__name__)

GEMINI_MODELS = {
    "standard": "gemini-2.5-flash",
    "budget":   "gemini-1.5-flash-8b",  # ~4x cheaper, same quality for photo review
}
MAX_WORKERS   = 3
RESIZE_MAX_PX = 512  # enough for quality judgment, minimizes token cost

_PROMPT = """You are assisting a professional event photographer with photo culling.

Look at this photo and decide: is it client-deliverable?

Check for:
- Main subjects have open eyes (closed eyes = not deliverable)
- Main subjects are in focus, not the background
- Exposure is acceptable — not severely dark or blown out
- There is a clear subject or a meaningful moment
- The photo would not embarrass a professional photographer

Reply in JSON only — no other text:
{
  "deliverable": true or false,
  "confidence": 0.0 to 1.0,
  "reason": "one short sentence"
}"""

RAW_EXTENSIONS = {".arw", ".cr2", ".cr3", ".nef", ".nrw", ".dng", ".raf", ".orf", ".rw2"}


# ── Image loading ─────────────────────────────────────────────────────────────

def _load_pil(path: Path) -> PIL.Image.Image | None:
    if path.suffix.lower() in RAW_EXTENSIONS:
        try:
            import rawpy
            with rawpy.imread(str(path)) as raw:
                # Try embedded JPEG thumbnail first — ~10x faster than full decode
                try:
                    thumb = raw.extract_thumb()
                    if thumb.format == rawpy.ThumbFormat.JPEG:
                        return PIL.Image.open(io.BytesIO(thumb.data)).convert("RGB")
                except Exception:
                    pass
                # Fallback: decode the RAW
                rgb = raw.postprocess(use_camera_wb=True, half_size=True, output_bps=8)
                return PIL.Image.fromarray(rgb)
        except Exception as exc:
            log.warning("RAW load failed %s: %s", path.name, exc)
            return None
    img = cv2.imread(str(path))
    if img is None:
        return None
    return PIL.Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))


def _resize(pil_img: PIL.Image.Image, max_px: int = RESIZE_MAX_PX) -> PIL.Image.Image:
    w, h = pil_img.size
    if max(w, h) <= max_px:
        return pil_img
    scale = max_px / max(w, h)
    return pil_img.resize((int(w * scale), int(h * scale)), PIL.Image.LANCZOS)


# ── Single photo review ───────────────────────────────────────────────────────

def review_photo(image_path, api_key: str, model: str = "standard") -> dict:
    """
    Returns dict: {deliverable: bool|None, confidence: float, reason: str}
    deliverable=None means the API call failed.
    """
    try:
        import google.generativeai as genai
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel(GEMINI_MODELS.get(model, GEMINI_MODELS["standard"]))

        pil = _load_pil(Path(image_path))
        if pil is None:
            return {"deliverable": None, "confidence": 0.0, "reason": "could not load image"}

        pil = _resize(pil)
        response = model.generate_content([_PROMPT, pil])
        text = re.sub(r"```json\s*|\s*```", "", response.text.strip()).strip()
        data = json.loads(text)

        return {
            "deliverable": bool(data.get("deliverable", False)),
            "confidence":  float(data.get("confidence", 0.5)),
            "reason":      str(data.get("reason", "")),
        }
    except json.JSONDecodeError:
        log.warning("Gemini non-JSON response for %s", Path(image_path).name)
        return {"deliverable": None, "confidence": 0.0, "reason": "parse error"}
    except Exception as exc:
        log.error("Gemini API error for %s: %s", Path(image_path).name, exc)
        return {"deliverable": None, "confidence": 0.0, "reason": str(exc)}


# ── Folder review ─────────────────────────────────────────────────────────────

def review_output(
    output_dir: str,
    api_key: str,
    review_deliver: bool = False,
    review_maybe: bool = True,
    model: str = "standard",
    stop_event=None,
    progress_cb=None,
) -> dict:
    """
    Reviews deliver/ and/or maybe/ folders.
    - maybe/ photo approved  → moved to deliver/
    - deliver/ photo rejected → moved to maybe/

    Returns summary: {upgraded, downgraded, confirmed, errors}
    """
    from config import SUPPORTED_EXTENSIONS

    base         = Path(output_dir)
    deliver_dir  = base / "deliver"
    maybe_dir    = base / "maybe"
    deliver_dir.mkdir(parents=True, exist_ok=True)
    maybe_dir.mkdir(parents=True, exist_ok=True)

    folders_to_review = []
    if review_deliver:
        folders_to_review.append(("deliver", deliver_dir))
    if review_maybe:
        folders_to_review.append(("maybe", maybe_dir))

    counts = {"upgraded": 0, "downgraded": 0, "confirmed": 0, "errors": 0}

    for folder_name, folder_path in folders_to_review:
        images = sorted(
            p for p in folder_path.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
        )
        if not images:
            continue

        total = len(images)
        log.info("Gemini reviewing %s/ (%d photos, %d concurrent)...",
                 folder_name, total, MAX_WORKERS)

        completed = [0]

        def _review_one(img):
            return img, review_photo(img, api_key, model=model)

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {pool.submit(_review_one, img): img for img in images}
            for future in as_completed(futures):
                if stop_event and stop_event.is_set():
                    pool.shutdown(wait=False, cancel_futures=True)
                    log.info("Gemini review stopped by user.")
                    return counts

                completed[0] += 1
                if progress_cb:
                    progress_cb(completed[0], total, folder_name, futures[future].name)

                img, result = future.result()

                if result["deliverable"] is None:
                    counts["errors"] += 1
                    log.warning("  [GEMINI ERR]  %s — %s", img.name, result["reason"])
                    continue

                deliverable = result["deliverable"]
                pct         = int(result["confidence"] * 100)
                reason      = result["reason"]

                if folder_name == "deliver" and not deliverable:
                    dest = _safe_dest(maybe_dir, img)
                    shutil.move(str(img), str(dest))
                    counts["downgraded"] += 1
                    log.info("  [↓ maybe  ]  %s  (%d%%)  %s", img.name, pct, reason)

                elif folder_name == "maybe" and deliverable:
                    dest = _safe_dest(deliver_dir, img)
                    shutil.move(str(img), str(dest))
                    counts["upgraded"] += 1
                    log.info("  [↑ deliver]  %s  (%d%%)  %s", img.name, pct, reason)

                else:
                    counts["confirmed"] += 1
                    icon = "✓" if deliverable else "✗"
                    log.info("  [%s confirm]  %s  (%d%%)  %s", icon, img.name, pct, reason)

    log.info(
        "Gemini done — ↑ upgraded: %d  ↓ downgraded: %d  confirmed: %d  errors: %d",
        counts["upgraded"], counts["downgraded"], counts["confirmed"], counts["errors"],
    )
    return counts


def _safe_dest(folder: Path, src: Path) -> Path:
    dest = folder / src.name
    counter = 1
    while dest.exists():
        dest = folder / f"{src.stem}_{counter}{src.suffix}"
        counter += 1
    return dest
