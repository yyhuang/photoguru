# PhotoGuru — project context

A cross-platform (Mac/Windows) photo **culling** tool. Goal: bring back
*selection* — cull a year's thousands of shots down to a small curated set.
Full philosophy + spec: `discuss.md`. Roadmap + decisions: `plan/PLAN-photo-cull.md`.

## Status (2026-06-25)
- **Phase 1 focus-mode: BUILT & committed.** Keyboard-driven fast-elimination UI.
- **Still open in Phase 1:** grid mode (range/Shift + drag multiselect, to-delete tray).
- **Phase 2 (not started):** auto-detection — blur (OpenCV Laplacian variance),
  burst duplicates (phash + timestamp), screenshots (EXIF/dimension heuristic).
  Eyes-closed deferred (riskiest). Then quarantine→purge, Google Photos source.

## Run
- `uv run python main.py` — native window (pywebview), scans the default folder
  `/Users/yyhuang/Downloads/2024.07.01.SummerCamp0` (268 JPGs, dev set).
- `uv run python main.py --web [--port N]` — browser mode, no window (for testing).
- Override scan folder via CLI arg / env var.
- Tests: `uv run python -m pytest` (43 passing). Types: `uv run pyright` (clean).

## Project invariants (don't break these)
- **Files on disk are NEVER touched in current phases.** Verdicts live only in
  SQLite. Actual file moves wait for the Phase-3 quarantine→purge flow
  (quarantine = reversible move; purge = `send2trash` to OS Trash).
- **Verdict model:** `keep` / `delete` are the only persisted marks; everything
  else is `undecided`. "Skip" is a **session-only visual badge**, never persisted.
- **Photo order = filename** (true shoot sequence); `taken_at` is unreliable
  (EXIF often missing → falls back to file mtime). See `store.list_photos`.
- **Position counter and progress bar both track stream position** (always agree);
  the "reviewed" count + Keep/Delete tally are the separate "decided" info.
- On launch, **resume at the first undecided photo**.
- Keymap is configurable at `~/.photoguru/config.json` (frontend reads `/api/config`;
  nothing hardcoded). Bind servers to `127.0.0.1` only.

## Stack
pywebview (native window) + FastAPI (uvicorn thread) + plain HTML/CSS/JS
(no Node/build step in the prototype — migrate to Svelte when the virtualized
grid arrives). `uv`-managed, pytest, Pyright. TDD is mandatory.

## Code map
| File | Purpose |
|------|---------|
| `src/source.py` | `LocalFolderSource` + `PhotoRecord` — scan, dims, hash, EXIF taken_at |
| `src/store.py` | `PhotoStore` — SQLite CRUD, verdicts, undo stack, filename-ordered list |
| `src/thumbnails.py` | lazy thumbnail gen, cached by file_hash |
| `src/config.py` | load/save keymap config |
| `src/app.py` | `create_app()` — FastAPI routes + static mount |
| `main.py` | ingest → uvicorn thread → pywebview window |
| `static/{index.html,style.css,app.js}` | focus-mode UI |

## Data locations (outside repo)
DB `~/.photoguru/photoguru.db` · thumbs `~/.photoguru/thumbs/` · config `~/.photoguru/config.json`
