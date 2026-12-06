"""
autobiz CLI — same local brain as the desktop app.

    uv run autobiz dashboard
    uv run autobiz scrape
    uv run autobiz score --source data_pa_wide.json
    uv run autobiz memory
    uv run autobiz open-data
    uv run autobiz config-path
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import config as cfg
from memory_store import memory_summary, open_data_dir


def cmd_dashboard(args: argparse.Namespace) -> int:
    env = os.environ.copy()
    if args.no_browser:
        env["AUTOBIZ_NO_BROWSER"] = "1"
    if args.port:
        env["PORT"] = str(args.port)
    return subprocess.call([sys.executable, str(cfg.PROJECT_DIR / "app.py")], env=env, cwd=cfg.PROJECT_DIR)


def cmd_desktop(args: argparse.Namespace) -> int:
    from desktop_app import main as desktop_main

    argv: list[str] = []
    if args.port:
        argv.extend(["--port", str(args.port)])
    if args.browser:
        argv.append("--browser")
    desktop_main(argv)
    return 0


def cmd_scrape(_args: argparse.Namespace) -> int:
    app_cfg = cfg.load_config()
    from run_jobs import build_scrape_command

    cmd = build_scrape_command(app_cfg)
    return subprocess.call(cmd, cwd=cfg.PROJECT_DIR)


def cmd_score(args: argparse.Namespace) -> int:
    app_cfg = cfg.load_config()
    from run_jobs import build_score_command

    source = args.source or "data_pa_wide.json"
    cmd = build_score_command(app_cfg, source)
    return subprocess.call(cmd, cwd=cfg.PROJECT_DIR)


def cmd_memory(_args: argparse.Namespace) -> int:
    print(json.dumps(memory_summary(), indent=2))
    return 0


def cmd_open_data(_args: argparse.Namespace) -> int:
    path = open_data_dir()
    print(path)
    if sys.platform == "darwin":
        subprocess.call(["open", str(path)])
    elif sys.platform.startswith("win"):
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        subprocess.call(["xdg-open", str(path)])
    return 0


def cmd_config_path(_args: argparse.Namespace) -> int:
    print(cfg.CONFIG_PATH)
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="autobiz", description="AutoBiz local CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_dash = sub.add_parser("dashboard", help="Start the local web dashboard")
    p_dash.add_argument("--port", type=int, default=0)
    p_dash.add_argument("--no-browser", action="store_true")
    p_dash.set_defaults(func=cmd_dashboard)

    p_desk = sub.add_parser("desktop", help="Open the native desktop window")
    p_desk.add_argument("--port", type=int, default=0)
    p_desk.add_argument("--browser", action="store_true")
    p_desk.set_defaults(func=cmd_desktop)

    p_scrape = sub.add_parser("scrape", help="Run a scrape job in the foreground")
    p_scrape.set_defaults(func=cmd_scrape)

    p_score = sub.add_parser("score", help="Score a dataset in the foreground")
    p_score.add_argument("--source", default="data_pa_wide.json")
    p_score.set_defaults(func=cmd_score)

    p_mem = sub.add_parser("memory", help="Print persistent memory / run summary JSON")
    p_mem.set_defaults(func=cmd_memory)

    p_data = sub.add_parser("open-data", help="Open the local runs/data folder")
    p_data.set_defaults(func=cmd_open_data)

    p_cfg = sub.add_parser("config-path", help="Print path to config.json")
    p_cfg.set_defaults(func=cmd_config_path)

    args = parser.parse_args(argv)
    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()
