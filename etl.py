"""
etl.py — Data source management and aggregation.

Handles listing, combining, and cleaning raw data files into
raw_source.json — the canonical input for scoring runs.
"""

from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path

from dedupe import dedupe_listings
from listing_utils import enrich_listing_for_philly
from proximity import assign_proximity_ranks

PROJECT_DIR = Path(__file__).parent
UPLOAD_DIR = PROJECT_DIR / "data_uploads"
RAW_SOURCE = PROJECT_DIR / "raw_source.json"
SCRAPES_DIR = PROJECT_DIR / "scrapes"
CUSTOM_DIR = PROJECT_DIR / "custom_data"
CUSTOM_DIR.mkdir(exist_ok=True)

DATA_EXTENSIONS = {".csv", ".json"}

# Files that are outputs or config — never shown as combinable sources
EXCLUDED_NAMES = {
    "raw_source.json",
    "config.json",
    "package.json",
    "package-lock.json",
}


def _row_count(path: Path) -> int:
    try:
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text())
            return len(data) if isinstance(data, list) else 0
        with path.open(newline="", encoding="utf-8") as f:
            return sum(1 for _ in csv.DictReader(f))
    except Exception:
        return 0


def _file_info(path: Path, id_: str, source_dir: str = "project") -> dict:
    stat = path.stat()
    return {
        "id": id_,
        "name": path.name,
        "size_kb": round(stat.st_size / 1024, 1),
        "rows": _row_count(path),
        "modified": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
        "source_dir": source_dir,
    }


def list_data_files(project_dir: Path = PROJECT_DIR) -> list[dict]:
    """Return all combinable data files from project root, scrapes/, custom_data/, and uploads/."""
    files = []

    # scrapes/ — versioned scrape outputs, newest first
    scrapes_dir = project_dir / "scrapes"
    if scrapes_dir.exists():
        for path in sorted(
            (p for p in scrapes_dir.iterdir() if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        ):
            if path.suffix.lower() not in DATA_EXTENSIONS:
                continue
            id_ = path.relative_to(project_dir).as_posix()
            files.append(_file_info(path, id_, source_dir="scrapes"))

    # custom_data/ — user-supplied files
    custom_dir = project_dir / "custom_data"
    custom_dir.mkdir(exist_ok=True)
    for path in sorted(custom_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not path.is_file() or path.suffix.lower() not in DATA_EXTENSIONS:
            continue
        id_ = path.relative_to(project_dir).as_posix()
        files.append(_file_info(path, id_, source_dir="custom"))

    # Project root: data_*.csv / data_*.json
    for path in sorted(project_dir.glob("data_*.*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in DATA_EXTENSIONS:
            continue
        if path.name in EXCLUDED_NAMES:
            continue
        files.append(_file_info(path, path.name, source_dir="project"))

    # data_uploads/ — UI-uploaded files
    upload_dir = project_dir / "data_uploads"
    if upload_dir.exists():
        for path in sorted(upload_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not path.is_file() or path.suffix.lower() not in DATA_EXTENSIONS:
                continue
            id_ = path.relative_to(project_dir).as_posix()
            files.append(_file_info(path, id_, source_dir="uploads"))

    return files


def raw_source_status(project_dir: Path = PROJECT_DIR) -> dict | None:
    """Return info about raw_source.json if it exists, else None."""
    path = project_dir / "raw_source.json"
    if not path.exists():
        return None
    return _file_info(path, "raw_source.json")


def _load_file(path: Path) -> list[dict]:
    try:
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_text())
            return data if isinstance(data, list) else []
        with path.open(newline="", encoding="utf-8") as f:
            return [dict(r) for r in csv.DictReader(f)]
    except Exception:
        return []


def combine_sources(
    file_ids: list[str],
    project_dir: Path = PROJECT_DIR,
    out_path: Path = RAW_SOURCE,
) -> dict:
    """
    Load each file, combine, dedupe, enrich proximity, and write raw_source.json.
    Returns a summary dict.
    """
    all_rows: list[dict] = []
    source_counts: dict[str, int] = {}

    for file_id in file_ids:
        path = project_dir / file_id
        if not path.exists() or not path.is_file():
            continue
        rows = _load_file(path)
        source_counts[path.name] = len(rows)
        for row in rows:
            if not row.get("distance_to_philly_miles"):
                enrich_listing_for_philly(row)
        all_rows.extend(rows)

    raw_total = len(all_rows)
    unique = dedupe_listings(all_rows)
    assign_proximity_ranks(unique)
    def _sort_key(r):
        v = r.get("distance_to_philly_miles")
        try:
            dist = int(v) if v not in (None, "") else 9999
        except (ValueError, TypeError):
            dist = 9999
        return (dist, (r.get("business_name") or "").lower())

    unique.sort(key=_sort_key)

    out_path.write_text(json.dumps(unique, indent=2))

    return {
        "ok": True,
        "raw_total": raw_total,
        "unique": len(unique),
        "duplicates_removed": raw_total - len(unique),
        "source_counts": source_counts,
    }


def delete_data_file(file_id: str, project_dir: Path = PROJECT_DIR) -> bool:
    """Delete a data file by its id. Returns True on success."""
    path = project_dir / file_id
    # Safety: must be within project dir and not a protected file
    try:
        path.relative_to(project_dir)
    except ValueError:
        return False
    if path.name in EXCLUDED_NAMES or not path.exists() or not path.is_file():
        return False
    if path.suffix.lower() not in DATA_EXTENSIONS:
        return False
    path.unlink()
    return True
