"""TDD tests for src/source.py — written BEFORE implementation (Red phase)."""
import hashlib
from pathlib import Path

import pytest

from src.source import LocalFolderSource, PhotoRecord


class TestLocalFolderSource:
    def test_finds_jpg_and_jpeg_and_png(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        filenames = {r.path.name for r in records}
        assert "alpha.jpg" in filenames
        assert "beta.jpeg" in filenames
        assert "gamma.jpg" in filenames
        assert "delta.png" in filenames

    def test_skips_non_images(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        filenames = {r.path.name for r in records}
        assert "notes.txt" not in filenames

    def test_extracts_dimensions(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = {r.path.name: r for r in source.scan()}
        assert records["alpha.jpg"].width == 200
        assert records["alpha.jpg"].height == 150
        assert records["beta.jpeg"].width == 320
        assert records["beta.jpeg"].height == 240

    def test_computes_file_hash(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        for r in records:
            # Hash should be a non-empty hex string
            assert r.file_hash
            assert len(r.file_hash) == 64  # sha256 hex

        # Two different files should have different hashes
        hashes = [r.file_hash for r in records]
        assert len(hashes) == len(set(hashes))

    def test_hash_matches_sha256_of_file(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = {r.path.name: r for r in source.scan()}
        alpha = records["alpha.jpg"]
        expected = hashlib.sha256(alpha.path.read_bytes()).hexdigest()
        assert alpha.file_hash == expected

    def test_taken_at_falls_back_to_mtime(self, photo_dir: Path) -> None:
        """Test images have no EXIF DateTimeOriginal so taken_at = file mtime."""
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        for r in records:
            assert r.taken_at is not None
            # Should be an ISO-format string
            assert "T" in r.taken_at or "-" in r.taken_at

    def test_source_name_is_local(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        for r in records:
            assert r.source == "local"

    def test_verdict_defaults_to_undecided(self, photo_dir: Path) -> None:
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        for r in records:
            assert r.verdict == "undecided"

    def test_empty_folder_returns_empty(self, tmp_path: Path) -> None:
        source = LocalFolderSource(str(tmp_path))
        assert list(source.scan()) == []
