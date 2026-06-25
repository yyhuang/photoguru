"""Shared fixtures for all tests."""
import io
from pathlib import Path

import pytest
from PIL import Image


def make_jpeg(path: Path, width: int = 100, height: int = 80, color: tuple[int, int, int] = (128, 64, 32)) -> Path:
    """Create a minimal JPEG file at path and return path."""
    img = Image.new("RGB", (width, height), color=color)
    img.save(path, format="JPEG")
    return path


@pytest.fixture
def photo_dir(tmp_path: Path) -> Path:
    """A temp directory with a few test images and a non-image file."""
    images = tmp_path / "photos"
    images.mkdir()
    make_jpeg(images / "alpha.jpg", 200, 150)
    make_jpeg(images / "beta.jpeg", 320, 240)
    make_jpeg(images / "gamma.jpg", 100, 100, (0, 128, 255))
    # PNG
    img = Image.new("RGB", (50, 50), (255, 0, 0))
    img.save(images / "delta.png", format="PNG")
    # Non-image — should be ignored
    (images / "notes.txt").write_text("not a photo")
    return images
