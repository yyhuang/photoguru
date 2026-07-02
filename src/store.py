"""SQLite photo store — photos table + verdict CRUD + undo stack."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from src.source import PhotoRecord

VERDICTS = {"keep", "delete", "undecided"}


def _dict_row(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    return {col[0]: row[i] for i, col in enumerate(cursor.description)}


class PhotoStore:
    def __init__(self, db_path: str) -> None:
        self._path = db_path
        # Each entry is a GROUP: list[{photo_id, prev_verdict}]
        self._undo_stack: list[list[dict[str, Any]]] = []
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS photos (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                source          TEXT NOT NULL,
                path            TEXT NOT NULL UNIQUE,
                file_hash       TEXT,
                taken_at        TEXT,
                width           INTEGER,
                height          INTEGER,
                is_screenshot   INTEGER DEFAULT 0,
                blur_score      REAL,
                burst_group_id  TEXT,
                is_burst_best   INTEGER,
                verdict         TEXT NOT NULL DEFAULT 'undecided',
                quarantined_at  TEXT
            )
        """)
        self._conn.commit()

    def upsert_photo(self, record: PhotoRecord) -> None:
        """Insert or update a photo record (idempotent on path)."""
        self._conn.execute("""
            INSERT INTO photos (source, path, file_hash, taken_at, width, height,
                                is_screenshot, blur_score, burst_group_id, is_burst_best, verdict)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'undecided')
            ON CONFLICT(path) DO UPDATE SET
                source = excluded.source,
                file_hash = excluded.file_hash,
                taken_at = excluded.taken_at,
                width = excluded.width,
                height = excluded.height
        """, (
            record.source,
            str(record.path),
            record.file_hash,
            record.taken_at,
            record.width,
            record.height,
            record.is_screenshot,
            record.blur_score,
            record.burst_group_id,
            record.is_burst_best,
        ))
        self._conn.commit()

    def list_photos(self) -> list[dict[str, Any]]:
        """Return all photos ordered by filename (the natural shoot sequence).

        Filenames encode the order (e.g. day1_001, day1_002, …, day2_001), and
        taken_at is unreliable when EXIF is missing (it falls back to file
        mtime), so the basename is the primary sort key. Separator-agnostic so
        it behaves the same for paths captured on macOS or Windows.
        """
        rows = [dict(row) for row in self._conn.execute("SELECT * FROM photos")]
        rows.sort(key=lambda r: str(r["path"]).replace("\\", "/").rsplit("/", 1)[-1].lower())
        return rows

    def get_photo(self, photo_id: int) -> dict[str, Any] | None:
        cur = self._conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,))
        row = cur.fetchone()
        return dict(row) if row else None

    def set_verdict(self, photo_id: int, verdict: str) -> None:
        if verdict not in VERDICTS:
            raise ValueError(f"Invalid verdict: {verdict!r}")
        # Save current state for undo as a group of one
        current = self.get_photo(photo_id)
        if current is None:
            raise KeyError(f"Photo {photo_id} not found")
        self._undo_stack.append([{
            "photo_id": photo_id,
            "prev_verdict": current["verdict"],
        }])
        self._conn.execute(
            "UPDATE photos SET verdict = ? WHERE id = ?", (verdict, photo_id)
        )
        self._conn.commit()

    def set_verdicts(self, photo_ids: list[int], verdict: str) -> None:
        """Apply a verdict to multiple photos atomically; one undo group.

        Raises ValueError for invalid verdict; KeyError if any id is missing.
        State is only mutated after all ids are validated.
        """
        if verdict not in VERDICTS:
            raise ValueError(f"Invalid verdict: {verdict!r}")
        # Validate all ids and capture prior verdicts BEFORE mutating anything
        group: list[dict[str, Any]] = []
        for photo_id in photo_ids:
            current = self.get_photo(photo_id)
            if current is None:
                raise KeyError(f"Photo {photo_id} not found")
            group.append({"photo_id": photo_id, "prev_verdict": current["verdict"]})
        # All valid — apply and push one group entry
        for entry in group:
            self._conn.execute(
                "UPDATE photos SET verdict = ? WHERE id = ?", (verdict, entry["photo_id"])
            )
        self._conn.commit()
        self._undo_stack.append(group)

    def undo(self) -> dict[str, Any] | None:
        """Pop the undo stack and revert the previous group.

        Returns {"changes": [{photo_id, verdict}, ...]} for the restored group,
        or None when the stack is empty. Entries whose photo was since removed
        (e.g. by an export move/trash) are skipped — no-op, never resurrected.
        """
        if not self._undo_stack:
            return None
        group = self._undo_stack.pop()
        changes: list[dict[str, Any]] = []
        for entry in group:
            photo_id = entry["photo_id"]
            prev = entry["prev_verdict"]
            if self.get_photo(photo_id) is None:
                continue
            self._conn.execute(
                "UPDATE photos SET verdict = ? WHERE id = ?", (prev, photo_id)
            )
            changes.append({"photo_id": photo_id, "verdict": prev})
        self._conn.commit()
        return {"changes": changes}

    def remove_photos(self, photo_ids: list[int]) -> None:
        """Delete rows for the given photo ids. Unknown ids and an empty list
        are silent no-ops.

        Used by the export flow: moved/trashed photos leave the library.
        """
        if not photo_ids:
            return
        placeholders = ",".join("?" * len(photo_ids))
        self._conn.execute(
            f"DELETE FROM photos WHERE id IN ({placeholders})", photo_ids
        )
        self._conn.commit()

    def get_stats(self) -> dict[str, int]:
        cur = self._conn.execute("""
            SELECT
                SUM(CASE WHEN verdict = 'keep'      THEN 1 ELSE 0 END) AS keep,
                SUM(CASE WHEN verdict = 'delete'    THEN 1 ELSE 0 END) AS del,
                SUM(CASE WHEN verdict = 'undecided' THEN 1 ELSE 0 END) AS undecided,
                COUNT(*) AS total
            FROM photos
        """)
        row = cur.fetchone()
        return {
            "keep": row[0] or 0,
            "delete": row[1] or 0,
            "undecided": row[2] or 0,
            "total": row[3] or 0,
        }

    def close(self) -> None:
        self._conn.close()
