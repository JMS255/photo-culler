"""
Persistent settings — stored in %APPDATA%\PhotoCuller\settings.json
API key never touches source code or the exe bundle.
"""

import json
import os
from pathlib import Path


def _settings_path() -> Path:
    appdata = os.environ.get("APPDATA", str(Path.home()))
    folder  = Path(appdata) / "PhotoCuller"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "settings.json"


def load() -> dict:
    path = _settings_path()
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save(data: dict) -> None:
    _settings_path().write_text(
        json.dumps(data, indent=2), encoding="utf-8"
    )


def get(key: str, default=None):
    return load().get(key, default)


def set(key: str, value) -> None:
    data = load()
    data[key] = value
    save(data)
