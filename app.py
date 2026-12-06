"""
app.py — autobiz Settings Web UI

Run with:
    uv run app.py

Opens the dashboard at: http://localhost:7860/dashboard
"""

import os
import sys
import csv
import json
import threading
import time
import webbrowser
from pathlib import Path

from flask import Flask, Response, jsonify, redirect, render_template, request, send_file, url_for
from werkzeug.utils import secure_filename

import config as cfg
from dashboard_data import dashboard_context
from etl import combine_sources, delete_data_file, list_data_files, raw_source_status
from memory_store import memory_summary, needs_onboarding, open_data_dir
from updates import APP_VERSION, check_for_update
import datetime as _dt
from run_jobs import (
    build_score_command,
    build_scrape_command,
    get_run_job,
    initialize_job_system,
    list_run_jobs,
    safe_project_path,
    start_run_job,
)

app = Flask(__name__)
initialize_job_system()

BROWSER_DISABLED_VALUES = {"1", "true", "yes", "on"}
UPLOAD_DIR = cfg.PROJECT_DIR / "data_uploads"
UPLOAD_EXTENSIONS = {".csv", ".json"}


# ---------------------------------------------------------------------------
# Run helpers
# ---------------------------------------------------------------------------

def dashboard_url(port: int) -> str:
    return f"http://localhost:{port}/dashboard"


def should_auto_open_browser() -> bool:
    return os.environ.get("AUTOBIZ_NO_BROWSER", "").strip().lower() not in BROWSER_DISABLED_VALUES


def open_browser_later(url: str, delay: float = 1.0) -> None:
    timer = threading.Timer(delay, lambda: webbrowser.open(url, new=2))
    timer.daemon = True
    timer.start()


def selected_source_path(source_id: str) -> Path | None:
    source_id = (source_id or "").strip()
    if not source_id:
        # Default to raw_source.json if it exists, else data_pa_wide.json
        for default in ("raw_source.json", "data_pa_wide.json"):
            p = cfg.PROJECT_DIR / default
            if p.exists():
                return p
        return None
    path = safe_project_path(source_id)
    if not path or not path.exists() or not path.is_file():
        return None
    if path.suffix.lower() not in UPLOAD_EXTENSIONS:
        return None
    return path


def score_input_for_source(path: Path) -> Path:
    if path.suffix.lower() == ".json":
        return path

    rows: list[dict] = []
    with path.open(newline="", encoding="utf-8") as handle:
        rows = [dict(row) for row in csv.DictReader(handle)]

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    json_path = UPLOAD_DIR / f"{path.stem}_score_input.json"
    json_path.write_text(json.dumps(rows, indent=2))
    return json_path


def relative_project_path(path: Path) -> str:
    try:
        return path.relative_to(cfg.PROJECT_DIR).as_posix()
    except ValueError:
        return path.as_posix()


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    if needs_onboarding():
        return redirect(url_for("onboarding"))
    return redirect(url_for("dashboard"))


@app.route("/onboarding", methods=["GET"])
def onboarding():
    if not needs_onboarding() and request.args.get("force") != "1":
        return redirect(url_for("dashboard"))
    current = cfg.load_config()
    return render_template(
        "onboarding.html",
        cfg=current,
        provider_models=cfg.provider_models_for_config(current),
        provider_labels=cfg.provider_labels_for_config(current),
        env_key_map=cfg.env_key_map_for_config(current),
    )


@app.route("/dashboard", methods=["GET"])
def dashboard():
    if needs_onboarding() and request.args.get("skip_onboarding") != "1":
        return redirect(url_for("onboarding"))
    context = dashboard_context(request.args.get("source", ""))
    context["jobs"] = list_run_jobs()
    context["onboarding_complete"] = not needs_onboarding()
    return render_template("dashboard.html", **context)


@app.route("/memory", methods=["GET"])
def memory():
    return render_template("memory.html", memory=memory_summary())


@app.route("/api/memory", methods=["GET"])
def api_memory():
    return jsonify({"ok": True, **memory_summary()})


