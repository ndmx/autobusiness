"""Playwright-based browser fetch for JS-rendered listing pages."""
from __future__ import annotations

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)


def browser_fetch(url: str, wait_selector: str = None, timeout_ms: int = 20000) -> str:
    """
    Fetch url via headless Chromium. Returns HTML string, or "" on any failure
    (including Playwright not being installed).
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        return ""

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(user_agent=USER_AGENT)
            page = context.new_page()
            page.goto(url, timeout=timeout_ms, wait_until="domcontentloaded")
            if wait_selector:
                try:
                    page.wait_for_selector(wait_selector, timeout=8000)
                except PWTimeout:
                    pass
            html = page.content()
            browser.close()
            return html
    except Exception:
        return ""
