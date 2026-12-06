"""
AutoBiz desktop shell — native window around the local Flask dashboard.

Preferred: Tauri shell in desktop/ (architecture B).
Fallback: pywebview with a native menu bar.

    uv sync --extra desktop
    uv run autobiz desktop
    # or
    cd desktop && npm install && npm run tauri dev
"""

from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser

# Ensure project root imports work when frozen or run as a script.
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.setdefault("AUTOBIZ_NO_BROWSER", "1")


def _free_port(preferred: int = 7860) -> int:
    for port in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


def _wait(url: str, timeout: float = 20.0) -> bool:
    import urllib.request

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=0.5) as resp:
                if resp.status < 500:
                    return True
        except Exception:
            time.sleep(0.15)
    return False


def _start_flask(port: int) -> None:
    from app import app

    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True)


def _open_data_folder() -> None:
    from memory_store import open_data_dir

    path = open_data_dir()
    if sys.platform == "darwin":
        os.system(f'open "{path}"')
    elif sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        os.system(f'xdg-open "{path}"')


def _build_menu(window, base: str):
    try:
        from webview.menu import Menu, MenuAction, MenuSeparator
    except Exception:
        return None

    def go(path: str):
        def _inner():
            window.load_url(f"{base}{path}")

        return _inner

    return [
        Menu(
            "File",
            [
                MenuAction("Dashboard", go("/dashboard")),
                MenuAction("Settings", go("/settings")),
                MenuAction("Memory", go("/memory")),
                MenuSeparator(),
                MenuAction("Open Data Folder", _open_data_folder),
                MenuAction("Quit", window.destroy),
            ],
        )
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="AutoBiz desktop app")
    parser.add_argument("--port", type=int, default=0, help="Dashboard port (0 = auto)")
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Open the system browser instead of a native window",
    )
    args = parser.parse_args(argv)
    port = args.port or _free_port(7860)
    base = f"http://127.0.0.1:{port}"
    url = f"{base}/"

    thread = threading.Thread(target=_start_flask, args=(port,), daemon=True)
    thread.start()
    if not _wait(f"{base}/status"):
        print("AutoBiz dashboard failed to start", file=sys.stderr)
        raise SystemExit(1)

    print(f"AutoBiz desktop → {url}")
    print("Bring your own API keys in Settings. Runs stay on this machine.")
    print("Prefer the Tauri shell? cd desktop && npm install && npm run tauri dev")

    if args.browser:
        webbrowser.open(url)
        thread.join()
        return

    try:
        import webview
    except ImportError:
        print(
            "pywebview is not installed. Run: uv sync --extra desktop\n"
            "Falling back to your default browser.",
            file=sys.stderr,
        )
        webbrowser.open(url)
        thread.join()
        return

    window = webview.create_window(
        "AutoBiz",
        url,
        width=1280,
        height=860,
        min_size=(900, 600),
    )
    menu = _build_menu(window, base)
    if menu is not None:
        webview.start(menu=menu)
    else:
        webview.start()


if __name__ == "__main__":
    main()
