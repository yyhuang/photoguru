"""Keymap config — loads from JSON file, falls back to defaults."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_KEYMAP: dict[str, list[str]] = {
    "keep":   ["ArrowRight"],
    "delete": ["ArrowLeft"],
    "skip":   ["ArrowDown", " "],
    "prev":   ["ArrowUp"],
    "undo":   ["z"],
}


class Config:
    """Load/save config.json with keymap. Falls back to defaults for missing keys."""

    def __init__(self, config_path: str) -> None:
        self._path = Path(config_path)
        self._data: dict[str, Any] = {}
        self._load()

    def _load(self) -> None:
        if self._path.exists():
            try:
                self._data = json.loads(self._path.read_text())
            except (json.JSONDecodeError, OSError):
                self._data = {}
        else:
            self._data = {}

    def get_keymap(self) -> dict[str, list[str]]:
        """Return merged keymap: user overrides merged over defaults."""
        user_km: dict[str, list[str]] = self._data.get("keymap", {})
        merged = dict(DEFAULT_KEYMAP)
        merged.update(user_km)
        return merged

    def set_keymap(self, keymap: dict[str, list[str]]) -> None:
        """Persist a new keymap to disk."""
        self._data["keymap"] = keymap
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._data, indent=2))
