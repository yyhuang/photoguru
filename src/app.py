"""FastAPI application factory.

Call create_app() to get a configured FastAPI instance.
In production, main.py creates the store, thumb dir, and config path,
then calls create_app() to get the ASGI app.
"""
from __future__ import annotations

import mimetypes
import os
from pathlib import Path
from typing import Callable, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from src.config import Config
from src.export import copy_photos, move_photos, trash_photos
from src.library import LibraryManager
from src.store import PhotoStore
from src.thumbnails import ThumbnailCache

STATIC_DIR = Path(__file__).parent.parent / "static"

VerdictLiteral = Literal["keep", "delete", "undecided"]


class VerdictRequest(BaseModel):
    verdict: VerdictLiteral

    @field_validator("verdict")
    @classmethod
    def validate_verdict(cls, v: str) -> str:
        if v not in ("keep", "delete", "undecided"):
            raise ValueError(f"Invalid verdict: {v!r}")
        return v


class BatchVerdictRequest(BaseModel):
    ids: list[int]
    verdict: VerdictLiteral


class OpenLibraryRequest(BaseModel):
    path: str


ActionLiteral = Literal["copy", "move", "trash"]


class ExportRequest(BaseModel):
    action: ActionLiteral
    verdict: VerdictLiteral
    dest: str | None = None


