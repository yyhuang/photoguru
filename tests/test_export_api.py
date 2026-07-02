"""TDD tests for POST /api/export (src/app.py) — written BEFORE implementation
(Red phase).

Covers validation, 409-before-library-open, server-side set derivation by
verdict, and the copy/move/trash wiring (file ops + row removal). Trash tests
inject a fake trash_fn via create_app(trash_fn=...) so the real OS Trash is
never touched.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.library import LibraryManager


@pytest.fixture
def manager_no_library(tmp_path: Path) -> LibraryManager:
    app_dir = tmp_path / "appdir"
    thumb_dir = tmp_path / "thumbs"
    return LibraryManager(app_dir=app_dir, thumb_dir=str(thumb_dir))


@pytest.fixture
def no_library_client(manager_no_library: LibraryManager, tmp_path: Path) -> TestClient:
    app = create_app(
        manager=manager_no_library,
        thumb_dir=str(tmp_path / "thumbs"),
        config_path=str(tmp_path / "config.json"),
    )
    return TestClient(app)


class _ExportClient(TestClient):
    trashed: list[str]


@pytest.fixture
def export_client(photo_dir: Path, tmp_path: Path) -> _ExportClient:
    """A manager-mode client with photo_dir already opened as the active
    library, and an injected fake trash_fn that records calls instead of
    touching the real OS Trash."""
    app_dir = tmp_path / "appdir"
    thumb_dir = tmp_path / "thumbs"
    config_path = tmp_path / "config.json"
    mgr = LibraryManager(app_dir=app_dir, thumb_dir=str(thumb_dir))
    mgr.open(str(photo_dir))

    trashed: list[str] = []

    def fake_trash(path: str) -> None:
        trashed.append(path)

    app = create_app(
        manager=mgr,
        thumb_dir=str(thumb_dir),
        config_path=str(config_path),
        trash_fn=fake_trash,
    )
    client = _ExportClient(app)
    client.trashed = trashed
    return client


class TestExportValidation:
    def test_409_before_library_open(self, no_library_client: TestClient, tmp_path: Path) -> None:
        resp = no_library_client.post(
            "/api/export",
            json={"action": "copy", "verdict": "keep", "dest": str(tmp_path)},
        )
        assert resp.status_code == 409

    def test_invalid_action_rejected(self, export_client: _ExportClient, tmp_path: Path) -> None:
        resp = export_client.post(
            "/api/export",
            json={"action": "delete-forever", "verdict": "keep", "dest": str(tmp_path)},
        )
        assert resp.status_code == 422

    def test_invalid_verdict_rejected(self, export_client: _ExportClient, tmp_path: Path) -> None:
        resp = export_client.post(
            "/api/export",
            json={"action": "copy", "verdict": "maybe", "dest": str(tmp_path)},
        )
        assert resp.status_code == 422

    def test_copy_requires_dest(self, export_client: _ExportClient) -> None:
        resp = export_client.post("/api/export", json={"action": "copy", "verdict": "keep"})
        assert resp.status_code == 400

    def test_move_requires_dest(self, export_client: _ExportClient) -> None:
        resp = export_client.post("/api/export", json={"action": "move", "verdict": "delete"})
        assert resp.status_code == 400

    def test_dest_must_be_existing_directory(self, export_client: _ExportClient, tmp_path: Path) -> None:
        resp = export_client.post(
            "/api/export",
            json={"action": "copy", "verdict": "keep", "dest": str(tmp_path / "nope")},
        )
        assert resp.status_code == 400

    def test_trash_does_not_require_dest(self, export_client: _ExportClient) -> None:
        resp = export_client.post("/api/export", json={"action": "trash", "verdict": "delete"})
        assert resp.status_code == 200

    def test_undecided_verdict_is_valid_combination(self, export_client: _ExportClient, tmp_path: Path) -> None:
        """Plan: any action x verdict combination is valid at the API level;
        the UI restricts, not the API."""
        dest = tmp_path / "out"
        dest.mkdir()
        resp = export_client.post(
            "/api/export",
            json={"action": "copy", "verdict": "undecided", "dest": str(dest)},
        )
        assert resp.status_code == 200


class TestExportCopy:
    def test_copy_keeps_copies_files_and_leaves_db_untouched(
        self, export_client: _ExportClient, photo_dir: Path, tmp_path: Path
    ) -> None:
        photos = export_client.get("/api/photos").json()
        keep_ids = [p["id"] for p in photos[:2]]
        export_client.post("/api/photos/verdict", json={"ids": keep_ids, "verdict": "keep"})

        dest = tmp_path / "out"
        dest.mkdir()
        resp = export_client.post(
            "/api/export", json={"action": "copy", "verdict": "keep", "dest": str(dest)}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["done"] == 2

        copied_names = {p.name for p in dest.iterdir()}
        assert len(copied_names) == 2

        # DB untouched — all 4 photos still present
        remaining = export_client.get("/api/photos").json()
        assert len(remaining) == 4

    def test_copy_derives_set_server_side_ignoring_request_ids(
        self, export_client: _ExportClient, tmp_path: Path
    ) -> None:
        """The request never carries photo ids — even if a client tried to
        sneak extra fields in, the server only exports what currently has
        the given verdict."""
        photos = export_client.get("/api/photos").json()
        export_client.post(
            "/api/photos/verdict", json={"ids": [photos[0]["id"]], "verdict": "keep"}
        )
        dest = tmp_path / "out"
        dest.mkdir()
        resp = export_client.post(
            "/api/export", json={"action": "copy", "verdict": "keep", "dest": str(dest)}
        )
        assert resp.json()["done"] == 1


class TestExportMove:
    def test_move_deletes_moves_files_and_removes_rows(
        self, export_client: _ExportClient, tmp_path: Path
    ) -> None:
        photos = export_client.get("/api/photos").json()
        delete_ids = [p["id"] for p in photos[:2]]
        export_client.post("/api/photos/verdict", json={"ids": delete_ids, "verdict": "delete"})

        dest = tmp_path / "out"
        dest.mkdir()
        resp = export_client.post(
            "/api/export", json={"action": "move", "verdict": "delete", "dest": str(dest)}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is True
        assert body["done"] == 2
        assert len(list(dest.iterdir())) == 2

        remaining = export_client.get("/api/photos").json()
        assert len(remaining) == 2
        remaining_ids = {p["id"] for p in remaining}
        assert not remaining_ids & set(delete_ids)


class TestExportTrash:
    def test_trash_calls_injected_fn_and_removes_rows(self, export_client: _ExportClient) -> None:
        photos = export_client.get("/api/photos").json()
        delete_ids = [p["id"] for p in photos[:2]]
        export_client.post("/api/photos/verdict", json={"ids": delete_ids, "verdict": "delete"})

        resp = export_client.post("/api/export", json={"action": "trash", "verdict": "delete"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["done"] == 2
        assert len(export_client.trashed) == 2

        remaining = export_client.get("/api/photos").json()
        assert len(remaining) == 2


class TestExportPartialFailure:
    def test_partial_failure_keeps_disk_and_db_in_sync(
        self, export_client: _ExportClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        photos = export_client.get("/api/photos").json()
        delete_ids = [p["id"] for p in photos[:3]]
        export_client.post("/api/photos/verdict", json={"ids": delete_ids, "verdict": "delete"})

        calls = {"n": 0}
        real_move = __import__("shutil").move

        def flaky_move(src: str, dst: str) -> None:
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("disk full")
            real_move(src, dst)

        monkeypatch.setattr("src.export.shutil.move", flaky_move)

        dest = tmp_path / "out"
        dest.mkdir()
        resp = export_client.post(
            "/api/export", json={"action": "move", "verdict": "delete", "dest": str(dest)}
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert body["done"] == 1
        assert body["failed"] is not None
        assert body["error"] == "disk full"

        # DB and disk agree: exactly 1 file moved, 1 row removed (4 - 1 = 3 remain)
        remaining = export_client.get("/api/photos").json()
        assert len(remaining) == 3
        assert len(list(dest.iterdir())) == 1


class TestExportNotOnUndoStack:
    def test_export_move_is_not_undoable(self, export_client: _ExportClient, tmp_path: Path) -> None:
        photos = export_client.get("/api/photos").json()
        delete_ids = [p["id"] for p in photos[:1]]
        export_client.post("/api/photos/verdict", json={"ids": delete_ids, "verdict": "delete"})

        dest = tmp_path / "out"
        dest.mkdir()
        export_client.post(
            "/api/export", json={"action": "move", "verdict": "delete", "dest": str(dest)}
        )

        # The undo stack still only has the verdict-set entry, not an export
        # entry. Undo should revert the *verdict* set (a no-op on the removed
        # row) and must not resurrect the moved photo or crash.
        resp = export_client.post("/api/undo")
        assert resp.status_code == 200
        remaining = export_client.get("/api/photos").json()
        assert len(remaining) == 3
