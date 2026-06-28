"""TDD tests for src/library.py — written BEFORE implementation (Red phase)."""
from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest

from src.library import RecentsStore, db_path_for_folder


# ---------------------------------------------------------------------------
# db_path_for_folder
# ---------------------------------------------------------------------------


class TestDbPathForFolder:
    def test_returns_path_under_libraries(self, tmp_path: Path) -> None:
        """Returned path is <app_dir>/libraries/<64-hex-chars>.db"""
        result = db_path_for_folder("/some/folder", app_dir=tmp_path)
        assert result.parent == tmp_path / "libraries"
        assert result.suffix == ".db"
        # SHA-256 hex digest is exactly 64 characters
        assert len(result.stem) == 64
        assert all(c in "0123456789abcdef" for c in result.stem)

    def test_deterministic(self, tmp_path: Path) -> None:
        """Same folder always maps to the same path."""
        p1 = db_path_for_folder("/photos/2024", app_dir=tmp_path)
        p2 = db_path_for_folder("/photos/2024", app_dir=tmp_path)
        assert p1 == p2

    def test_normalized_paths_map_to_same_result(self, tmp_path: Path) -> None:
        """Trailing slash, dot components — all the same folder, same path."""
        base = db_path_for_folder("/a/b", app_dir=tmp_path)
        with_slash = db_path_for_folder("/a/b/", app_dir=tmp_path)
        with_dot = db_path_for_folder("/a/./b", app_dir=tmp_path)
        assert base == with_slash
        assert base == with_dot

    def test_different_folders_give_different_paths(self, tmp_path: Path) -> None:
        p1 = db_path_for_folder("/photos/2024", app_dir=tmp_path)
        p2 = db_path_for_folder("/photos/2023", app_dir=tmp_path)
        assert p1 != p2

    def test_does_not_create_anything_on_disk(self, tmp_path: Path) -> None:
        """Pure function — no IO side effects."""
        libraries_dir = tmp_path / "libraries"
        db_path_for_folder("/some/folder", app_dir=tmp_path)
        assert not libraries_dir.exists()

    def test_accepts_path_object(self, tmp_path: Path) -> None:
        """folder arg can be a Path as well as a str."""
        result_str = db_path_for_folder("/photos/2024", app_dir=tmp_path)
        result_path = db_path_for_folder(Path("/photos/2024"), app_dir=tmp_path)
        assert result_str == result_path


# ---------------------------------------------------------------------------
# RecentsStore
# ---------------------------------------------------------------------------


class TestRecentsStoreBasic:
    def test_missing_file_returns_empty_entries(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        assert store.entries() == []

    def test_corrupt_json_returns_empty_entries(self, tmp_path: Path) -> None:
        recents_file = tmp_path / "recents.json"
        recents_file.write_text("not valid json{{{{")
        store = RecentsStore(recents_file)
        assert store.entries() == []

    def test_upsert_creates_parent_directory(self, tmp_path: Path) -> None:
        recents_file = tmp_path / "nested" / "deep" / "recents.json"
        store = RecentsStore(recents_file)
        store.upsert("/some/path", "abc123.db", "2026-06-28T12:00:00")
        assert recents_file.exists()


class TestRecentsStoreUpsert:
    def test_upsert_then_entries_returns_entry(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        store.upsert("/photos/2024", "deadbeef.db", "2026-06-28T10:00:00")
        entries = store.entries()
        assert len(entries) == 1
        assert entries[0]["path"] == "/photos/2024"
        assert entries[0]["db"] == "deadbeef.db"
        assert entries[0]["last_opened"] == "2026-06-28T10:00:00"

    def test_upsert_explicit_last_opened_is_preserved(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        store.upsert("/photos/2024", "aabbcc.db", "2025-01-15T08:30:00")
        entries = store.entries()
        assert entries[0]["last_opened"] == "2025-01-15T08:30:00"

    def test_upsert_without_last_opened_generates_timestamp(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        before = datetime.now().isoformat(timespec="seconds")
        store.upsert("/photos/2024", "aabbcc.db")
        after = datetime.now().isoformat(timespec="seconds")
        entries = store.entries()
        ts = entries[0]["last_opened"]
        # Verify it's a parseable ISO timestamp between before and after
        assert before <= ts <= after

    def test_upsert_same_path_updates_not_duplicates(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        store.upsert("/photos/2024", "old.db", "2026-01-01T00:00:00")
        store.upsert("/photos/2024", "new.db", "2026-06-28T12:00:00")
        entries = store.entries()
        assert len(entries) == 1
        assert entries[0]["db"] == "new.db"
        assert entries[0]["last_opened"] == "2026-06-28T12:00:00"

    def test_upsert_persists_to_disk(self, tmp_path: Path) -> None:
        recents_file = tmp_path / "recents.json"
        store = RecentsStore(recents_file)
        store.upsert("/photos/2024", "cafebabe.db", "2026-06-28T10:00:00")
        # Re-read from disk with a fresh instance
        store2 = RecentsStore(recents_file)
        entries = store2.entries()
        assert len(entries) == 1
        assert entries[0]["path"] == "/photos/2024"

    def test_missing_not_persisted_to_file(self, tmp_path: Path) -> None:
        """The 'missing' computed field must NOT be written to the JSON file."""
        recents_file = tmp_path / "recents.json"
        store = RecentsStore(recents_file)
        store.upsert("/nonexistent/path", "abc.db", "2026-06-28T10:00:00")
        raw = json.loads(recents_file.read_text())
        for entry in raw["recents"]:
            assert "missing" not in entry


class TestRecentsStoreSorting:
    def test_entries_sorted_most_recent_first(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        store.upsert("/photos/old", "old.db", "2025-01-01T00:00:00")
        store.upsert("/photos/new", "new.db", "2026-06-28T12:00:00")
        store.upsert("/photos/mid", "mid.db", "2026-03-15T06:00:00")
        entries = store.entries()
        assert entries[0]["path"] == "/photos/new"
        assert entries[1]["path"] == "/photos/mid"
        assert entries[2]["path"] == "/photos/old"


class TestRecentsStoreMissingFlag:
    def test_missing_true_for_nonexistent_path(self, tmp_path: Path) -> None:
        store = RecentsStore(tmp_path / "recents.json")
        store.upsert("/absolutely/nonexistent/path/xyz", "abc.db", "2026-06-28T10:00:00")
        entries = store.entries()
        assert entries[0]["missing"] is True

    def test_missing_false_for_existing_directory(self, tmp_path: Path) -> None:
        real_dir = tmp_path / "real_photos"
        real_dir.mkdir()
        store = RecentsStore(tmp_path / "recents.json")
        store.upsert(str(real_dir), "abc.db", "2026-06-28T10:00:00")
        entries = store.entries()
        assert entries[0]["missing"] is False
