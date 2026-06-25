"""Source abstraction for photo ingestion.

Defines the PhotoRecord dataclass and the Source protocol.
LocalFolderSource scans a local directory for image files.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Iterator, Protocol

from PIL import Image
from PIL.ExifTags import TAGS

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}


@dataclass
class PhotoRecord:
    """All fields that describe a single photo before DB insertion."""

    source: str
    path: Path
    file_hash: str
    taken_at: str
    width: int
    height: int
    verdict: str = "undecided"
    # Phase-2+ fields — populated as None in Phase 1
    is_screenshot: int = 0
    blur_score: float | None = None
    burst_group_id: str | None = None
    is_burst_best: int | None = None


class Source(Protocol):
    """Protocol satisfied by any photo source (local folder, Google Photos, …)."""

    def scan(self) -> Iterator[PhotoRecord]:
        ...


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _get_exif_taken_at(img: Image.Image) -> str | None:
    """Return DateTimeOriginal from EXIF as ISO string, or None."""
    try:
        exif_data = img._getexif()  # type: ignore[attr-defined]
        if exif_data is None:
            return None
        for tag_id, value in exif_data.items():
            tag = TAGS.get(tag_id, tag_id)
            if tag == "DateTimeOriginal":
                # EXIF format: "2024:07:01 12:34:56"
                dt = datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S")
                return dt.isoformat()
    except Exception:
        pass
    return None


class LocalFolderSource:
    """Scan a local directory for image files."""

    def __init__(self, folder: str) -> None:
        self.folder = Path(folder)

    def scan(self) -> Iterator[PhotoRecord]:
        for entry in sorted(self.folder.iterdir()):
            if entry.suffix.lower() not in SUPPORTED_EXTENSIONS:
                continue
            if not entry.is_file():
                continue
            try:
                with Image.open(entry) as img:
                    img.load()
                    width, height = img.size
                    taken_at = _get_exif_taken_at(img)
            except Exception:
                continue  # skip unreadable files

            if taken_at is None:
                mtime = os.path.getmtime(entry)
                taken_at = datetime.fromtimestamp(mtime).isoformat()

            file_hash = _sha256(entry)

            yield PhotoRecord(
                source="local",
                path=entry,
                file_hash=file_hash,
                taken_at=taken_at,
                width=width,
                height=height,
            )
