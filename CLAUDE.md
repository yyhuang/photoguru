# PhotoGuru — project context

A cross-platform (Mac/Windows) photo **culling** tool. Goal: bring back
*selection* — cull a year's thousands of shots down to a small curated set.
Full philosophy + spec: `discuss.md`. Roadmap + decisions: `plan/PLAN-photo-cull.md`.

## Status (2026-07-02)
- **Entry-flow MERGED to `main` 2026-07-02**; legacy DB `~/.photoguru/photoguru.db`
  deleted (superseded by per-folder DBs). Next up: **build the export flow**
  (`plan/PLAN-export-flow.md`) — steps 1–4 are a good Sonnet-subagent fit,
  step 5 (frontend feel) inline.
- **Phase 1 focus-mode: BUILT & committed.** Keyboard-driven fast-elimination UI.
- **Grid mode steps 1–9 BUILT (all of grid mode complete).** Routing changed by
  entry flow: `GET /` → landing screen; `GET /grid.html` → grid home (contact
  sheet + verdict badges); `GET /focus.html` → focus mode (still fully
  functional). Done: batch verdict (one undo group), grid render, mouse selection
  (click/shift/⌘/drag), keyboard batch-judging, filter chips, session-only skip
  dot, **grid↔focus navigation** (dblclick tile → `/focus.html?photo=<id>`;
  `‹ Grid` back-arrow + Esc return to grid; grid scrolls to first undecided on
  launch), **size/density slider** (range input in toolbar, CSS `--tile-min` var,
  persisted via `localStorage`), **verdict badge redesign (step 9)**. 128 tests
  green, pyright clean.
- **Step 9 verdict badges: BUILT 2026-06-28 (CSS-only).** Color tints replaced by
  filled corner badges — keep = `✓` in green `#22c55e` circle (photo stays full
  color); delete = `✕` in red `#ef4444` circle + the thumb recedes
  (`grayscale(0.8)` + `opacity 0.55`, reject treatment "A"). Both `::after` badges
  share one geometry block (20px, bottom-right); both `::before` tint overlays
  removed. Verdict color can no longer blend into warm photos; pile reads
  "keepers in color vs trash gone gray" at a glance. Tests: `TestVerdictBadges`.
- **Entry flow steps 1–4 BUILT 2026-06-28.** See `plan/finished/PLAN-entry-flow.md`.
  Replaces the hardcoded `DEFAULT_FOLDER` boot with a landing screen (`GET /`,
  always shown first) listing recent folders as culling projects with progress.
  **One SQLite file per folder** at `~/.photoguru/libraries/<sha256-of-path>.db`
  (no `photos` schema change), persistence stays continuous/crash-safe (NOT
  save-on-quit), `recents.json` drives the project list. New: `src/library.py`
  (`db_path_for_folder`, `RecentsStore`, `LibraryManager` — runtime library
  switch; `manager.active_store`), `create_app(manager=…)` mode with `/api/recents`
  + `/api/libraries/open` (photo routes 409 until a library is opened),
  `static/landing.js` + landing `index.html`, grid moved to `static/grid.html`.
  `main.py` always lands first; an optional CLI folder arg pre-opens as a
  power-user shortcut. **Native folder picker BUILT** — pywebview `js_api` bridge
  (`Api.pick_folder` → `create_file_dialog(FileDialog.FOLDER)`) exposed as
  `window.pywebview.api`; `landing.js` uses it when present, falls back to the
  text-input path in browser/`--web` mode. **Not built (deferred):** step 5
  relink-by-`file_hash` for moved folders, step 6 housekeeping.
- **Export flow DESIGNED 2026-07-02 (not built) — see `plan/PLAN-export-flow.md`.**
  What happens after labeling: per-verdict action buttons next to the filter
  chips — `keep` view → **Copy to…**; `delete` view → **Move to Folder…** +
  **Move to Trash** (`send2trash`); undecided/all/skip → no buttons. Buttons
  act on the whole filter view (server re-derives the set by verdict);
  moved/trashed rows leave the library (model 1). **Supersedes the
  quarantine→purge design in `discuss.md`** — the delete verdict + OS Trash
  are the two recovery layers; no app-managed quarantine folder. This will be
  the first phase that touches photo files (explicit actions only; culling
  itself still never touches files).
- **Still open in Phase 1:** general focus-mode feel iteration. Known gap: no
  keyboard binding to set `undecided` (keymap has none; not invented — touches
  shared focus keymap; deferred). Grid mode is otherwise feature-complete.
- **Phase 2 (not started):** auto-detection — blur (OpenCV Laplacian variance),
  burst duplicates (phash + timestamp), screenshots (EXIF/dimension heuristic).
  Eyes-closed deferred (riskiest). Then quarantine→purge, Google Photos source.

## Run
- `uv run python main.py` — native window (pywebview), opens on the **landing
  screen** (project picker); no folder scanned at boot.
- `uv run python main.py --web [--port N]` — browser mode, no window (for testing).
- `uv run python main.py /path/to/photos` (or `PHOTOGURU_FOLDER`) — power-user
  shortcut: pre-opens that folder as the active library (still lands first).
- Tests: `uv run python -m pytest` (128 passing). Types: `uv run pyright` (clean).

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
| `src/library.py` | `db_path_for_folder`, `RecentsStore`, `LibraryManager` — per-folder DBs, recents, runtime library switch |
| `src/app.py` | `create_app()` — FastAPI routes + static mount (`manager=` entry-flow mode / `store=` legacy) |
| `main.py` | LibraryManager → uvicorn thread → pywebview window (lands first) |
| `static/index.html` | landing screen (project picker) |
| `static/landing.js` | landing logic — fetch recents, render rows, open folder → `/grid.html` |
| `static/grid.html` | grid home page (contact sheet) |
| `static/grid.js` | grid logic — render, mouse-select, batch-judge, filter, skip |
| `static/focus.html` | focus-mode page (moved from index.html) |
| `static/app.js` | focus-mode logic (key bindings, cross-fade) |
| `static/style.css` | shared styles — topbar, focus, grid |

## Data locations (outside repo)
Per-folder DBs `~/.photoguru/libraries/<sha256-of-path>.db` · recents index
`~/.photoguru/recents.json` · thumbs `~/.photoguru/thumbs/` (shared, keyed by
file_hash) · config `~/.photoguru/config.json`
