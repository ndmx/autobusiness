"""Tests for Playwright browser fetch layer and direct_scrape_url fallback logic."""

from __future__ import annotations

import sys
import types
import unittest
from unittest.mock import MagicMock, patch, call


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fake_response(text: str, status_code: int = 200):
    """Return a mock that looks like a requests.Response."""
    resp = MagicMock()
    resp.text = text
    resp.status_code = status_code
    resp.raise_for_status = MagicMock()  # no-op by default
    return resp


def _make_listings(n: int = 2) -> list[dict]:
    """Return a list of n minimal listing dicts."""
    return [{"business_name": f"Biz {i}", "asking_price": 10000 * i} for i in range(1, n + 1)]


# ---------------------------------------------------------------------------
# TestBrowserFetch
# ---------------------------------------------------------------------------

class TestBrowserFetch(unittest.TestCase):
    """Tests for source_adapters.browser.browser_fetch()."""

    def _import_browser_fetch(self):
        # Always re-import so each test sees a fresh module state
        import source_adapters.browser as bmod
        return bmod.browser_fetch

    # ------------------------------------------------------------------
    # Returns a string (not raises) when playwright is available
    # ------------------------------------------------------------------

    def test_returns_string_not_raises_on_success(self):
        """browser_fetch should return an HTML string, not raise, when Playwright works."""
        fake_html = "<html><body>Listings here</body></html>"

        # Build a minimal fake playwright context manager
        fake_page = MagicMock()
        fake_page.goto = MagicMock()
        fake_page.content = MagicMock(return_value=fake_html)
        fake_page.wait_for_selector = MagicMock()

        fake_context = MagicMock()
        fake_context.new_page = MagicMock(return_value=fake_page)

        fake_browser = MagicMock()
        fake_browser.new_context = MagicMock(return_value=fake_context)
        fake_browser.close = MagicMock()

        fake_chromium = MagicMock()
        fake_chromium.launch = MagicMock(return_value=fake_browser)

        fake_p = MagicMock()
        fake_p.chromium = fake_chromium

        fake_pw_cm = MagicMock()
        fake_pw_cm.__enter__ = MagicMock(return_value=fake_p)
        fake_pw_cm.__exit__ = MagicMock(return_value=False)

        fake_sync_playwright = MagicMock(return_value=fake_pw_cm)
        fake_PWTimeout = type("TimeoutError", (Exception,), {})

        fake_playwright_module = types.ModuleType("playwright.sync_api")
        fake_playwright_module.sync_playwright = fake_sync_playwright
        fake_playwright_module.TimeoutError = fake_PWTimeout

        with patch.dict(sys.modules, {"playwright.sync_api": fake_playwright_module,
                                       "playwright": types.ModuleType("playwright")}):
            import importlib
            import source_adapters.browser as bmod
            importlib.reload(bmod)
            result = bmod.browser_fetch("https://example.com")

        self.assertIsInstance(
            result, str,
            msg=f"browser_fetch should return a str but got {type(result).__name__}",
        )
        self.assertEqual(
            result, fake_html,
            msg=f"browser_fetch should return the page HTML but got {result!r}",
        )

    # ------------------------------------------------------------------
    # Returns "" when playwright is not importable
    # ------------------------------------------------------------------

    def test_returns_empty_string_when_playwright_not_installed(self):
        """browser_fetch should return '' (not raise) when playwright cannot be imported."""
        # Temporarily hide playwright from sys.modules so the import inside browser_fetch fails
        with patch.dict(sys.modules, {"playwright.sync_api": None,
                                       "playwright": None}):
            import importlib
            import source_adapters.browser as bmod
            importlib.reload(bmod)
            result = bmod.browser_fetch("https://example.com")

        self.assertEqual(
            result, "",
            msg="browser_fetch should return '' when playwright is not importable, not raise",
        )

    # ------------------------------------------------------------------
    # Returns "" when page.goto raises
    # ------------------------------------------------------------------

    def test_returns_empty_string_when_goto_raises(self):
        """browser_fetch should return '' when page navigation throws an exception."""
        fake_page = MagicMock()
        fake_page.goto = MagicMock(side_effect=Exception("Navigation failed: net::ERR_NAME_NOT_RESOLVED"))

        fake_context = MagicMock()
        fake_context.new_page = MagicMock(return_value=fake_page)

        fake_browser = MagicMock()
        fake_browser.new_context = MagicMock(return_value=fake_context)

        fake_chromium = MagicMock()
        fake_chromium.launch = MagicMock(return_value=fake_browser)

        fake_p = MagicMock()
        fake_p.chromium = fake_chromium

        fake_pw_cm = MagicMock()
        fake_pw_cm.__enter__ = MagicMock(return_value=fake_p)
        fake_pw_cm.__exit__ = MagicMock(return_value=False)

        fake_sync_playwright = MagicMock(return_value=fake_pw_cm)
        fake_PWTimeout = type("TimeoutError", (Exception,), {})

        fake_playwright_module = types.ModuleType("playwright.sync_api")
        fake_playwright_module.sync_playwright = fake_sync_playwright
        fake_playwright_module.TimeoutError = fake_PWTimeout

        with patch.dict(sys.modules, {"playwright.sync_api": fake_playwright_module,
                                       "playwright": types.ModuleType("playwright")}):
            import importlib
            import source_adapters.browser as bmod
            importlib.reload(bmod)
            result = bmod.browser_fetch("https://example.com")

        self.assertEqual(
            result, "",
            msg="browser_fetch should return '' when page.goto raises, not propagate the exception",
        )