@app.route("/api/open-data", methods=["POST"])
def api_open_data():
    path = open_data_dir()
    try:
        if sys.platform == "darwin":
            import subprocess

            subprocess.Popen(["open", str(path)])
        elif sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            import subprocess

            subprocess.Popen(["xdg-open", str(path)])
        return jsonify({"ok": True, "path": str(path)})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e), "path": str(path)}), 500


@app.route("/jobs/start-scrape", methods=["POST"])
def start_scrape():
    app_cfg = cfg.load_config()
    payload, status_code = start_run_job("scrape", build_scrape_command(app_cfg))
    return jsonify(payload), status_code


@app.route("/jobs/start-score", methods=["POST"])
def start_score():
    payload = request.get_json(silent=True) or {}
    source_path = selected_source_path(payload.get("source", ""))
    if not source_path:
        return jsonify({"ok": False, "error": "Choose a JSON or CSV dataset before scoring."}), 400

    try:
        score_path = score_input_for_source(source_path)
    except Exception as e:
        return jsonify({"ok": False, "error": f"Could not prepare dataset for scoring: {e}"}), 400

    app_cfg = cfg.load_config()
    payload, status_code = start_run_job("score", build_score_command(app_cfg, relative_project_path(score_path)))
    return jsonify(payload), status_code


