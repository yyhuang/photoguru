"""PhotoGuru entry point.

Usage:
    uv run python main.py                          # scan default folder, open pywebview window
    uv run python main.py /path/to/photos          # scan specified folder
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
from src.source import LocalFolderSource
from src.store import PhotoStore

DEFAULT_FOLDER = "/Users/yyhuang/Downloads/2024.07.01.SummerCamp0"
CONFIG_PATH = os.path.expanduser("~/.photoguru/config.json")
DB_PATH = os.path.expanduser("~/.photoguru/photoguru.db")
THUMB_DIR = os.path.expanduser("~/.photoguru/thumbs")
HOST = "127.0.0.1"


def find_free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


def ingest(folder: str, store: PhotoStore) -> int:
    """Scan folder and upsert photos into the store. Returns count."""
    source = LocalFolderSource(folder)
    count = 0
    for record in source.scan():
        store.upsert_photo(record)
        count += 1
    return count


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
        default=os.environ.get("PHOTOGURU_FOLDER", DEFAULT_FOLDER),
        help="Folder of photos to cull",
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

    folder = args.folder
    if not os.path.isdir(folder):
        print(f"Error: folder not found: {folder}", file=sys.stderr)
        sys.exit(1)

    # Ensure data dirs exist
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    os.makedirs(THUMB_DIR, exist_ok=True)

    # Set up store + ingest
    store = PhotoStore(DB_PATH)
    print(f"Scanning {folder} …", flush=True)
    count = ingest(folder, store)
    print(f"Ingested {count} photos into {DB_PATH}", flush=True)

    # Create FastAPI app
    app = create_app(store=store, thumb_dir=THUMB_DIR, config_path=CONFIG_PATH)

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
        webview.create_window(
            "PhotoGuru",
            url,
            width=1280,
            height=900,
            resizable=True,
        )
        webview.start()
    except ImportError:
        print("pywebview not available — open your browser at:", url)
        thread.join()


if __name__ == "__main__":
    main()
