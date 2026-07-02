"""Export-flow file ops: copy / move / trash photos on disk.

Pure functions over lists of source paths. Never overwrite an existing file
in dest — collisions get a Finder-style ``(1)``, ``(2)`` … suffix. A missing
source file is skipped (reported, not raised). Processing is file-by-file and
stops at the first OS error, reporting how far it got.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from send2trash import send2trash


@dataclass
class ExportResult:
    """Outcome of a copy/move/trash batch.

    ``succeeded`` and ``skipped_missing`` hold the source paths (as given by
    the caller) that were processed / skipped. ``dest_paths`` maps source ->
    destination path for successfully copied/moved files (empty for trash,
    which has no destination). ``failed``/``error`` describe the file that
    stopped processing, if any — files after it were never attempted.
    """

    succeeded: list[str] = field(default_factory=list)
    dest_paths: dict[str, str] = field(default_factory=dict)
    skipped_missing: list[str] = field(default_factory=list)
    failed: str | None = None
    error: str | None = None

    @property
    def done(self) -> int:
        return len(self.succeeded)


def _unique_dest(dest_dir: Path, name: str) -> Path:
    """Return a path in dest_dir for `name` that doesn't already exist,
    suffixing Finder-style (`name (1).ext`, `name (2).ext`, …) on collision.
    """
    candidate = dest_dir / name
    if not candidate.exists():
        return candidate
    stem = Path(name).stem
    suffix = Path(name).suffix
    i = 1
    while True:
        candidate = dest_dir / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def _process(paths: list[str], op: Callable[[Path], str | None]) -> ExportResult:
    """Run `op` over each existing source path, stopping at the first OSError.

    `op` receives the resolved source Path and returns the destination path
    string (for copy/move) or None (for trash, which has no destination).
    """
    result = ExportResult()
    for p in paths:
        src = Path(p)
        if not src.exists():
            result.skipped_missing.append(p)
            continue
        try:
            dest_path = op(src)
        except OSError as exc:
            result.failed = p
            result.error = str(exc)
            break
        result.succeeded.append(p)
        if dest_path is not None:
            result.dest_paths[p] = dest_path
    return result


def copy_photos(paths: list[str], dest: str) -> ExportResult:
    """Copy each source path into `dest` (created if missing). Originals untouched."""
    dest_dir = Path(dest)
    dest_dir.mkdir(parents=True, exist_ok=True)

    def op(src: Path) -> str:
        target = _unique_dest(dest_dir, src.name)
        shutil.copy2(src, target)
        return str(target)

    return _process(paths, op)


def move_photos(paths: list[str], dest: str) -> ExportResult:
    """Move each source path into `dest` (created if missing)."""
    dest_dir = Path(dest)
    dest_dir.mkdir(parents=True, exist_ok=True)

    def op(src: Path) -> str:
        target = _unique_dest(dest_dir, src.name)
        shutil.move(str(src), str(target))
        return str(target)

    return _process(paths, op)


def trash_photos(
    paths: list[str], trash_fn: Callable[[str], None] | None = None
) -> ExportResult:
    """Send each source path to the OS Trash via `trash_fn`.

    `trash_fn` defaults to `send2trash.send2trash` and is injectable so tests
    never touch the real OS Trash.
    """
    fn = trash_fn if trash_fn is not None else send2trash

    def op(src: Path) -> None:
        fn(str(src))
        return None

    return _process(paths, op)