# ---------------------------------------------------------------------------
# TestDirectScrapeUrl
# ---------------------------------------------------------------------------

class TestDirectScrapeUrl(unittest.TestCase):
    """Tests for source_adapters.grok_pages.direct_scrape_url()."""

    def setUp(self):
        # Import the module fresh each time so patches are clean
        import source_adapters.grok_pages as gmod
        self.gmod = gmod

    # ------------------------------------------------------------------
    # Requests succeeds with parseable HTML → return listings, skip PW
    # ------------------------------------------------------------------

    def test_requests_success_returns_listings_without_calling_browser_fetch(self):
        """When requests returns parseable HTML, listings are returned and browser_fetch is NOT called."""
        listings = _make_listings(3)
        fake_resp = _make_fake_response("<html>some content</html>")

        with patch("requests.get", return_value=fake_resp) as mock_get, \
             patch("source_adapters.browser.browser_fetch") as mock_pw:

            # parser must return listings from the requests HTML
            with patch("source_adapters.grok_pages.parser_for_label") as mock_pfl:
                mock_parser = MagicMock(return_value=listings)
                mock_pfl.return_value = mock_parser

                result = self.gmod.direct_scrape_url("https://example.com", "BizBuySell-PA")

        self.assertEqual(
            result, listings,
            msg="Should return listings from requests HTML when parseable",
        )
        mock_pw.assert_not_called(
            # msg= not supported on assert_not_called directly; checked below
        )
        self.assertFalse(
            mock_pw.called,
            msg="browser_fetch should NOT be called when requests returns parseable listings",
        )

    # ------------------------------------------------------------------
    # Requests HTML has no listings → falls back to browser_fetch
    # ------------------------------------------------------------------

    def test_requests_no_listings_falls_back_to_browser_fetch(self):
        """When requests HTML yields no listings, browser_fetch is called as fallback."""
        pw_listings = _make_listings(2)
        fake_resp = _make_fake_response("<html>empty</html>")

        with patch("requests.get", return_value=fake_resp), \
             patch("source_adapters.browser.browser_fetch", return_value="<html>pw content</html>") as mock_pw:

            with patch("source_adapters.grok_pages.parser_for_label") as mock_pfl:
                # First call (requests HTML) → no listings; second call (PW HTML) → listings
                mock_parser = MagicMock(side_effect=[[], pw_listings])
                mock_pfl.return_value = mock_parser

                result = self.gmod.direct_scrape_url("https://example.com", "BizBuySell-PA")

        mock_pw.assert_called_once_with(
            "https://example.com",
        )
        self.assertEqual(
            result, pw_listings,
            msg="Should return Playwright listings when requests HTML has no parseable cards",
        )

    # ------------------------------------------------------------------
    # Requests raises → browser_fetch returns parseable HTML → listings returned
    # ------------------------------------------------------------------

    def test_requests_raises_pw_returns_listings(self):
        """When requests raises, browser_fetch is still tried and its listings are returned."""
        pw_listings = _make_listings(1)

        with patch("requests.get", side_effect=ConnectionError("network down")), \
             patch("source_adapters.browser.browser_fetch", return_value="<html>pw content</html>") as mock_pw:

            with patch("source_adapters.grok_pages.parser_for_label") as mock_pfl:
                mock_parser = MagicMock(return_value=pw_listings)
                mock_pfl.return_value = mock_parser

                result = self.gmod.direct_scrape_url("https://example.com", "BizBuySell-PA")

        mock_pw.assert_called_once_with("https://example.com")
        self.assertEqual(
            result, pw_listings,
            msg="Should return Playwright listings when requests fails entirely",
        )

    # ------------------------------------------------------------------
    # Both requests and browser_fetch return no listings → return []
    # ------------------------------------------------------------------

    def test_both_requests_and_pw_fail_returns_empty_list_not_raises(self):
        """When both requests and Playwright return no listings, returns [] without raising."""
        fake_resp = _make_fake_response("<html>nothing</html>")

        with patch("requests.get", return_value=fake_resp), \
             patch("source_adapters.browser.browser_fetch", return_value="<html>also nothing</html>"):

            with patch("source_adapters.grok_pages.parser_for_label") as mock_pfl:
                mock_parser = MagicMock(return_value=[])
                mock_pfl.return_value = mock_parser

                result = self.gmod.direct_scrape_url("https://example.com", "BizBuySell-PA")

        self.assertEqual(
            result, [],
            msg="Should return [] (not raise) when both requests and Playwright find no listings",
        )

    # ------------------------------------------------------------------
    # Unknown label → returns [] immediately, no network calls
    # ------------------------------------------------------------------

    def test_unknown_label_returns_empty_without_network_calls(self):
        """When parser_for_label returns None (unknown label), returns [] immediately."""
        with patch("requests.get") as mock_get, \
             patch("source_adapters.browser.browser_fetch") as mock_pw, \
             patch("source_adapters.grok_pages.parser_for_label", return_value=None):

            result = self.gmod.direct_scrape_url("https://example.com", "UnknownSource-XY")

        self.assertEqual(
            result, [],
            msg="Should return [] immediately for an unknown label without calling requests or browser_fetch",
        )
        self.assertFalse(
            mock_get.called,
            msg="requests.get should NOT be called when label has no parser",
        )
        self.assertFalse(
            mock_pw.called,
            msg="browser_fetch should NOT be called when label has no parser",
        )


if __name__ == "__main__":
    unittest.main()
