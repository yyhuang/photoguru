"""FastAPI application factory.

Call create_app() to get a configured FastAPI instance.
In production, main.py creates the store, thumb dir, and config path,
then calls create_app() to get the ASGI app.
"""
from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

from src.config import Config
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


def create_app(
    store: PhotoStore,
    thumb_dir: str,
    config_path: str,
) -> FastAPI:
    app = FastAPI(title="PhotoGuru")
    thumb_cache = ThumbnailCache(thumb_dir)
    config = Config(config_path)

    # ------------------------------------------------------------------
    # Photo list
    # ------------------------------------------------------------------
    @app.get("/api/photos")
    def list_photos() -> list[dict]:  # type: ignore[type-arg]
        return store.list_photos()

    # ------------------------------------------------------------------
    # Verdict (single photo)
    # ------------------------------------------------------------------
    @app.post("/api/photos/{photo_id}/verdict")
    def set_verdict(photo_id: int, body: VerdictRequest) -> dict:  # type: ignore[type-arg]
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
            store.set_verdicts(body.ids, body.verdict)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        return {"ok": True, "ids": body.ids, "verdict": body.verdict}

    # ------------------------------------------------------------------
    # Undo
    # ------------------------------------------------------------------
    @app.post("/api/undo")
    def undo() -> dict:  # type: ignore[type-arg]
        result = store.undo()
        if result is None:
            raise HTTPException(status_code=404, detail="Undo stack empty")
        return result

    # ------------------------------------------------------------------
    # Stats
    # ------------------------------------------------------------------
    @app.get("/api/stats")
    def stats() -> dict:  # type: ignore[type-arg]
        return store.get_stats()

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
        photo = store.get_photo(photo_id)
        if photo is None:
            raise HTTPException(status_code=404, detail="Photo not found")
        src = Path(photo["path"])
        if not src.exists():
            raise HTTPException(status_code=404, detail="File not found on disk")
        thumb = thumb_cache.get_or_create(src, photo["file_hash"])
        return FileResponse(str(thumb), media_type="image/jpeg")

    @app.get("/api/photos/{photo_id}/full")
    def get_full(photo_id: int) -> FileResponse:
        photo = store.get_photo(photo_id)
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
