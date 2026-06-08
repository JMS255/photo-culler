"""
Photo Culler
============
Usage:
  python main.py                          # uses folders from config.py
  python main.py <watch_folder>
  python main.py <watch_folder> <output>

Output folders:
  <output>/deliver/     safe to edit and send to the client
  <output>/maybe/       worth a quick look — borderline shots
  <output>/reject/      technical failures (blurry, dark, blinking, etc.)
  <output>/duplicates/  burst extras — best of each burst is already in deliver/maybe

Originals are NEVER deleted — only copied.
"""

import sys
import time
import logging
from pathlib import Path

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

from analyzer import analyze_image
from deduplicator import group_by_similarity
from sorter import setup_output_folders, sort_image
from config import WATCH_FOLDER, OUTPUT_FOLDER, SUPPORTED_EXTENSIONS, SIMILARITY_THRESHOLD

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

_ICON = {"deliver": "✓", "maybe": "?", "reject": "✗"}


def _label(category: str, score: float, metrics: dict) -> str:
    icon = _ICON.get(category, " ")
    reject_reason = metrics.get("reject_reason", "")
    faces = metrics.get("face_count", 0)
    coverage = metrics.get("face_coverage_pct", 0.0)
    exp = metrics.get("raw_exposure", 0.0)
    sharp = metrics.get("raw_sharpness", 0.0)

    if reject_reason:
        return (
            f"[{icon} {category.upper():8}]  reason={reject_reason}"
            f"  exp={exp:.0f}  sharp={sharp:.0f}"
        )
    return (
        f"[{icon} {category.upper():8}]  score={score:.2f}"
        f"  faces={faces}({coverage:.1f}%)  exp={exp:.0f}  sharp={sharp:.0f}"
    )


# ── Batch mode ────────────────────────────────────────────────────────────────

def _scan_existing(watch_dir: str, output_dir: str) -> None:
    images = sorted(
        p for p in Path(watch_dir).iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not images:
        return

    total = len(images)
    log.info("Found %d image(s) — analyzing...", total)

    scored = []
    for i, img in enumerate(images, 1):
        log.info("[%d/%d]  %s", i, total, img.name)
        category, score, metrics = analyze_image(img)
        if category is None:
            continue
        scored.append({"path": img, "category": category, "score": score, "metrics": metrics})

    log.info("Grouping burst duplicates...")
    groups = group_by_similarity(scored, threshold=SIMILARITY_THRESHOLD)

    counts = {"deliver": 0, "maybe": 0, "reject": 0, "duplicates": 0}

    for group in groups:
        best = group[0]
        sort_image(best["path"], best["category"], output_dir, duplicate=False)
        log.info("  %s  %s", _label(best["category"], best["score"], best["metrics"]), best["path"].name)
        counts[best["category"]] += 1

        for dup in group[1:]:
            sort_image(dup["path"], dup["category"], output_dir, duplicate=True)
            counts["duplicates"] += 1

    log.info(
        "\n  ✓ deliver:    %d  (ready to edit & send)\n"
        "  ? maybe:      %d  (quick look recommended)\n"
        "  ✗ reject:     %d  (technical failures)\n"
        "    duplicates: %d  (burst extras)\n",
        counts["deliver"], counts["maybe"], counts["reject"], counts["duplicates"],
    )


# ── Live mode ─────────────────────────────────────────────────────────────────

class PhotoHandler(FileSystemEventHandler):
    def __init__(self, output_dir: str):
        self.output_dir = output_dir

    def on_created(self, event):
        if event.is_directory:
            return
        path = Path(event.src_path)
        if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            return
        time.sleep(0.8)
        self._process(path)

    def _process(self, path: Path) -> None:
        log.info("Analyzing  %s", path.name)
        category, score, metrics = analyze_image(path)
        if category is None:
            log.warning("Skipped (unreadable): %s", path.name)
            return
        sort_image(path, category, self.output_dir)
        log.info("  %s  %s", _label(category, score, metrics), path.name)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    watch_dir  = sys.argv[1] if len(sys.argv) > 1 else WATCH_FOLDER
    output_dir = sys.argv[2] if len(sys.argv) > 2 else OUTPUT_FOLDER

    Path(watch_dir).mkdir(parents=True, exist_ok=True)
    setup_output_folders(output_dir)

    log.info("Watch folder : %s", Path(watch_dir).resolve())
    log.info("Output folder: %s", Path(output_dir).resolve())
    log.info("Ctrl+C to stop.\n")

    _scan_existing(watch_dir, output_dir)

    handler  = PhotoHandler(output_dir)
    observer = Observer()
    observer.schedule(handler, watch_dir, recursive=False)
    observer.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        observer.stop()
        observer.join()
        log.info("Stopped.")


if __name__ == "__main__":
    main()
