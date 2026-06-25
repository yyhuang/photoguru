"""TDD tests for src/app.py (FastAPI) — written BEFORE implementation (Red phase)."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.app import create_app
from src.store import PhotoStore
from src.source import LocalFolderSource


@pytest.fixture
def app_client(photo_dir: Path, tmp_path: Path) -> TestClient:
    """Create a TestClient with a fresh store seeded with test photos."""
    db_path = tmp_path / "test.db"
    thumb_dir = tmp_path / "thumbs"
    config_path = tmp_path / "config.json"
    store = PhotoStore(str(db_path))
    source = LocalFolderSource(str(photo_dir))
    for r in source.scan():
        store.upsert_photo(r)
    app = create_app(store=store, thumb_dir=str(thumb_dir), config_path=str(config_path))
    return TestClient(app)


class TestPhotoListEndpoint:
    def test_list_photos_returns_200(self, app_client: TestClient) -> None:
        resp = app_client.get("/api/photos")
        assert resp.status_code == 200

    def test_list_photos_returns_all_photos(self, app_client: TestClient) -> None:
        resp = app_client.get("/api/photos")
        data = resp.json()
        assert len(data) == 4

    def test_photo_has_required_fields(self, app_client: TestClient) -> None:
        resp = app_client.get("/api/photos")
        photos = resp.json()
        p = photos[0]
        assert "id" in p
        assert "path" in p
        assert "verdict" in p


class TestVerdictEndpoint:
    def test_set_verdict_keep(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        resp = app_client.post(f"/api/photos/{pid}/verdict", json={"verdict": "keep"})
        assert resp.status_code == 200
        # Verify via list
        updated = app_client.get("/api/photos").json()
        match = next(p for p in updated if p["id"] == pid)
        assert match["verdict"] == "keep"

    def test_set_verdict_delete(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[1]["id"]
        resp = app_client.post(f"/api/photos/{pid}/verdict", json={"verdict": "delete"})
        assert resp.status_code == 200

    def test_invalid_verdict_returns_422(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        resp = app_client.post(f"/api/photos/{pid}/verdict", json={"verdict": "bogus"})
        assert resp.status_code == 422

    def test_nonexistent_photo_returns_404(self, app_client: TestClient) -> None:
        resp = app_client.post("/api/photos/99999/verdict", json={"verdict": "keep"})
        assert resp.status_code == 404


class TestUndoEndpoint:
    def test_undo_reverts_verdict(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        app_client.post(f"/api/photos/{pid}/verdict", json={"verdict": "keep"})
        resp = app_client.post("/api/undo")
        assert resp.status_code == 200
        data = resp.json()
        # New shape: {"changes": [{photo_id, verdict}]}
        assert "changes" in data
        assert len(data["changes"]) == 1
        assert data["changes"][0]["photo_id"] == pid
        # After undo, verdict should be undecided
        updated = app_client.get("/api/photos").json()
        match = next(p for p in updated if p["id"] == pid)
        assert match["verdict"] == "undecided"

    def test_undo_empty_stack_returns_404(self, app_client: TestClient) -> None:
        resp = app_client.post("/api/undo")
        assert resp.status_code == 404


class TestBatchVerdictEndpoint:
    def test_batch_verdict_sets_all_photos(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        id1 = photos[0]["id"]
        id2 = photos[1]["id"]
        resp = app_client.post("/api/photos/verdict", json={"ids": [id1, id2], "verdict": "delete"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["ok"] is True
        assert set(data["ids"]) == {id1, id2}
        assert data["verdict"] == "delete"
        # Verify via list
        updated = app_client.get("/api/photos").json()
        for p in updated:
            if p["id"] in (id1, id2):
                assert p["verdict"] == "delete"

    def test_batch_verdict_invalid_verdict_returns_422(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        resp = app_client.post("/api/photos/verdict", json={"ids": [pid], "verdict": "bogus"})
        assert resp.status_code == 422

    def test_batch_verdict_nonexistent_id_returns_404(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        resp = app_client.post("/api/photos/verdict", json={"ids": [pid, 99999], "verdict": "keep"})
        assert resp.status_code == 404

    def test_batch_undo_reverts_all_photos(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        id1 = photos[0]["id"]
        id2 = photos[1]["id"]
        app_client.post("/api/photos/verdict", json={"ids": [id1, id2], "verdict": "delete"})
        resp = app_client.post("/api/undo")
        assert resp.status_code == 200
        data = resp.json()
        assert "changes" in data
        assert len(data["changes"]) == 2
        reverted_ids = {c["photo_id"] for c in data["changes"]}
        assert reverted_ids == {id1, id2}
        # Verify both are undecided again
        updated = app_client.get("/api/photos").json()
        for p in updated:
            if p["id"] in (id1, id2):
                assert p["verdict"] == "undecided"


class TestStatsEndpoint:
    def test_stats_reflects_verdicts(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        app_client.post(f"/api/photos/{photos[0]['id']}/verdict", json={"verdict": "keep"})
        app_client.post(f"/api/photos/{photos[1]['id']}/verdict", json={"verdict": "delete"})
        resp = app_client.get("/api/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["keep"] == 1
        assert data["delete"] == 1
        assert data["undecided"] == 2
        assert data["total"] == 4


class TestConfigEndpoint:
    def test_config_returns_keymap(self, app_client: TestClient) -> None:
        resp = app_client.get("/api/config")
        assert resp.status_code == 200
        data = resp.json()
        assert "keymap" in data
        km = data["keymap"]
        assert "keep" in km
        assert "delete" in km
        assert "skip" in km


class TestThumbnailEndpoint:
    def test_thumb_returns_image(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        resp = app_client.get(f"/api/photos/{pid}/thumb")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("image/")

    def test_full_returns_image(self, app_client: TestClient) -> None:
        photos = app_client.get("/api/photos").json()
        pid = photos[0]["id"]
        resp = app_client.get(f"/api/photos/{pid}/full")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("image/")
