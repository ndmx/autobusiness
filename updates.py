"""Check GitHub Releases for AutoBiz updates."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

APP_VERSION = "0.2.0"
RELEASE_REPO = "ndmx/autobusiness"
RELEASES_API = f"https://api.github.com/repos/{RELEASE_REPO}/releases/latest"
INSTALL_URL = "https://nativesystems.co/install/autobiz.sh"
RELEASES_PAGE = f"https://github.com/{RELEASE_REPO}/releases/latest"


def _parse_version(tag: str) -> tuple[int, ...]:
    cleaned = re.sub(r"^[^0-9]*", "", (tag or "").strip())
    parts = re.split(r"[^\d]+", cleaned)
    nums = []
    for part in parts:
        if not part:
            continue
        try:
            nums.append(int(part))
        except ValueError:
            break
    return tuple(nums or [0])


def is_newer(remote: str, local: str = APP_VERSION) -> bool:
    return _parse_version(remote) > _parse_version(local)


def check_for_update(timeout: float = 8.0) -> dict[str, Any]:
    req = urllib.request.Request(
        RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"AutoBiz/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"GitHub HTTP {e.code}", "current_version": APP_VERSION}
    except Exception as e:
        return {"ok": False, "error": str(e), "current_version": APP_VERSION}

    tag = str(data.get("tag_name") or "")
    html_url = str(data.get("html_url") or RELEASES_PAGE)
    assets = []
    for item in data.get("assets") or []:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        url = item.get("browser_download_url")
        if name and url:
            assets.append({"name": name, "url": url})

    update_available = is_newer(tag, APP_VERSION)
    return {
        "ok": True,
        "current_version": APP_VERSION,
        "latest_tag": tag,
        "latest_version": re.sub(r"^[^0-9]*", "", tag) or tag,
        "update_available": update_available,
        "release_url": html_url,
        "install_command": f"curl -fsSL {INSTALL_URL} | bash",
        "assets": assets,
        "notes": (data.get("body") or "")[:2000],
    }
