"""Local persistent memory and run history for AutoBiz."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import config as cfg

RUNS_DIR = cfg.PROJECT_DIR / "runs"
SEEN_PATH = RUNS_DIR / "seen.json"
FINDINGS_PATH = RUNS_DIR / "findings.md"
WEB_JOBS_PATH = RUNS_DIR / "web_jobs" / "jobs.json"


def open_data_dir() -> Path:
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    return RUNS_DIR


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def list_run_dirs(limit: int = 40) -> list[dict]:
    if not RUNS_DIR.exists():
        return []
    rows: list[dict] = []
    for path in sorted(RUNS_DIR.iterdir(), key=_mtime, reverse=True):
        if not path.is_dir() or path.name in {"web_jobs"}:
            continue
        if path.name.startswith("."):
            continue
        meta = {}
        meta_path = path / "meta.json"
        if meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        artifacts = []
        for name in ("report.txt", "scored.json", "discovered.json", "dashboard.html", "meta.json"):
            candidate = path / name
            if candidate.exists():
                try:
                    rel = candidate.relative_to(cfg.PROJECT_DIR).as_posix()
                except ValueError:
                    rel = str(candidate)
                artifacts.append({"label": name, "path": rel})
        rows.append(
            {
                "id": path.name,
                "path": path.relative_to(cfg.PROJECT_DIR).as_posix(),
                "modified": datetime.fromtimestamp(_mtime(path)).strftime("%Y-%m-%d %H:%M"),
                "meta": meta,
                "artifacts": artifacts,
                "has_report": (path / "report.txt").exists(),
            }
        )
        if len(rows) >= limit:
            break
    return rows


def load_seen() -> dict:
    if not SEEN_PATH.exists():
        return {}
    try:
        data = json.loads(SEEN_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def load_findings(limit_chars: int = 8000) -> str:
    if not FINDINGS_PATH.exists():
        return ""
    try:
        text = FINDINGS_PATH.read_text(encoding="utf-8")
    except Exception:
        return ""
    if len(text) > limit_chars:
        return text[:limit_chars] + "\n…\n"
    return text


def load_web_jobs(limit: int = 20) -> list[dict]:
    if not WEB_JOBS_PATH.exists():
        return []
    try:
        data = json.loads(WEB_JOBS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return []
    jobs = data.get("jobs") if isinstance(data, dict) else data
    if not isinstance(jobs, list):
        return []
    return jobs[:limit]


def memory_summary() -> dict:
    seen = load_seen()
    top_seen = sorted(
        [{"key": k, "count": v} for k, v in seen.items() if isinstance(v, (int, float))],
        key=lambda row: row["count"],
        reverse=True,
    )[:25]
    return {
        "runs_dir": RUNS_DIR.relative_to(cfg.PROJECT_DIR).as_posix() if RUNS_DIR.exists() else "runs",
        "seen_count": len(seen),
        "top_seen": top_seen,
        "findings_preview": load_findings(4000),
        "findings_path": FINDINGS_PATH.relative_to(cfg.PROJECT_DIR).as_posix()
        if FINDINGS_PATH.exists()
        else None,
        "runs": list_run_dirs(),
        "jobs": load_web_jobs(),
    }


def needs_onboarding(config: dict | None = None) -> bool:
    current = config or cfg.load_config()
    scoring = current.get("scoring", {})
    try:
        cfg.resolve_api_key(scoring.get("provider", ""), scoring.get("api_key", ""))
        return False
    except ValueError:
        return True
