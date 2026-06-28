"""PhotoGuru entry point.

The app always opens on the **landing screen** (the project picker) — no folder
is scanned at boot. Pick or open a folder there to start culling.

Usage:
    uv run python main.py                          # landing screen, pywebview window
    uv run python main.py /path/to/photos          # pre-open that folder (power-user shortcut)
    uv run python main.py --web                    # web mode: print URL, skip pywebview
    PHOTOGURU_FOLDER=/path/to/photos uv run python main.py
"""
from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time

import uvicorn

from src.app import create_app
from src.library import LibraryManager

APP_DIR = os.path.expanduser("~/.photoguru")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
THUMB_DIR = os.path.join(APP_DIR, "thumbs")
HOST = "127.0.0.1"


def find_free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def wait_for_server(host: str, port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError(f"Server did not start within {timeout}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="PhotoGuru photo culling tool")
    parser.add_argument(
        "folder",
        nargs="?",
        default=os.environ.get("PHOTOGURU_FOLDER"),
        help="Optional: pre-open this folder as the active library (skips picking it on the landing screen)",
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Print the URL and run as a web server only (no pywebview window)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=0,
        help="Port to bind (default: auto-assign)",
    )
    args = parser.parse_args()

    # Ensure data dirs exist
    os.makedirs(APP_DIR, exist_ok=True)
    os.makedirs(THUMB_DIR, exist_ok=True)

    # The manager owns the active library; the app always lands on the project
    # picker first. Per-folder DBs live under ~/.photoguru/libraries/.
    manager = LibraryManager(app_dir=APP_DIR, thumb_dir=THUMB_DIR)

    # Power-user shortcut: a folder passed on the CLI is pre-opened (scanned,
    # added to recents, made active) so it's ready to enter from the landing list.
    if args.folder:
        if not os.path.isdir(args.folder):
            print(f"Error: folder not found: {args.folder}", file=sys.stderr)
            sys.exit(1)
        print(f"Scanning {args.folder} …", flush=True)
        result = manager.open(args.folder)
        print(f"Pre-opened {result['count']} photos from {result['path']}", flush=True)

    # Create FastAPI app (manager mode: `/` is the landing screen)
    app = create_app(manager=manager, thumb_dir=THUMB_DIR, config_path=CONFIG_PATH)

    port = args.port if args.port else find_free_port()
    url = f"http://{HOST}:{port}"

    if args.web:
        print(f"PhotoGuru running at: {url}")
        uvicorn.run(app, host=HOST, port=port, log_level="warning")
        return

    # Start uvicorn in a background thread, then open pywebview
    server_config = uvicorn.Config(app, host=HOST, port=port, log_level="warning")
    server = uvicorn.Server(server_config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    wait_for_server(HOST, port)
    print(f"PhotoGuru running at: {url}", flush=True)

    try:
        import webview  # type: ignore[import-untyped]

        class Api:
            """JS bridge exposed to the landing page as ``window.pywebview.api``."""

            window: "webview.Window | None" = None

            def pick_folder(self) -> str | None:
                """Open the native folder dialog; return the chosen path or None."""
                if self.window is None:
                    return None
                result = self.window.create_file_dialog(webview.FileDialog.FOLDER)
                if not result:
                    return None
                # create_file_dialog returns a sequence even for a single folder.
                return result[0]

        api = Api()
        api.window = webview.create_window(
            "PhotoGuru",
            url,
            width=1280,
            height=900,
            resizable=True,
            js_api=api,
        )
        webview.start()
    except ImportError:
        print("pywebview not available — open your browser at:", url)
        thread.join()


if __name__ == "__main__":
    main()
