This project is developed with AI assistance.

# PhotoGuru

A fast, keyboard-driven photo culling tool. Point it at a folder of photos,
then mark each one KEEP or DELETE with arrow keys — one big photo at a time,
game-like rhythm, fully undoable. **Phase 1: verdicts only — no files are ever
moved or deleted.**

## Quick Start

```bash
# Scan default folder and open the native desktop window
uv run python main.py

# Point at a different folder
uv run python main.py /path/to/your/photos

# Run as a web server only (open http://… in your browser — useful for testing)
uv run python main.py --web

# Or use an environment variable
PHOTOGURU_FOLDER=/path/to/photos uv run python main.py
```

## Keyboard Controls (default)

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

- **Database**: `~/.photoguru/photoguru.db` (SQLite)
- **Thumbnail cache**: `~/.photoguru/thumbs/` (keyed by file hash, never stale)
- **Config**: `~/.photoguru/config.json`

Verdicts are stored in the DB only — **no files are ever moved or deleted**.

## Running Tests

```bash
uv run python -m pytest
```

## Type Checking

```bash
uv run pyright src/ main.py
```