def create_app(
    *,
    thumb_dir: str,
    config_path: str,
    store: PhotoStore | None = None,
    manager: LibraryManager | None = None,
    trash_fn: Callable[[str], None] | None = None,
) -> FastAPI:
    """Build the FastAPI app.

    Two modes:
      * ``manager=`` — entry-flow mode: `/` is the landing screen, the active
        library is switched at runtime via ``/api/libraries/open``, and all
        photo routes operate on ``manager.active_store``.
      * ``store=`` — legacy single-library mode (used by older tests): the
        photo routes operate on the fixed ``store``.

    ``trash_fn`` overrides the function used by ``POST /api/export`` for
    ``action: "trash"`` (defaults to ``send2trash.send2trash`` inside
    ``src.export.trash_photos``). Tests inject a fake here so the real OS
    Trash is never touched.
    """
    app = FastAPI(title="PhotoGuru")
    thumb_cache = ThumbnailCache(thumb_dir)
    config = Config(config_path)

    def get_store() -> PhotoStore | None:
        if manager is not None:
            return manager.active_store
        return store

    def require_store() -> PhotoStore:
        s = get_store()
        if s is None:
            raise HTTPException(status_code=409, detail="No active library")
        return s

    # ------------------------------------------------------------------
    # Libraries (landing screen) — recents list + open/activate a folder
    # ------------------------------------------------------------------
    @app.get("/api/recents")
    def list_recents() -> list[dict]:  # type: ignore[type-arg]
        if manager is None:
            return []
        return manager.recents_with_progress()

    @app.post("/api/libraries/open")
    def open_library(body: OpenLibraryRequest) -> dict:  # type: ignore[type-arg]
        if manager is None:
            raise HTTPException(status_code=409, detail="Library switching not enabled")
        try:
            result = manager.open(body.path)
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail=f"Folder not found: {body.path}")
        return {"ok": True, **result}

    @app.get("/api/library")
    def active_library() -> dict:  # type: ignore[type-arg]
        """The active library's folder path (shown in the grid topbar).

        409 when no library is open — including legacy ``store=`` mode,
        which has no folder concept.
        """
        if manager is None or manager.active_path is None:
            raise HTTPException(status_code=409, detail="No active library")
        path = manager.active_path
        return {"path": path, "name": os.path.basename(path.rstrip(os.sep))}

    # ------------------------------------------------------------------
    # Photo list
    # ------------------------------------------------------------------
    @app.get("/api/photos")
    def list_photos() -> list[dict]:  # type: ignore[type-arg]
        return require_store().list_photos()

    # ------------------------------------------------------------------
    # Verdict (single photo)
    # ------------------------------------------------------------------
    @app.post("/api/photos/{photo_id}/verdict")
    def set_verdict(photo_id: int, body: VerdictRequest) -> dict:  # type: ignore[type-arg]
        store = require_store()
        photo = store.get_photo(photo_id)
        if photo is None:
            raise HTTPException(status_code=404, detail="Photo not found")
        store.set_verdict(photo_id, body.verdict)
        return {"ok": True, "photo_id": photo_id, "verdict": body.verdict}

    # ------------------------------------------------------------------
    # Batch verdict (multiple photos, one undo group)
    # ------------------------------------------------------------------
    @app.post("/api/photos/verdict")
    def set_verdicts(body: BatchVerdictRequest) -> dict:  # type: ignore[type-arg]
        try:
            require_store().set_verdicts(body.ids, body.verdict)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return {"ok": True, "ids": body.ids, "verdict": body.verdict}

    # ------------------------------------------------------------------
    # Undo
    # ------------------------------------------------------------------
    @app.post("/api/undo")
    def undo() -> dict:  # type: ignore[type-arg]
        result = require_store().undo()
        if result is None:
            raise HTTPException(status_code=404, detail="Undo stack empty")
        return result

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------
    @app.get("/api/stats")
    def stats() -> dict:  # type: ignore[type-arg]
        return require_store().get_stats()

    # ------------------------------------------------------------------
    # Export (copy / move / trash the current filter-view's photos)
    # ------------------------------------------------------------------
    @app.post("/api/export")
    def export_photos(body: ExportRequest) -> dict:  # type: ignore[type-arg]
        active_store = require_store()

        if body.action in ("copy", "move"):
            if not body.dest:
                raise HTTPException(
                    status_code=400, detail="dest is required for copy/move"
                )
            if not Path(body.dest).is_dir():
                raise HTTPException(
                    status_code=400,
                    detail=f"dest is not an existing directory: {body.dest}",
                )

        # Server-side set derivation — the request never carries photo ids.
        photos = [p for p in active_store.list_photos() if p["verdict"] == body.verdict]
        path_to_id = {p["path"]: p["id"] for p in photos}
        paths = list(path_to_id.keys())

        if body.action == "copy":
            assert body.dest is not None
            result = copy_photos(paths, body.dest)
        elif body.action == "move":
            assert body.dest is not None
            result = move_photos(paths, body.dest)
        else:
            kwargs = {"trash_fn": trash_fn} if trash_fn is not None else {}
            result = trash_photos(paths, **kwargs)  # type: ignore[arg-type]

        if body.action in ("move", "trash"):
            # Rows for files that moved/trashed OR were already missing on
            # disk are gone either way; files never attempted keep their row.
            removed_paths = result.succeeded + result.skipped_missing
            removed_ids = [path_to_id[p] for p in removed_paths]
            active_store.remove_photos(removed_ids)

        return {
            "ok": result.failed is None,
            "action": body.action,
            "verdict": body.verdict,
            "done": result.done,
            "skipped_missing": result.skipped_missing,
            "failed": result.failed,
            "error": result.error,
        }

    # ------------------------------------------------------------------
    # Config / keymap
    # ------------------------------------------------------------------
    @app.get("/api/config")
    def get_config() -> dict:  # type: ignore[type-arg]
        return {"keymap": config.get_keymap()}

    # ------------------------------------------------------------------
    # Thumbnails + full images
    # ------------------------------------------------------------------
    @app.get("/api/photos/{photo_id}/thumb")
    def get_thumb(photo_id: int) -> FileResponse:
        photo = require_store().get_photo(photo_id)
        if photo is None:
            raise HTTPException(status_code=404, detail="Photo not found")
        src = Path(photo["path"])
        if not src.exists():
            raise HTTPException(status_code=404, detail="File not found on disk")
        thumb = thumb_cache.get_or_create(src, photo["file_hash"])
        return FileResponse(str(thumb), media_type="image/jpeg")

    @app.get("/api/photos/{photo_id}/full")
    def get_full(photo_id: int) -> FileResponse:
        photo = require_store().get_photo(photo_id)
        if photo is None:
            raise HTTPException(status_code=404, detail="Photo not found")
        src = Path(photo["path"])
        if not src.exists():
            raise HTTPException(status_code=404, detail="File not found on disk")
        mime, _ = mimetypes.guess_type(str(src))
        return FileResponse(str(src), media_type=mime or "image/jpeg")

    # ------------------------------------------------------------------
    # Serve static frontend — mount last so API routes take priority
    # ------------------------------------------------------------------
    if STATIC_DIR.exists():
        app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")

    return app
