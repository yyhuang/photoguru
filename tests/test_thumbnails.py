"""TDD tests for src/thumbnails.py — written BEFORE implementation (Red phase)."""
from pathlib import Path

import pytest
from PIL import Image

from tests.conftest import make_jpeg
from src.thumbnails import ThumbnailCache


class TestThumbnailCache:
    def test_generates_thumbnail(self, photo_dir: Path, tmp_path: Path) -> None:
        cache_dir = tmp_path / "thumbs"
        cache = ThumbnailCache(str(cache_dir))
        src = photo_dir / "alpha.jpg"
        thumb_path = cache.get_or_create(src, "abc123")
        assert thumb_path.exists()

    def test_thumbnail_is_smaller_than_original(self, photo_dir: Path, tmp_path: Path) -> None:
        cache_dir = tmp_path / "thumbs"
        cache = ThumbnailCache(str(cache_dir))
        # Create a large image
        large = tmp_path / "large.jpg"
        make_jpeg(large, 1200, 900)
        thumb_path = cache.get_or_create(large, "large_hash_x")
        img = Image.open(thumb_path)
        assert img.width <= 400
        assert img.height <= 400

    def test_second_call_hits_cache(self, photo_dir: Path, tmp_path: Path) -> None:
        cache_dir = tmp_path / "thumbs"
        cache = ThumbnailCache(str(cache_dir))
        src = photo_dir / "alpha.jpg"
        thumb1 = cache.get_or_create(src, "hashXYZ")
        mtime1 = thumb1.stat().st_mtime
        import time
        time.sleep(0.05)
        thumb2 = cache.get_or_create(src, "hashXYZ")
        # Same path, mtime unchanged (not regenerated)
        assert thumb1 == thumb2
        assert thumb2.stat().st_mtime == mtime1

    def test_cache_keyed_by_hash(self, tmp_path: Path) -> None:
        cache_dir = tmp_path / "thumbs"
        cache = ThumbnailCache(str(cache_dir))
        img1 = tmp_path / "img1.jpg"
        img2 = tmp_path / "img2.jpg"
        make_jpeg(img1, 200, 200, (0, 0, 0))
        make_jpeg(img2, 200, 200, (255, 255, 255))
        t1 = cache.get_or_create(img1, "hash_a")
        t2 = cache.get_or_create(img2, "hash_b")
        assert t1 != t2
