"""Entry-flow tests (steps 3-4): LibraryManager, recents/open API, landing routing.

Written BEFORE implementation (Red phase). The pure helpers (db_path_for_folder,
RecentsStore) live in tests/test_library.py; this file covers the runtime
library-switch orchestration, the FastAPI routes that drive the landing screen,
and the routing change that makes `/` the landing page and `/grid.html` the grid.
"""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.library import LibraryManager, db_path_for_folder


# ----------------------------------------------------------------------------
# LibraryManager — runtime active-library switching (step 4)
# ----------------------------------------------------------------------------
class TestLibraryManager:
    def _manager(self, tmp_path: Path) -> LibraryManager:
        app_dir = tmp_path / "appdir"
        thumb_dir = tmp_path / "thumbs"
        return LibraryManager(app_dir=app_dir, thumb_dir=str(thumb_dir))

    def test_no_active_store_before_open(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        assert mgr.active_store is None

    def test_open_ingests_and_sets_active(self, photo_dir: Path, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        result = mgr.open(str(photo_dir))
        assert result["count"] == 4  # 3 jpg + 1 png, notes.txt ignored
        assert mgr.active_store is not None
        assert len(mgr.active_store.list_photos()) == 4

    def test_open_creates_db_at_hashed_path(self, photo_dir: Path, tmp_path: Path) -> None:
        app_dir = tmp_path / "appdir"
        mgr = LibraryManager(app_dir=app_dir, thumb_dir=str(tmp_path / "thumbs"))
        mgr.open(str(photo_dir))
        expected = db_path_for_folder(str(photo_dir), app_dir)
        assert expected.exists()

    def test_open_records_in_recents(self, photo_dir: Path, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.open(str(photo_dir))
        entries = mgr.recents.entries()
        assert len(entries) == 1
        assert entries[0]["path"] == str(photo_dir.resolve()) or entries[0]["path"].endswith(photo_dir.name)

    def test_recents_with_progress_includes_stats(self, photo_dir: Path, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        mgr.open(str(photo_dir))
        progress = mgr.recents_with_progress()
        assert len(progress) == 1
        assert progress[0]["stats"]["total"] == 4

    def test_open_missing_folder_raises(self, tmp_path: Path) -> None:
        mgr = self._manager(tmp_path)
        with pytest.raises(FileNotFoundError):
            mgr.open(str(tmp_path / "does-not-exist"))

    def test_open_switches_active_library(self, photo_dir: Path, tmp_path: Path) -> None:
        # A second, distinct folder with its own photo
        other = tmp_path / "other"
        other.mkdir()
        from tests.conftest import make_jpeg
        make_jpeg(other / "solo.jpg")
        mgr = self._manager(tmp_path)
        mgr.open(str(photo_dir))
        assert mgr.active_store is not None
        assert len(mgr.active_store.list_photos()) == 4
        mgr.open(str(other))
        assert mgr.active_store is not None
        assert len(mgr.active_store.list_photos()) == 1


# ----------------------------------------------------------------------------
# API routes with a manager (step 4)
# ----------------------------------------------------------------------------
@pytest.fixture
def manager_client(tmp_path: Path) -> TestClient:
    app_dir = tmp_path / "appdir"
    thumb_dir = tmp_path / "thumbs"
    config_path = tmp_path / "config.json"
    mgr = LibraryManager(app_dir=app_dir, thumb_dir=str(thumb_dir))
    app = create_app(manager=mgr, thumb_dir=str(thumb_dir), config_path=str(config_path))
    return TestClient(app)


class TestRecentsAPI:
    def test_recents_empty_initially(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/api/recents")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_recents_after_open(self, manager_client: TestClient, photo_dir: Path) -> None:
        manager_client.post("/api/libraries/open", json={"path": str(photo_dir)})
        data = manager_client.get("/api/recents").json()
        assert len(data) == 1
        assert data[0]["stats"]["total"] == 4


class TestOpenLibraryAPI:
    def test_photos_409_before_open(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/api/photos")
        assert resp.status_code == 409

    def test_open_then_photos(self, manager_client: TestClient, photo_dir: Path) -> None:
        resp = manager_client.post("/api/libraries/open", json={"path": str(photo_dir)})
        assert resp.status_code == 200
        assert resp.json()["ok"] is True
        photos = manager_client.get("/api/photos").json()
        assert len(photos) == 4

    def test_open_missing_folder_404(self, manager_client: TestClient, tmp_path: Path) -> None:
        resp = manager_client.post(
            "/api/libraries/open", json={"path": str(tmp_path / "nope")}
        )
        assert resp.status_code == 404


# ----------------------------------------------------------------------------
# Routing change: `/` is the landing page; grid moves to `/grid.html` (step 3)
# ----------------------------------------------------------------------------
class TestLandingPage:
    def test_root_is_landing(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert 'id="recents-list"' in resp.text

    def test_root_has_open_folder_control(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/")
        assert 'id="folder-path"' in resp.text
        assert 'id="open-folder-btn"' in resp.text

    def test_landing_js_served(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/landing.js")
        assert resp.status_code == 200

    def test_landing_js_fetches_recents(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/landing.js")
        assert "/api/recents" in resp.text

    def test_landing_js_opens_library(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/landing.js")
        assert "/api/libraries/open" in resp.text

    def test_landing_js_redirects_to_grid(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/landing.js")
        assert "/grid.html" in resp.text

    def test_landing_js_uses_native_folder_picker(self, manager_client: TestClient) -> None:
        """When running in the pywebview window, the Open button calls the
        native folder dialog exposed on the JS bridge."""
        resp = manager_client.get("/landing.js")
        assert "pywebview" in resp.text
        assert "pick_folder" in resp.text

    def test_landing_js_falls_back_to_text_input(self, manager_client: TestClient) -> None:
        """In browser/--web mode there is no bridge, so the typed path is used."""
        resp = manager_client.get("/landing.js")
        assert "folder-path" in resp.text


class TestGridMoved:
    def test_grid_html_served(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/grid.html")
        assert resp.status_code == 200
        assert 'id="grid"' in resp.text
        assert 'id="topbar"' in resp.text


# ----------------------------------------------------------------------------
# GET /api/library — the active library's folder path (for the grid topbar)
# ----------------------------------------------------------------------------
class TestLibraryEndpoint:
    def test_library_409_before_open(self, manager_client: TestClient) -> None:
        resp = manager_client.get("/api/library")
        assert resp.status_code == 409

    def test_library_after_open_returns_path_and_name(
        self, manager_client: TestClient, photo_dir: Path
    ) -> None:
        manager_client.post("/api/libraries/open", json={"path": str(photo_dir)})
        resp = manager_client.get("/api/library")
        assert resp.status_code == 200
        data = resp.json()
        assert data["path"] == str(photo_dir)
        assert data["name"] == photo_dir.name

    def test_library_tracks_switch(
        self, manager_client: TestClient, photo_dir: Path, tmp_path: Path
    ) -> None:
        other = tmp_path / "other-folder"
        other.mkdir()
        manager_client.post("/api/libraries/open", json={"path": str(photo_dir)})
        manager_client.post("/api/libraries/open", json={"path": str(other)})
        data = manager_client.get("/api/library").json()
        assert data["path"] == str(other)
        assert data["name"] == "other-folder"
