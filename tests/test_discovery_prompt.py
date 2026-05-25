"""Tests for DISCOVERY_PROMPT_TEMPLATE and build_search_queries in research.py."""

import unittest

from research import DISCOVERY_PROMPT_TEMPLATE, build_search_queries


class TestDiscoveryPrompt(unittest.TestCase):

    def test_template_contains_25_as_listing_cap(self):
        self.assertIn(
            "25", DISCOVERY_PROMPT_TEMPLATE,
            msg="Expected DISCOVERY_PROMPT_TEMPLATE to contain '25' (the raised listing cap) but it was not found",
        )

    def test_template_contains_pagination_instruction(self):
        has_pagination = (
            "pagination" in DISCOVERY_PROMPT_TEMPLATE.lower()
            or "Page 2" in DISCOVERY_PROMPT_TEMPLATE
        )
        self.assertTrue(
            has_pagination,
            msg=(
                "Expected DISCOVERY_PROMPT_TEMPLATE to contain 'pagination' or 'Page 2' "
                "(follow-pagination instruction) but neither was found"
            ),
        )

    def test_build_search_queries_returns_at_least_7_queries(self):
        queries = build_search_queries(250000)
        self.assertGreaterEqual(
            len(queries), 7,
            msg=f"Expected build_search_queries(250000) to return at least 7 queries but got {len(queries)}",
        )

    def test_build_search_queries_includes_at_least_one_facebook_query(self):
        queries = build_search_queries(250000)
        has_facebook = any(
            "facebook" in q.lower() for q in queries
        )
        self.assertTrue(
            has_facebook,
            msg=(
                f"Expected at least one query in build_search_queries(250000) to contain 'Facebook' or 'facebook' "
                f"but none found in: {queries}"
            ),
        )

    def test_build_search_queries_with_biz_type_includes_type_in_at_least_one_query(self):
        queries = build_search_queries(50000, biz_type="laundromat", location="Philadelphia PA")
        has_type = any("laundromat" in q for q in queries)
        self.assertTrue(
            has_type,
            msg=(
                f"Expected at least one query to contain 'laundromat' when biz_type='laundromat' "
                f"but none found in: {queries}"
            ),
        )

    def test_build_search_queries_with_location_includes_location_in_at_least_one_query(self):
        queries = build_search_queries(50000, biz_type="laundromat", location="Philadelphia PA")
        has_location = any("Philadelphia PA" in q for q in queries)
        self.assertTrue(
            has_location,
            msg=(
                f"Expected at least one query to contain 'Philadelphia PA' when location='Philadelphia PA' "
                f"but none found in: {queries}"
            ),
        )


if __name__ == "__main__":
    unittest.main()
