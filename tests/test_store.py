"""TDD tests for src/store.py — written BEFORE implementation (Red phase)."""
from pathlib import Path

import pytest

from src.store import PhotoStore
from src.source import LocalFolderSource, PhotoRecord


class TestPhotoStore:
    def test_insert_and_list(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        for r in records:
            store.upsert_photo(r)
        photos = store.list_photos()
        assert len(photos) == 4

    def test_list_photos_ordered_by_filename(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        # Insert out of filename order; taken_at is deliberately the INVERSE of
        # filename order, to prove filename (not taken_at) is the primary sort.
        recs = [
            PhotoRecord(source="local", path=Path("/photos/day2_001.jpg"),
                        file_hash="c", taken_at="2025-01-01T00:00:01", width=10, height=10),
            PhotoRecord(source="local", path=Path("/photos/day1_001.jpg"),
                        file_hash="a", taken_at="2025-01-01T00:00:09", width=10, height=10),
            PhotoRecord(source="local", path=Path("/photos/day1_002.jpg"),
                        file_hash="b", taken_at="2025-01-01T00:00:05", width=10, height=10),
        ]
        for r in recs:
            store.upsert_photo(r)
        names = [Path(p["path"]).name for p in store.list_photos()]
        assert names == ["day1_001.jpg", "day1_002.jpg", "day2_001.jpg"]

    def test_upsert_is_idempotent(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        records = list(source.scan())
        for r in records:
            store.upsert_photo(r)
        # Re-insert same records
        for r in records:
            store.upsert_photo(r)
        photos = store.list_photos()
        assert len(photos) == 4  # no duplicates

    def test_default_verdict_is_undecided(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        for p in photos:
            assert p["verdict"] == "undecided"

    def test_set_verdict_keep(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        photo_id = photos[0]["id"]
        store.set_verdict(photo_id, "keep")
        updated = store.get_photo(photo_id)
        assert updated is not None
        assert updated["verdict"] == "keep"

    def test_set_verdict_delete(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        photo_id = photos[1]["id"]
        store.set_verdict(photo_id, "delete")
        updated = store.get_photo(photo_id)
        assert updated is not None
        assert updated["verdict"] == "delete"

    def test_undo_single_step(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        photo_id = photos[0]["id"]
        # Set verdict
        store.set_verdict(photo_id, "keep")
        assert (ph := store.get_photo(photo_id)) is not None and ph["verdict"] == "keep"
        # Undo should revert to undecided — new shape: {"changes": [{photo_id, verdict}]}
        result = store.undo()
        assert result is not None
        assert "changes" in result
        assert len(result["changes"]) == 1
        change = result["changes"][0]
        assert change["photo_id"] == photo_id
        assert change["verdict"] == "undecided"
        assert (ph := store.get_photo(photo_id)) is not None and ph["verdict"] == "undecided"

    def test_undo_multi_step(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        p1 = photos[0]["id"]
        p2 = photos[1]["id"]
        store.set_verdict(p1, "keep")
        store.set_verdict(p2, "delete")
        store.set_verdict(p1, "delete")  # change mind

        # Undo most recent: p1 should go back to "keep"
        r1 = store.undo()
        assert r1 is not None
        assert len(r1["changes"]) == 1
        assert r1["changes"][0]["photo_id"] == p1
        assert (ph := store.get_photo(p1)) is not None and ph["verdict"] == "keep"

        # Undo again: p2 should go back to "undecided"
        r2 = store.undo()
        assert r2 is not None
        assert len(r2["changes"]) == 1
        assert r2["changes"][0]["photo_id"] == p2
        assert (ph := store.get_photo(p2)) is not None and ph["verdict"] == "undecided"

        # Undo again: p1 back to "undecided"
        r3 = store.undo()
        assert r3 is not None
        assert len(r3["changes"]) == 1
        assert r3["changes"][0]["photo_id"] == p1
        assert (ph := store.get_photo(p1)) is not None and ph["verdict"] == "undecided"

    def test_set_verdicts_batch_apply(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        id1 = photos[0]["id"]
        id2 = photos[1]["id"]
        store.set_verdicts([id1, id2], "delete")
        assert store.get_photo(id1)["verdict"] == "delete"  # type: ignore[index]
        assert store.get_photo(id2)["verdict"] == "delete"  # type: ignore[index]

    def test_set_verdicts_batch_undo_reverts_group(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        id1 = photos[0]["id"]
        id2 = photos[1]["id"]
        store.set_verdicts([id1, id2], "delete")
        result = store.undo()
        assert result is not None
        assert "changes" in result
        assert len(result["changes"]) == 2
        # Both should be reverted to undecided
        assert store.get_photo(id1)["verdict"] == "undecided"  # type: ignore[index]
        assert store.get_photo(id2)["verdict"] == "undecided"  # type: ignore[index]

    def test_set_verdicts_mixed_prior_verdicts_restored(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        id1 = photos[0]["id"]
        id2 = photos[1]["id"]
        # Give them different prior verdicts
        store.set_verdict(id1, "keep")
        store.set_verdict(id2, "undecided")  # stays undecided (explicit)
        # Discard those undo entries and set batch
        store._undo_stack.clear()
        store.set_verdicts([id1, id2], "delete")
        result = store.undo()
        assert result is not None
        changes = {c["photo_id"]: c["verdict"] for c in result["changes"]}
        assert changes[id1] == "keep"
        assert changes[id2] == "undecided"
        assert store.get_photo(id1)["verdict"] == "keep"  # type: ignore[index]
        assert store.get_photo(id2)["verdict"] == "undecided"  # type: ignore[index]

    def test_set_verdicts_missing_id_raises_key_error(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        id1 = photos[0]["id"]
        with pytest.raises(KeyError):
            store.set_verdicts([id1, 99999], "delete")
        # State must be unchanged (id1 still undecided)
        assert store.get_photo(id1)["verdict"] == "undecided"  # type: ignore[index]

    def test_undo_empty_stack_returns_none(self, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        assert store.undo() is None

    def test_stats(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        store.set_verdict(photos[0]["id"], "keep")
        store.set_verdict(photos[1]["id"], "keep")
        store.set_verdict(photos[2]["id"], "delete")
        stats = store.get_stats()
        assert stats["keep"] == 2
        assert stats["delete"] == 1
        assert stats["undecided"] == 1
        assert stats["total"] == 4

    def test_photo_has_expected_fields(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        p = photos[0]
        assert "id" in p
        assert "path" in p
        assert "verdict" in p
        assert "file_hash" in p
        assert "width" in p
        assert "height" in p

    def test_remove_photos_deletes_rows(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        id1, id2 = photos[0]["id"], photos[1]["id"]

        store.remove_photos([id1, id2])

        remaining_ids = {p["id"] for p in store.list_photos()}
        assert id1 not in remaining_ids
        assert id2 not in remaining_ids
        assert len(remaining_ids) == 2

    def test_remove_photos_reflected_in_stats(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        store.set_verdict(photos[0]["id"], "keep")

        store.remove_photos([photos[0]["id"]])

        stats = store.get_stats()
        assert stats["total"] == 3
        assert stats["keep"] == 0

    def test_remove_photos_empty_list_is_noop(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        before = len(store.list_photos())
        store.remove_photos([])
        assert len(store.list_photos()) == before

    def test_remove_photos_unknown_id_is_noop(self, photo_dir: Path, tmp_path: Path) -> None:
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        before = len(store.list_photos())
        store.remove_photos([999999])
        assert len(store.list_photos()) == before

    def test_undo_no_ops_safely_when_photo_removed(self, photo_dir: Path, tmp_path: Path) -> None:
        """Set a verdict, remove the photo, then undo — must not crash, and
        must not resurrect the removed row."""
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        photo_id = photos[0]["id"]

        store.set_verdict(photo_id, "keep")
        store.remove_photos([photo_id])

        result = store.undo()  # must not raise
        assert result is not None
        # The removed photo's change is skipped — no-op, not resurrected
        assert store.get_photo(photo_id) is None
        assert all(c["photo_id"] != photo_id for c in result["changes"])

    def test_undo_group_no_ops_only_for_removed_member(self, photo_dir: Path, tmp_path: Path) -> None:
        """A batch undo group where one photo was removed after the verdict:
        the surviving photo still reverts correctly; the removed one is
        skipped without crashing."""
        db_path = tmp_path / "test.db"
        store = PhotoStore(str(db_path))
        source = LocalFolderSource(str(photo_dir))
        for r in source.scan():
            store.upsert_photo(r)
        photos = store.list_photos()
        id1, id2 = photos[0]["id"], photos[1]["id"]

        store.set_verdicts([id1, id2], "keep")
        store.remove_photos([id1])

        result = store.undo()
        assert result is not None
        changes = {c["photo_id"]: c["verdict"] for c in result["changes"]}
        assert id1 not in changes
        assert changes[id2] == "undecided"
        assert store.get_photo(id2) is not None and store.get_photo(id2)["verdict"] == "undecided"  # type: ignore[index]
