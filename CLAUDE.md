# PhotoGuru — project context

A cross-platform (Mac/Windows) photo **culling** tool. Goal: bring back
*selection* — cull a year's thousands of shots down to a small curated set.
Full philosophy + spec: `plan/discuss.md` (moved out of the repo 2026-07-02
before publishing to GitHub). Roadmap + decisions: `plan/PLAN-photo-cull.md`.

## Status (2026-07-02)
**Phase 1 is feature-complete and settled** (built, approved, committed —
details live in the linked plans, don't revisit):
- Focus mode (keyboard fast-elimination) · grid mode incl. verdict badges
  (`plan/finished/PLAN-grid-mode.md`).
- Entry flow: landing screen, per-folder DBs, recents, native folder picker
  (`plan/finished/PLAN-entry-flow.md`). Deferred there: step 5
  relink-by-`file_hash` for moved folders, step 6 housekeeping.
- Export flow: Copy to… / Move to Folder… / Move to Trash
  (`plan/finished/PLAN-export-flow.md`) + toast feedback & topbar folder name
  (`plan/finished/PLAN-export-toast-and-library-path.md`). **Supersedes
  `plan/discuss.md`'s quarantine→purge design** (notes added there).

**Current state / next:**
- **Publish-prep done 2026-07-02, NOT yet pushed**: README rewritten +
  `README.zh-TW.md` (cross-linked), MIT LICENSE, `discuss.md` scrubbed from
  git history via filter-repo (all hashes changed; file lives privately at
  `plan/discuss.md`). No git remote yet; `gh` CLI not installed — user will
  create the GitHub repo (name: `photoguru`) or install gh, then push.
- **Next planned work: packaging** — `plan/PLAN-packaging.md` (written, not
  started). PyInstaller `.app`; only app-code change is a frozen-aware
  `static/` path in `src/app.py`; port + data dirs already shippable.
- **Still open in Phase 1:** focus-mode feel iteration. Known gap: no keyboard
  binding to set `undecided` (deliberate — touches shared keymap; deferred).
- **Phase 2 (not started):** auto-detection — blur (OpenCV Laplacian variance),
  burst duplicates (phash + timestamp), screenshots (EXIF/dimension heuristic);
  eyes-closed deferred (riskiest). Then Google Photos source.

## Run
- `uv run python main.py` — native window (pywebview), opens on the **landing
  screen** (project picker); no folder scanned at boot.
- `uv run python main.py --web [--port N]` — browser mode, no window (for testing).
- `uv run python main.py /path/to/photos` (or `PHOTOGURU_FOLDER`) — power-user
  shortcut: pre-opens that folder as the active library (still lands first).
- Tests: `uv run python -m pytest` (187 passing). Types: `uv run pyright` (clean).

## Project invariants (don't break these)
- **Culling never touches photo files.** Files move only via the explicit
  export actions (Copy to… / Move to Folder… / Move to Trash), which act on
  the current filter view and remove moved/trashed rows from the library.
  Copy leaves the library untouched. Never overwrite in a destination —
  collisions get Finder-style `(1)` suffixes. Export is NOT on the undo stack.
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
| `src/export.py` | copy/move/trash file ops — collision suffixing, missing-file skip, stop-on-error |
| `src/library.py` | `db_path_for_folder`, `RecentsStore`, `LibraryManager` — per-folder DBs, recents, runtime library switch |
| `src/app.py` | `create_app()` — FastAPI routes + static mount (`manager=` entry-flow mode / `store=` legacy) |
| `main.py` | LibraryManager → uvicorn thread → pywebview window (lands first) |
| `static/index.html` | landing screen (project picker) |
| `static/landing.js` | landing logic — fetch recents, render rows, open folder → `/grid.html` |
| `static/grid.html` | grid home page (contact sheet) |
| `static/grid.js` | grid logic — render, mouse-select, batch-judge, filter, skip, export actions |
| `static/focus.html` | focus-mode page (moved from index.html) |
| `static/app.js` | focus-mode logic (key bindings, cross-fade) |
| `static/style.css` | shared styles — topbar, focus, grid |

## Data locations (outside repo)
Per-folder DBs `~/.photoguru/libraries/<sha256-of-path>.db` · recents index
`~/.photoguru/recents.json` · thumbs `~/.photoguru/thumbs/` (shared, keyed by
file_hash) · config `~/.photoguru/config.json`
