"""TDD tests for src/config.py — written BEFORE implementation (Red phase)."""
import json
from pathlib import Path

import pytest

from src.config import Config, DEFAULT_KEYMAP


class TestConfig:
    def test_loads_defaults_when_no_file(self, tmp_path: Path) -> None:
        config_path = tmp_path / "nonexistent_config.json"
        config = Config(str(config_path))
        km = config.get_keymap()
        assert km == DEFAULT_KEYMAP

    def test_default_keymap_has_required_keys(self) -> None:
        config_path = Path("/nonexistent/path/config.json")
        config = Config(str(config_path))
        km = config.get_keymap()
        assert "keep" in km
        assert "delete" in km
        assert "skip" in km
        assert "prev" in km
        assert "undo" in km

    def test_saves_and_loads_custom_keymap(self, tmp_path: Path) -> None:
        config_path = tmp_path / "config.json"
        config = Config(str(config_path))
        custom = {
            "keep": ["k"],
            "delete": ["d"],
            "skip": ["s"],
            "prev": ["p"],
            "undo": ["u"],
        }
        config.set_keymap(custom)
        # Re-load from disk
        config2 = Config(str(config_path))
        assert config2.get_keymap() == custom

    def test_round_trip_preserves_lists(self, tmp_path: Path) -> None:
        config_path = tmp_path / "config.json"
        config = Config(str(config_path))
        km = config.get_keymap()
        for key, value in km.items():
            assert isinstance(value, list), f"Key {key} should be a list of key bindings"

    def test_config_file_is_valid_json(self, tmp_path: Path) -> None:
        config_path = tmp_path / "config.json"
        config = Config(str(config_path))
        config.get_keymap()  # Trigger initialization/save
        # After saving, the file should be valid JSON
        if config_path.exists():
            data = json.loads(config_path.read_text())
            assert "keymap" in data

    def test_partial_custom_config_merges_defaults(self, tmp_path: Path) -> None:
        """If config file only overrides some keys, the rest use defaults."""
        config_path = tmp_path / "config.json"
        partial = {"keymap": {"keep": ["k"]}}
        config_path.write_text(json.dumps(partial))
        config = Config(str(config_path))
        km = config.get_keymap()
        assert km["keep"] == ["k"]
        # Others should still be present from defaults
        assert "delete" in km
        assert "skip" in km