@app.route("/data/upload", methods=["POST"])
def upload_data():
    file = request.files.get("data_file")
    if not file or not file.filename:
        return redirect(url_for("dashboard"))

    filename = secure_filename(file.filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in UPLOAD_EXTENSIONS:
        return Response("Upload a CSV or JSON file.", status=400, mimetype="text/plain")

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    destination = UPLOAD_DIR / filename
    file.save(destination)

    return redirect(url_for("dashboard", source=relative_project_path(destination)))


@app.route("/jobs/status", methods=["GET"])
def job_status():
    return jsonify({"ok": True, "jobs": list_run_jobs()})


@app.route("/jobs/log/<job_id>", methods=["GET"])
def job_log(job_id):
    job = get_run_job(job_id)
    if not job:
        return Response("Job not found", status=404, mimetype="text/plain")
    return Response(job.get("log_tail", ""), mimetype="text/plain")


@app.route("/jobs/artifact", methods=["GET"])
def job_artifact():
    path = safe_project_path(request.args.get("path", ""))
    if not path or not path.exists() or not path.is_file():
        return Response("Artifact not found", status=404, mimetype="text/plain")
    return send_file(path)


@app.route("/data/sources", methods=["GET"])
def data_sources():
    return jsonify({
        "ok": True,
        "files": list_data_files(),
        "raw_source": raw_source_status(),
    })


@app.route("/data/delete", methods=["POST"])
def data_delete():
    payload = request.get_json(silent=True) or {}
    file_id = (payload.get("id") or "").strip()
    if not file_id:
        return jsonify({"ok": False, "error": "No file id provided"}), 400
    if delete_data_file(file_id):
        return jsonify({"ok": True})
    return jsonify({"ok": False, "error": "Could not delete file"}), 400


@app.route("/data/combine", methods=["POST"])
def data_combine():
    payload = request.get_json(silent=True) or {}
    file_ids = payload.get("ids") or []
    if not file_ids:
        # Default: all listed files
        file_ids = [f["id"] for f in list_data_files()]
    if not file_ids:
        return jsonify({"ok": False, "error": "No data files found to combine"}), 400
    try:
        result = combine_sources(file_ids)
        return jsonify(result)
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/settings", methods=["GET"])
def settings():
    current = cfg.load_config()

    # Mask stored API keys for display — show last 6 chars only
    def mask(key: str) -> str:
        key = key.strip() if key else ""
        if not key:
            return ""
        return "•" * max(0, len(key) - 6) + key[-6:]

    masked = {
        "scoring_key_masked": mask(current["scoring"].get("api_key", "")),
        "research_key_masked": mask(current["research"].get("api_key", "")),
    }

    # Detect which keys are coming from env vars
    env_status = {}
    env_key_map = cfg.env_key_map_for_config(current)
    for role, provider_key in [("scoring", "scoring"), ("research", "research")]:
        stored = current[role].get("api_key", "").strip()
        provider = current[role].get("provider", "")
        env_var = env_key_map.get(provider, "")
        env_val = os.environ.get(env_var, "").strip()
        if stored:
            env_status[role] = "config"
        elif env_val:
            env_status[role] = f"env:{env_var}"
        else:
            env_status[role] = "missing"

    config_exists = cfg.CONFIG_PATH.exists()
    last_saved = None
    if config_exists:
        import datetime
        mtime = cfg.CONFIG_PATH.stat().st_mtime
        last_saved = datetime.datetime.fromtimestamp(mtime).strftime("%Y-%m-%d %H:%M:%S")

    return render_template(
        "settings.html",
        cfg=current,
        masked=masked,
        env_status=env_status,
        provider_models=cfg.provider_models_for_config(current),
        env_key_map=cfg.env_key_map_for_config(current),
        provider_labels=cfg.provider_labels_for_config(current),
        extra_providers=current.get("providers", []),
        max_extra_providers=cfg.MAX_EXTRA_PROVIDERS,
        config_exists=config_exists,
        last_saved=last_saved,
        app_version=APP_VERSION,
    )


@app.route("/save", methods=["POST"])
def save():
    try:
        data = request.get_json()
        if not data:
            return jsonify({"ok": False, "error": "No data received"}), 400

        current = cfg.load_config()

        # Scoring section
        current["scoring"]["provider"] = data.get("scoring_provider", current["scoring"]["provider"])
        current["scoring"]["model"] = data.get("scoring_model", current["scoring"]["model"]).strip()

        # Only update key if a real value was sent (not masked, not empty)
        scoring_key = data.get("scoring_api_key", "").strip()
        if scoring_key and not scoring_key.startswith("•"):
            current["scoring"]["api_key"] = scoring_key

        # Research section
        current["research"]["provider"] = data.get("research_provider", current["research"]["provider"])
        current["research"]["model"] = data.get("research_model", current["research"]["model"]).strip()

        research_key = data.get("research_api_key", "").strip()
        if research_key and not research_key.startswith("•"):
            current["research"]["api_key"] = research_key

        # Provider library
        saved_provider_keys = {
            item.get("id") or item.get("name"): item.get("api_key", "")
            for item in current.get("providers", [])
        }
        incoming_providers = data.get("providers", [])
        for provider in incoming_providers:
            if not isinstance(provider, dict):
                continue
            if not provider.get("api_key"):
                provider["api_key"] = saved_provider_keys.get(provider.get("id")) or saved_provider_keys.get(provider.get("name"), "")
        current["providers"] = cfg.clean_provider_configs(incoming_providers)

        # Defaults section
        try:
            current["defaults"]["location"] = data.get("location", current["defaults"]["location"]).strip()
            current["defaults"]["budget_min"] = int(data.get("budget_min", current["defaults"]["budget_min"]))
            current["defaults"]["budget_max"] = int(data.get("budget_max", current["defaults"]["budget_max"]))
        except (ValueError, TypeError) as e:
            return jsonify({"ok": False, "error": f"Invalid budget value: {e}"}), 400

        # External / local agent link
        agent = data.get("agent") if isinstance(data.get("agent"), dict) else {}
        current["agent"] = {
            "command": str(agent.get("command", current.get("agent", {}).get("command", ""))).strip(),
            "notes": str(agent.get("notes", current.get("agent", {}).get("notes", ""))).strip(),
            "enabled": bool(agent.get("enabled", current.get("agent", {}).get("enabled", False))),
        }

        updates = data.get("updates") if isinstance(data.get("updates"), dict) else {}
        current_updates = current.get("updates") or {}
        current["updates"] = {
            "automatic": bool(updates.get("automatic", current_updates.get("automatic", False))),
            "last_checked": str(current_updates.get("last_checked", "")).strip(),
            "dismissed_tag": str(
                updates.get("dismissed_tag", current_updates.get("dismissed_tag", ""))
            ).strip(),
        }

        cfg.save_config(current)
        return jsonify({"ok": True})

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/test-key", methods=["POST"])
def test_key():
    try:
        data = request.get_json()
        provider = data.get("provider", "").strip()
        model = data.get("model", "").strip()
        api_key = data.get("api_key", "").strip()

        if not provider or not model:
            return jsonify({"ok": False, "error": "Provider and model are required"})

        # If key is masked or empty, try to resolve from saved config / env
        if not api_key or api_key.startswith("•"):
            current = cfg.load_config()
            # Determine which role this is
            if provider == current["scoring"]["provider"]:
                api_key = current["scoring"].get("api_key", "")
            elif provider == current["research"]["provider"]:
                api_key = current["research"].get("api_key", "")
            # Final fallback: env var
            if not api_key:
                api_key = os.environ.get(cfg.env_key_map_for_config(current).get(provider, ""), "")

        result = cfg.test_connection(provider, model, api_key)
        return jsonify(result)

    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.route("/status", methods=["GET"])
def status():
    """Returns current effective config with masked keys — used by UI on load."""
    current = cfg.load_config()
    out = {
        "scoring": {
            "provider": current["scoring"]["provider"],
            "model": current["scoring"]["model"],
            "has_key": bool(current["scoring"].get("api_key", "").strip()),
        },
        "research": {
            "provider": current["research"]["provider"],
            "model": current["research"]["model"],
            "has_key": bool(current["research"].get("api_key", "").strip()),
        },
        "defaults": current["defaults"],
        "agent": current.get("agent", {}),
        "updates": current.get("updates", {}),
        "app_version": APP_VERSION,
        "needs_onboarding": needs_onboarding(current),
        "config_file_exists": cfg.CONFIG_PATH.exists(),
    }
    return jsonify(out)


@app.route("/api/updates/check", methods=["GET", "POST"])
def api_updates_check():
    result = check_for_update()
    current = cfg.load_config()
    updates = current.get("updates") or {}
    updates["last_checked"] = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if request.method == "POST":
        payload = request.get_json(silent=True) or {}
        if "automatic" in payload:
            updates["automatic"] = bool(payload.get("automatic"))
        if payload.get("dismiss") and result.get("latest_tag"):
            updates["dismissed_tag"] = str(result.get("latest_tag"))
    current["updates"] = updates
    cfg.save_config(current)
    result["automatic"] = bool(updates.get("automatic"))
    result["last_checked"] = updates.get("last_checked", "")
    result["dismissed"] = updates.get("dismissed_tag") == result.get("latest_tag")
    return jsonify(result)


@app.route("/api/updates/status", methods=["GET"])
def api_updates_status():
    current = cfg.load_config()
    updates = current.get("updates") or {}
    out = {
        "ok": True,
        "app_version": APP_VERSION,
        "automatic": bool(updates.get("automatic")),
        "last_checked": updates.get("last_checked", ""),
        "dismissed_tag": updates.get("dismissed_tag", ""),
    }
    if updates.get("automatic"):
        check = check_for_update()
        out.update(check)
        out["dismissed"] = updates.get("dismissed_tag") == check.get("latest_tag")
    return jsonify(out)


@app.route("/api/updates/quit", methods=["POST"])
def api_updates_quit():
    """User-initiated quit so they can reopen the newly installed build."""

    def _exit() -> None:
        time.sleep(0.5)
        os._exit(0)

    threading.Thread(target=_exit, daemon=True).start()
    return jsonify({"ok": True, "message": "Quitting AutoBiz — open it again to use the new build."})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 7860))
    url = dashboard_url(port)
    if should_auto_open_browser():
        open_browser_later(url)
        open_note = "opening in your default browser"
    else:
        open_note = "browser auto-open disabled"
    print(f"\n  autobiz Dashboard\n  {url}\n  {open_note}\n")
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)
