"""Thumbnail generation with on-disk cache keyed by file_hash."""
from __future__ import annotations

from pathlib import Path

from PIL import Image

THUMB_SIZE = (400, 400)


class ThumbnailCache:
    """Generate and cache thumbnails. Cache key is file_hash so re-runs are instant."""

    def __init__(self, cache_dir: str) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def get_or_create(self, image_path: Path, file_hash: str) -> Path:
        """Return path to thumbnail, generating it if not cached."""
        thumb_path = self.cache_dir / f"{file_hash}.jpg"
        if thumb_path.exists():
            return thumb_path
        with Image.open(image_path) as img:
            img = img.copy()
            img.thumbnail(THUMB_SIZE, Image.Resampling.LANCZOS)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            img.save(thumb_path, format="JPEG", quality=85)
        return thumb_path
