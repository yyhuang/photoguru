"""Per-folder library paths and recents tracking for PhotoGuru."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from src.source import LocalFolderSource
from src.store import PhotoStore

DEFAULT_APP_DIR: Path = Path("~/.photoguru").expanduser()


def db_path_for_folder(folder: str | Path, app_dir: Path = DEFAULT_APP_DIR) -> Path:
    """Return the SQLite DB path for a photo folder.

    Maps a folder path to ``app_dir/libraries/<sha256-hexdigest>.db``.
    The path is normalized (resolved, case-folded on case-insensitive
    filesystems) so the same folder always maps to the same file.

    This is a pure function — it never creates directories or files.
    """
    norm = os.path.normcase(
        os.path.normpath(os.path.abspath(os.path.expanduser(str(folder))))
    )
    hexdigest = hashlib.sha256(norm.encode("utf-8")).hexdigest()
    return app_dir / "libraries" / f"{hexdigest}.db"


class RecentsStore:
    """Read/write the ``recents.json`` index of recently-opened photo libraries.

    JSON shape::

        {"recents": [{"path": "/abs/folder", "db": "<hexdigest>.db",
                      "last_opened": "2026-06-28T20:25:00"}]}

    The ``missing`` field is computed at read time and never persisted.
    """

    def __init__(self, path: str | Path) -> None:
        """``path`` is the recents.json file path."""
        self._path = Path(path)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _load_raw(self) -> list[dict[str, Any]]:
        """Return the raw list from disk, or [] on any error."""
        if not self._path.exists():
            return []
        try:
            data = json.loads(self._path.read_text())
            return list(data.get("recents", []))
        except (json.JSONDecodeError, OSError, TypeError, AttributeError):
            return []

    def _save(self, recents: list[dict[str, Any]]) -> None:
        """Persist the recents list to disk (creates parent dir if needed)."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps({"recents": recents}, indent=2))

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def upsert(self, path: str, db: str, last_opened: str | None = None) -> None:
        """Insert or update the entry for ``path``.

        If an entry with the same ``path`` already exists it is updated in
        place; otherwise a new entry is appended. Persists immediately.

        Args:
            path: Absolute folder path (the photo library root).
            db: Filename of the per-folder SQLite DB (e.g. ``"<hex>.db"``).
            last_opened: ISO-8601 timestamp string. Defaults to now (seconds
                precision) when ``None``.
        """
        if last_opened is None:
            last_opened = datetime.now().isoformat(timespec="seconds")

        recents = self._load_raw()
        for entry in recents:
            if entry.get("path") == path:
                entry["db"] = db
                entry["last_opened"] = last_opened
                self._save(recents)
                return

        recents.append({"path": path, "db": db, "last_opened": last_opened})
        self._save(recents)

    def entries(self) -> list[dict[str, Any]]:
        """Return all recents sorted by ``last_opened`` descending (most-recent first).

        Each dict contains ``path``, ``db``, ``last_opened``, and the
        computed key ``missing`` (``True`` when the folder no longer exists
        on disk). ``missing`` is never persisted to the JSON file.
        """
        recents = self._load_raw()
        result: list[dict[str, Any]] = []
        for entry in recents:
            row: dict[str, Any] = {
                "path": entry.get("path", ""),
                "db": entry.get("db", ""),
                "last_opened": entry.get("last_opened", ""),
                "missing": not os.path.isdir(entry.get("path", "")),
            }
            result.append(row)
        result.sort(key=lambda r: r["last_opened"], reverse=True)
        return result


class LibraryManager:
    """Holds the active photo library and switches between folders at runtime.

    PhotoGuru keeps **one SQLite file per folder** (see ``db_path_for_folder``),
    so switching libraries is just a matter of which DB the active store opens.
    The landing screen lists past folders via ``recents_with_progress`` and
    activates one with ``open``. Verdict persistence stays continuous and
    crash-safe — the store commits on every verdict; nothing is saved on quit.
    """

    def __init__(self, app_dir: str | Path, thumb_dir: str) -> None:
        self.app_dir = Path(app_dir)
        self.thumb_dir = thumb_dir
        self.recents = RecentsStore(self.app_dir / "recents.json")
        self._active: PhotoStore | None = None
        self._active_path: str | None = None

    @property
    def active_store(self) -> PhotoStore | None:
        """The currently-open library's store, or None when on the landing screen."""
        return self._active

    @property
    def active_path(self) -> str | None:
        """The currently-open library's folder path, or None when on the landing screen."""
        return self._active_path

    def open(self, folder: str) -> dict[str, Any]:
        """Activate ``folder`` as the live library: scan, ingest, record in recents.

        Resolves the folder to its per-folder DB, (re)scans it (idempotent
        upsert on path), makes it the active store, and upserts the recents
        entry. Raises FileNotFoundError when the folder does not exist.
        Returns ``{"path", "name", "db", "count"}``.
        """
        folder = os.path.abspath(os.path.expanduser(folder))
        if not os.path.isdir(folder):
            raise FileNotFoundError(folder)

        db_path = db_path_for_folder(folder, self.app_dir)
        db_path.parent.mkdir(parents=True, exist_ok=True)

        if self._active is not None:
            self._active.close()

        store = PhotoStore(str(db_path))
        count = 0
        for record in LocalFolderSource(folder).scan():
            store.upsert_photo(record)
            count += 1

        self._active = store
        self._active_path = folder
        self.recents.upsert(folder, db_path.name)
        return {
            "path": folder,
            "name": os.path.basename(folder.rstrip(os.sep)),
            "db": db_path.name,
            "count": count,
        }

    def recents_with_progress(self) -> list[dict[str, Any]]:
        """Recents (most-recent first) augmented with per-library cull progress.

        Each entry gains ``name`` (folder basename) and ``stats`` — the
        keep/delete/undecided/total counts from that library's DB, or None when
        the DB file is missing. ``missing`` (folder gone from disk) comes from
        the underlying recents entry.
        """
        out: list[dict[str, Any]] = []
        for entry in self.recents.entries():
            row = dict(entry)
            row["name"] = os.path.basename(str(entry["path"]).rstrip(os.sep))
            db_file = self.app_dir / "libraries" / str(entry["db"])
            if db_file.exists():
                store = PhotoStore(str(db_file))
                row["stats"] = store.get_stats()
                store.close()
            else:
                row["stats"] = None
            out.append(row)
        return out
