This project is developed with AI assistance.

English | [繁體中文](README.zh-TW.md)

# PhotoGuru

A fast, keyboard-driven photo **culling** tool for the photos you already
have. Point it at a folder of thousands of shots, cull them down to a small
curated set, then export the keepers — or clear out the rejects.

- **Landing screen** — your folders as culling projects, with progress.
- **Grid mode** — contact sheet with verdict badges. Select with
  click / shift / ⌘ / drag, judge whole batches with one keystroke, filter by
  verdict.
- **Focus mode** — one big photo at a time, arrow-key rhythm, fully undoable.
  Double-click any grid tile to dive in; `Esc` returns to the grid.
- **Export** — from the *keep* view: **Copy to…** a folder; from the *delete*
  view: **Move to Folder…** or **Move to Trash** (with confirmation).

## The one rule

**Culling never touches your photo files.** Verdicts live in PhotoGuru's own
database. Files move only when you explicitly use the export actions — and
even then, nothing in a destination folder is ever overwritten (name
collisions get Finder-style `(1)` suffixes). Copy leaves your originals
untouched; Move to Trash uses the system trash, so it's recoverable there.

## Install & Run

Requires [uv](https://docs.astral.sh/uv/) (it manages Python and all
dependencies for you):

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # macOS/Linux
```

Then:

```bash
git clone <this-repo> && cd photoguru

# Open the app (native desktop window, starts on the project picker)
uv run python main.py

# Optional: pre-open a folder directly
uv run python main.py /path/to/your/photos

# Web mode: run as a local server only, open the printed URL in a browser
uv run python main.py --web
```

Developed and tested on macOS. Windows should work in principle (pywebview
uses WebView2) but is currently untested.

## Keyboard Controls (default)

In focus mode — and in grid mode they apply to the current selection:

| Key           | Action                      |
|---------------|-----------------------------|
| `→` (Right)   | KEEP + advance              |
| `←` (Left)    | DELETE + advance            |
| `↓` / `Space` | Skip (leave undecided) + advance |
| `↑`           | Go back (no verdict change) |
| `z` / `Cmd+Z` | Undo last verdict           |

## Keymap Config

The keymap lives at `~/.photoguru/config.json`. Edit it and restart the app.
The frontend reads `/api/config` on boot and binds keys dynamically.

Example custom config:

```json
{
  "keymap": {
    "keep":   ["k", "ArrowRight"],
    "delete": ["d", "ArrowLeft"],
    "skip":   ["s", "ArrowDown", " "],
    "prev":   ["ArrowUp"],
    "undo":   ["z"]
  }
}
```

Key names follow the browser `KeyboardEvent.key` values:
`ArrowRight`, `ArrowLeft`, `ArrowDown`, `ArrowUp`, `" "` (Space), or single
characters like `"k"`.

## Data

Everything lives under `~/.photoguru/`; your photo folders are read, never
written to (see The one rule above).

- **Libraries**: one SQLite file per photo folder, in `~/.photoguru/libraries/`
- **Recent projects**: `~/.photoguru/recents.json`
- **Thumbnail cache**: `~/.photoguru/thumbs/` (keyed by file hash, never stale)
- **Config**: `~/.photoguru/config.json`

## Development

```bash
uv run python -m pytest    # tests
uv run pyright             # type checking
```

## License

MIT — see [LICENSE](LICENSE).
