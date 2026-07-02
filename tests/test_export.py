"""TDD tests for src/export.py — written BEFORE implementation (Red phase).

Covers copy_photos / move_photos (step 1) and trash_photos (step 2): pure
file-op functions over tmp dirs. Never touch the real OS Trash — trash tests
inject a fake trash_fn.
"""
from pathlib import Path

import pytest

from src.export import copy_photos, move_photos, trash_photos


def _make_file(path: Path, content: bytes = b"data") -> Path:
    path.write_bytes(content)
    return path


class TestCopyPhotos:
    def test_copies_files_to_dest(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "dest"
        a = _make_file(src_dir / "a.jpg", b"aaa")
        b = _make_file(src_dir / "b.jpg", b"bbb")

        result = copy_photos([str(a), str(b)], str(dest_dir))

        assert result.done == 2
        assert (dest_dir / "a.jpg").read_bytes() == b"aaa"
        assert (dest_dir / "b.jpg").read_bytes() == b"bbb"
        # Originals untouched
        assert a.exists()
        assert b.exists()

    def test_creates_dest_dir_if_missing(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "does" / "not" / "exist"
        a = _make_file(src_dir / "a.jpg")

        result = copy_photos([str(a)], str(dest_dir))

        assert result.done == 1
        assert (dest_dir / "a.jpg").exists()

    def test_collision_gets_finder_style_suffix(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "dest"
        dest_dir.mkdir()
        # Pre-existing file at dest with the same name
        _make_file(dest_dir / "IMG_1234.jpg", b"existing")
        a = _make_file(src_dir / "IMG_1234.jpg", b"new-content")

        result = copy_photos([str(a)], str(dest_dir))

        assert result.done == 1
        # Original file untouched
        assert (dest_dir / "IMG_1234.jpg").read_bytes() == b"existing"
        # New file suffixed
        assert (dest_dir / "IMG_1234 (1).jpg").read_bytes() == b"new-content"

    def test_multiple_collisions_increment_suffix(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "dest"
        dest_dir.mkdir()
        _make_file(dest_dir / "a.jpg", b"0")
        _make_file(dest_dir / "a (1).jpg", b"1")
        a = _make_file(src_dir / "a.jpg", b"new")

        result = copy_photos([str(a)], str(dest_dir))

        assert result.done == 1
        assert (dest_dir / "a (2).jpg").read_bytes() == b"new"

    def test_missing_source_is_skipped_and_reported(self, tmp_path: Path) -> None:
        dest_dir = tmp_path / "dest"
        missing = tmp_path / "src" / "ghost.jpg"

        result = copy_photos([str(missing)], str(dest_dir))

        assert result.done == 0
        assert result.skipped_missing == [str(missing)]
        assert result.failed is None

    def test_partial_failure_stops_and_reports(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "dest"
        a = _make_file(src_dir / "a.jpg")
        b = _make_file(src_dir / "b.jpg")
        c = _make_file(src_dir / "c.jpg")

        import shutil as shutil_mod
        real_copy2 = shutil_mod.copy2
        calls = {"n": 0}

        def flaky_copy2(src: str, dst: str) -> None:
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("disk full")
            real_copy2(src, dst)

        monkeypatch.setattr("src.export.shutil.copy2", flaky_copy2)

        result = copy_photos([str(a), str(b), str(c)], str(dest_dir))

        assert result.done == 1
        assert result.failed == str(b)
        assert result.error == "disk full"
        # File c never attempted
        assert not (dest_dir / "c.jpg").exists()


class TestMovePhotos:
    def test_moves_files_and_removes_originals(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "dest"
        a = _make_file(src_dir / "a.jpg", b"aaa")

        result = move_photos([str(a)], str(dest_dir))

        assert result.done == 1
        assert not a.exists()
        assert (dest_dir / "a.jpg").read_bytes() == b"aaa"

    def test_move_collision_gets_suffix(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        dest_dir = tmp_path / "dest"
        dest_dir.mkdir()
        _make_file(dest_dir / "a.jpg", b"existing")
        a = _make_file(src_dir / "a.jpg", b"new")

        result = move_photos([str(a)], str(dest_dir))

        assert result.done == 1
        assert (dest_dir / "a.jpg").read_bytes() == b"existing"
        assert (dest_dir / "a (1).jpg").read_bytes() == b"new"
        assert not a.exists()

    def test_missing_source_is_skipped_and_reported(self, tmp_path: Path) -> None:
        dest_dir = tmp_path / "dest"
        missing = tmp_path / "src" / "ghost.jpg"

        result = move_photos([str(missing)], str(dest_dir))

        assert result.done == 0
        assert result.skipped_missing == [str(missing)]
        assert result.failed is None


class TestTrashPhotos:
    def test_calls_trash_fn_per_file(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        a = _make_file(src_dir / "a.jpg")
        b = _make_file(src_dir / "b.jpg")
        trashed: list[str] = []

        def fake_trash(path: str) -> None:
            trashed.append(path)

        result = trash_photos([str(a), str(b)], trash_fn=fake_trash)

        assert result.done == 2
        assert trashed == [str(a), str(b)]

    def test_missing_source_is_skipped_and_reported(self, tmp_path: Path) -> None:
        missing = tmp_path / "ghost.jpg"
        trashed: list[str] = []

        def fake_trash(path: str) -> None:
            trashed.append(path)

        result = trash_photos([str(missing)], trash_fn=fake_trash)

        assert result.done == 0
        assert result.skipped_missing == [str(missing)]
        assert trashed == []

    def test_partial_failure_stops_and_reports(self, tmp_path: Path) -> None:
        src_dir = tmp_path / "src"
        src_dir.mkdir()
        a = _make_file(src_dir / "a.jpg")
        b = _make_file(src_dir / "b.jpg")
        c = _make_file(src_dir / "c.jpg")

        def flaky_trash(path: str) -> None:
            if path == str(b):
                raise OSError("permission denied")

        result = trash_photos([str(a), str(b), str(c)], trash_fn=flaky_trash)

        assert result.done == 1
        assert result.failed == str(b)
        assert result.error == "permission denied"

    def test_default_trash_fn_is_send2trash(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Default trash_fn wired to send2trash.send2trash without being called
        here (never touch the real OS Trash in tests)."""
        calls: list[str] = []
        monkeypatch.setattr("src.export.send2trash", lambda p: calls.append(p))
        a = _make_file(tmp_path / "a.jpg")

        result = trash_photos([str(a)])

        assert result.done == 1
        assert calls == [str(a)]
