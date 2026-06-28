# PhotoGuru — project context

A cross-platform (Mac/Windows) photo **culling** tool. Goal: bring back
*selection* — cull a year's thousands of shots down to a small curated set.
Full philosophy + spec: `discuss.md`. Roadmap + decisions: `plan/PLAN-photo-cull.md`.

## Status (2026-06-28)
- **Phase 1 focus-mode: BUILT & committed.** Keyboard-driven fast-elimination UI.
- **Grid mode steps 1–9 BUILT (all of grid mode complete).** `GET /` → grid home
  (contact sheet + verdict badges); `GET /focus.html` → focus mode (still fully
  functional). Done: batch verdict (one undo group), grid render, mouse selection
  (click/shift/⌘/drag), keyboard batch-judging, filter chips, session-only skip
  dot, **grid↔focus navigation** (dblclick tile → `/focus.html?photo=<id>`;
  `‹ Grid` back-arrow + Esc return to grid; grid scrolls to first undecided on
  launch), **size/density slider** (range input in toolbar, CSS `--tile-min` var,
  persisted via `localStorage`), **verdict badge redesign (step 9)**. 89 tests
  green, pyright clean.
- **Step 9 verdict badges: BUILT 2026-06-28 (CSS-only).** Color tints replaced by
  filled corner badges — keep = `✓` in green `#22c55e` circle (photo stays full
  color); delete = `✕` in red `#ef4444` circle + the thumb recedes
  (`grayscale(0.8)` + `opacity 0.55`, reject treatment "A"). Both `::after` badges
  share one geometry block (20px, bottom-right); both `::before` tint overlays
  removed. Verdict color can no longer blend into warm photos; pile reads
  "keepers in color vs trash gone gray" at a glance. Tests: `TestVerdictBadges`.
- **Still open in Phase 1:** general focus-mode feel iteration. Known gap: no
  keyboard binding to set `undecided` (keymap has none; not invented — touches
  shared focus keymap; deferred). Grid mode is otherwise feature-complete.
- **Phase 2 (not started):** auto-detection — blur (OpenCV Laplacian variance),
  burst duplicates (phash + timestamp), screenshots (EXIF/dimension heuristic).
  Eyes-closed deferred (riskiest). Then quarantine→purge, Google Photos source.

## Run
- `uv run python main.py` — native window (pywebview), scans the default folder
  `/Users/yyhuang/Downloads/2024.07.01.SummerCamp0` (268 JPGs, dev set).
- `uv run python main.py --web [--port N]` — browser mode, no window (for testing).
- Override scan folder via CLI arg / env var.
- Tests: `uv run python -m pytest` (89 passing). Types: `uv run pyright` (clean).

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
| `static/index.html` | grid home page (contact sheet) |
| `static/grid.js` | grid logic — render, mouse-select, batch-judge, filter, skip |
| `static/focus.html` | focus-mode page (moved from index.html) |
| `static/app.js` | focus-mode logic (key bindings, cross-fade) |
| `static/style.css` | shared styles — topbar, focus, grid |

## Data locations (outside repo)
DB `~/.photoguru/photoguru.db` · thumbs `~/.photoguru/thumbs/` · config `~/.photoguru/config.json`
