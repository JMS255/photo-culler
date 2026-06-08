import shutil
import logging
from pathlib import Path

log = logging.getLogger(__name__)

CATEGORIES = ["deliver", "maybe", "reject", "duplicates"]


def setup_output_folders(output_dir: str | Path) -> Path:
    base = Path(output_dir)
    for folder in CATEGORIES:
        (base / folder).mkdir(parents=True, exist_ok=True)
    return base


def sort_image(
    image_path: str | Path,
    category: str,
    output_dir: str | Path,
    duplicate: bool = False,
) -> Path:
    """
    Copy image into its category folder (or duplicates/ if duplicate=True).
    Originals are never deleted — only copied.
    """
    src    = Path(image_path)
    folder = "duplicates" if duplicate else category
    dest   = Path(output_dir) / folder / src.name

    (Path(output_dir) / folder).mkdir(parents=True, exist_ok=True)

    counter = 1
    while dest.exists():
        dest = dest.parent / f"{src.stem}_{counter}{src.suffix}"
        counter += 1

    shutil.copy2(str(src), str(dest))
    return dest
