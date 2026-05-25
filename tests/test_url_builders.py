"""Tests for URL builder functions across all marketplace adapters and grok_pages."""

import unittest

from source_adapters import bizquest, dealstream, bizbuysell, businessbroker
from source_adapters import businessesforsale, exitadviser
from source_adapters.grok_pages import build_grok_source_urls


class TestUrlBuilders(unittest.TestCase):

    # ------------------------------------------------------------------
    # BizQuest
    # ------------------------------------------------------------------

    def test_bizquest_pennsylvania_returns_at_least_6_urls(self):
        urls = bizquest.build_urls("Pennsylvania", 250000)
        self.assertGreaterEqual(
            len(urls), 6,
            msg=f"Expected at least 6 URLs (1 Philly + 1 PA + 5 paginated) but got {len(urls)}",
        )

    def test_bizquest_paginated_urls_contain_page_number_param(self):
        urls = bizquest.build_urls("Pennsylvania", 250000)
        paginated = [(label, url) for label, url in urls if "PageNumber=" in url]
        self.assertGreater(
            len(paginated), 0,
            msg="Expected at least one paginated URL containing 'PageNumber=' but found none",
        )
        for label, url in paginated:
            import re
            match = re.search(r"PageNumber=(\d+)", url)
            self.assertIsNotNone(match, msg=f"URL {url!r} has 'PageNumber=' but no digit follows")
            page_num = int(match.group(1))
            self.assertGreaterEqual(
                page_num, 2,
                msg=f"Expected all paginated PageNumber values to be >= 2, got {page_num} in {url!r}",
            )

    def test_bizquest_philadelphia_location_includes_philly_url(self):
        urls = bizquest.build_urls("Philadelphia PA", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("philadelphia" in url.lower() for url in url_strings)
        self.assertTrue(
            has_philly,
            msg="Expected a Philadelphia-specific URL when location is 'Philadelphia PA' but none found",
        )

    def test_bizquest_other_city_does_not_include_philadelphia_url(self):
        urls = bizquest.build_urls("Other City TX", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("philadelphia" in url.lower() for url in url_strings)
        self.assertFalse(
            has_philly,
            msg="Expected NO Philadelphia-specific URL when location is 'Other City TX' but found one",
        )

    # ------------------------------------------------------------------
    # DealStream
    # ------------------------------------------------------------------

    def test_dealstream_pennsylvania_returns_exactly_6_urls(self):
        urls = dealstream.build_urls("Pennsylvania", 250000)
        self.assertEqual(
            len(urls), 6,
            msg=f"Expected exactly 6 DealStream URLs (pages 1-6) but got {len(urls)}",
        )

    def test_dealstream_all_urls_contain_pennsylvania_path_segment(self):
        urls = dealstream.build_urls("Pennsylvania", 250000)
        for label, url in urls:
            self.assertIn(
                "/pennsylvania-businesses-for-sale/",
                url,
                msg=f"Expected URL to contain '/pennsylvania-businesses-for-sale/' but got {url!r} (label={label!r})",
            )

    def test_dealstream_page_numbers_1_through_6_all_present(self):
        urls = dealstream.build_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        for page in range(1, 7):
            expected_suffix = f"/pennsylvania-businesses-for-sale/{page}"
            found = any(url.endswith(expected_suffix) for url in url_strings)
            self.assertTrue(
                found,
                msg=f"Expected a URL ending with '/pennsylvania-businesses-for-sale/{page}' but none found in {url_strings}",
            )

    def test_dealstream_page_1_is_present_regression(self):
        """Regression: old code only returned page 5; confirm page 1 is also present."""
        urls = dealstream.build_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        found_page1 = any(url.endswith("/pennsylvania-businesses-for-sale/1") for url in url_strings)
        self.assertTrue(
            found_page1,
            msg="Regression check: page 1 URL '/pennsylvania-businesses-for-sale/1' is missing",
        )

    def test_dealstream_page_5_is_present(self):
        urls = dealstream.build_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        found_page5 = any(url.endswith("/pennsylvania-businesses-for-sale/5") for url in url_strings)
        self.assertTrue(
            found_page5,
            msg="Expected page 5 URL '/pennsylvania-businesses-for-sale/5' to be present",
        )

    # ------------------------------------------------------------------
    # BizBuySell
    # ------------------------------------------------------------------

    def test_bizbuysell_pennsylvania_returns_at_least_8_urls(self):
        urls = bizbuysell.build_urls("Pennsylvania", 250000)
        self.assertGreaterEqual(
            len(urls), 8,
            msg=f"Expected at least 8 BizBuySell URLs for Pennsylvania but got {len(urls)}",
        )

    def test_bizbuysell_pennsylvania_includes_philadelphia_specific_urls(self):
        urls = bizbuysell.build_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("Philadelphia" in url or "philadelphia" in url for url in url_strings)
        self.assertTrue(
            has_philly,
            msg="Expected Philadelphia-specific URL(s) when location is 'Pennsylvania' but none found",
        )

    def test_bizbuysell_philadelphia_pa_includes_philadelphia_specific_urls(self):
        urls = bizbuysell.build_urls("Philadelphia PA", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("Philadelphia" in url or "philadelphia" in url for url in url_strings)
        self.assertTrue(
            has_philly,
            msg="Expected Philadelphia-specific URL(s) when location is 'Philadelphia PA' but none found",
        )

    def test_bizbuysell_all_urls_contain_max_price_filter(self):
        urls = bizbuysell.build_urls("Pennsylvania", 250000)
        for label, url in urls:
            self.assertIn(
                "max_price=250000",
                url,
                msg=f"Expected 'max_price=250000' in every URL but missing from {url!r} (label={label!r})",
            )

    # ------------------------------------------------------------------
    # BusinessBroker
    # ------------------------------------------------------------------

    def test_businessbroker_pennsylvania_with_min_price_returns_at_least_7_urls(self):
        urls = businessbroker.build_urls("Pennsylvania", 250000, min_price=75000)
        self.assertGreaterEqual(
            len(urls), 7,
            msg=f"Expected at least 7 BusinessBroker URLs (Philly + PA page 1 + pages 2-7) but got {len(urls)}",
        )

    def test_businessbroker_min_price_appears_in_all_urls(self):
        urls = businessbroker.build_urls("Pennsylvania", 250000, min_price=75000)
        for label, url in urls:
            self.assertIn(
                "MinPrice=75000",
                url,
                msg=f"Expected 'MinPrice=75000' in every URL but missing from {url!r} (label={label!r})",
            )

    # ------------------------------------------------------------------
    # build_grok_source_urls
    # ------------------------------------------------------------------

    def test_grok_source_urls_contains_loopnet_pa_label(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        labels = [label for label, _ in urls]
        self.assertIn(
            "LoopNet-PA", labels,
            msg=f"Expected label 'LoopNet-PA' in grok source URLs but only found: {labels}",
        )

    def test_grok_source_urls_contains_pennbba_pa_label(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        labels = [label for label, _ in urls]
        self.assertIn(
            "PennBBA-PA", labels,
            msg=f"Expected label 'PennBBA-PA' in grok source URLs but only found: {labels}",
        )

    def test_grok_source_urls_contains_sunbelt_pa_label(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        labels = [label for label, _ in urls]
        self.assertIn(
            "Sunbelt-PA", labels,
            msg=f"Expected label 'Sunbelt-PA' in grok source URLs but only found: {labels}",
        )

    def test_grok_source_urls_contains_murphy_pa_label(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        labels = [label for label, _ in urls]
        self.assertIn(
            "Murphy-PA", labels,
            msg=f"Expected label 'Murphy-PA' in grok source URLs but only found: {labels}",
        )

    def test_grok_source_urls_has_no_duplicate_urls(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        seen = set()
        duplicates = []
        for url in url_strings:
            if url in seen:
                duplicates.append(url)
            seen.add(url)
        self.assertEqual(
            duplicates, [],
            msg=f"Expected no duplicate URLs in grok source list but found duplicates: {duplicates}",
        )

    def test_grok_source_urls_returns_list_of_2_tuples(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        self.assertIsInstance(
            urls, list,
            msg=f"Expected build_grok_source_urls to return a list but got {type(urls).__name__}",
        )
        for item in urls:
            self.assertIsInstance(
                item, tuple,
                msg=f"Expected each entry to be a tuple but got {type(item).__name__}: {item!r}",
            )
            self.assertEqual(
                len(item), 2,
                msg=f"Expected each tuple to have 2 elements (label, url) but got {len(item)}: {item!r}",
            )


class TestNewAdapters(unittest.TestCase):

    # ------------------------------------------------------------------
    # BusinessesForSale
    # ------------------------------------------------------------------

    def test_businessesforsale_pennsylvania_returns_at_least_3_urls(self):
        urls = businessesforsale.build_urls("Pennsylvania", 250000)
        self.assertGreaterEqual(
            len(urls), 3,
            msg=f"Expected at least 3 BusinessesForSale URLs for Pennsylvania but got {len(urls)}",
        )

    def test_businessesforsale_all_urls_contain_businessesforsale_domain(self):
        urls = businessesforsale.build_urls("Pennsylvania", 250000)
        for label, url in urls:
            self.assertIn(
                "businessesforsale.com", url,
                msg=f"Expected 'businessesforsale.com' in every URL but missing from {url!r} (label={label!r})",
            )

    def test_businessesforsale_philadelphia_location_includes_philly_url(self):
        urls = businessesforsale.build_urls("Philadelphia PA", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("philadelphia" in url.lower() for url in url_strings)
        self.assertTrue(
            has_philly,
            msg="Expected a Philadelphia-specific URL when location is 'Philadelphia PA' but none found",
        )

    def test_businessesforsale_texas_does_not_include_philadelphia_url(self):
        urls = businessesforsale.build_urls("Texas", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("philadelphia" in url.lower() for url in url_strings)
        self.assertFalse(
            has_philly,
            msg="Expected NO Philadelphia-specific URL when location is 'Texas' but found one",
        )

    # ------------------------------------------------------------------
    # ExitAdviser
    # ------------------------------------------------------------------

    def test_exitadviser_pennsylvania_returns_at_least_2_urls(self):
        urls = exitadviser.build_urls("Pennsylvania", 250000)
        self.assertGreaterEqual(
            len(urls), 2,
            msg=f"Expected at least 2 ExitAdviser URLs for Pennsylvania but got {len(urls)}",
        )

    def test_exitadviser_all_urls_contain_exitadviser_domain(self):
        urls = exitadviser.build_urls("Pennsylvania", 250000)
        for label, url in urls:
            self.assertIn(
                "exitadviser.com", url,
                msg=f"Expected 'exitadviser.com' in every URL but missing from {url!r} (label={label!r})",
            )

    def test_exitadviser_philadelphia_location_includes_philly_url(self):
        urls = exitadviser.build_urls("Philadelphia PA", 250000)
        url_strings = [url for _, url in urls]
        has_philly = any("philadelphia" in url.lower() or "Philadelphia" in url for url in url_strings)
        self.assertTrue(
            has_philly,
            msg="Expected a Philadelphia-specific URL when location is 'Philadelphia PA' but none found",
        )

    def test_exitadviser_max_price_appears_in_at_least_one_url(self):
        urls = exitadviser.build_urls("Pennsylvania", 150000)
        url_strings = [url for _, url in urls]
        has_price = any("max_price=150000" in url for url in url_strings)
        self.assertTrue(
            has_price,
            msg="Expected 'max_price=150000' in at least one ExitAdviser URL but found none",
        )

    # ------------------------------------------------------------------
    # build_grok_source_urls — new sources present
    # ------------------------------------------------------------------

    def test_grok_source_urls_contains_businessesforsale_url(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        has_bfs = any("businessesforsale.com" in url for url in url_strings)
        self.assertTrue(
            has_bfs,
            msg="Expected at least one 'businessesforsale.com' URL in grok source URLs but found none",
        )

    def test_grok_source_urls_contains_exitadviser_url(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        has_ea = any("exitadviser.com" in url for url in url_strings)
        self.assertTrue(
            has_ea,
            msg="Expected at least one 'exitadviser.com' URL in grok source URLs but found none",
        )

    def test_grok_source_urls_still_has_no_duplicate_urls_after_new_adapters(self):
        urls = build_grok_source_urls("Pennsylvania", 250000)
        url_strings = [url for _, url in urls]
        seen = set()
        duplicates = []
        for url in url_strings:
            if url in seen:
                duplicates.append(url)
            seen.add(url)
        self.assertEqual(
            duplicates, [],
            msg=f"Expected no duplicate URLs after adding new adapters but found duplicates: {duplicates}",
        )


if __name__ == "__main__":
    unittest.main()
