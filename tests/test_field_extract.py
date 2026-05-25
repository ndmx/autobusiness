"""
tests/test_field_extract.py — Unit tests for field_extract.py

Covers _needs_extraction, _merge_extracted, enrich_listings, and
extract_fields_from_description with mocked LLM calls.
"""

import json
import unittest
from unittest.mock import MagicMock, patch

from field_extract import (
    _merge_extracted,
    _needs_extraction,
    enrich_listings,
    extract_fields_from_description,
)

_MINIMAL_CFG = {
    "scoring": {
        "provider": "anthropic",
        "model": "claude-opus-4-6",
        "api_key": "test-key",
    },
    "research": {"provider": "xai", "model": "", "api_key": ""},
    "defaults": {},
    "providers": [],
}


class TestNeedsExtraction(unittest.TestCase):
    def test_all_fields_populated_returns_false(self):
        listing = {
            "business_type": "laundromat",
            "cash_flow_annual": 50000,
            "gross_revenue_annual": 200000,
            "year_established": 2005,
        }
        self.assertFalse(
            _needs_extraction(listing),
            msg="A listing with all four key fields populated should NOT need extraction",
        )

    def test_two_missing_fields_returns_true(self):
        listing = {
            "business_type": "",
            "cash_flow_annual": None,
            "gross_revenue_annual": 120000,
            "year_established": 2010,
        }
        self.assertTrue(
            _needs_extraction(listing),
            msg="business_type='' and cash_flow_annual=None are both missing — should need extraction",
        )

    def test_only_one_missing_field_returns_false(self):
        listing = {
            "business_type": "",
            "cash_flow_annual": 40000,
            "gross_revenue_annual": 180000,
            "year_established": 2015,
        }
        self.assertFalse(
            _needs_extraction(listing),
            msg="Only business_type is missing (1 field) — threshold is 2, should NOT need extraction",
        )

    def test_all_four_key_fields_missing_returns_true(self):
        listing = {
            "business_type": "",
            "cash_flow_annual": None,
            "gross_revenue_annual": None,
            "year_established": None,
        }
        self.assertTrue(
            _needs_extraction(listing),
            msg="All four key fields missing — should definitely need extraction",
        )


class TestMergeExtracted(unittest.TestCase):
    def test_empty_field_is_filled_from_extracted(self):
        listing = {"business_type": "", "cash_flow_annual": None}
        extracted = {"business_type": "cleaning service", "cash_flow_annual": 45000}
        result = _merge_extracted(listing, extracted)
        self.assertEqual(
            result["business_type"],
            "cleaning service",
            msg="An empty string field should be filled with the extracted value",
        )
        self.assertEqual(
            result["cash_flow_annual"],
            45000,
            msg="A None field should be filled with the extracted integer value",
        )

    def test_existing_nonempty_field_is_not_overwritten(self):
        listing = {"business_type": "laundromat", "cash_flow_annual": 60000}
        extracted = {"business_type": "restaurant", "cash_flow_annual": 999}
        result = _merge_extracted(listing, extracted)
        self.assertEqual(
            result["business_type"],
            "laundromat",
            msg="Existing non-empty business_type must NOT be overwritten by extracted value",
        )
        self.assertEqual(
            result["cash_flow_annual"],
            60000,
            msg="Existing non-None cash_flow_annual must NOT be overwritten by extracted value",
        )

    def test_null_extracted_values_are_not_merged(self):
        listing = {"business_type": "", "cash_flow_annual": None}
        extracted = {"business_type": None, "cash_flow_annual": None}
        result = _merge_extracted(listing, extracted)
        self.assertIsNone(
            result.get("business_type") or None,
            msg="None extracted values should not fill listing fields (field stays empty/None)",
        )
        self.assertIsNone(
            result["cash_flow_annual"],
            msg="None extracted cash_flow_annual should not overwrite None listing field",
        )

    def test_empty_string_extracted_values_are_not_merged(self):
        listing = {"business_type": "", "seller_motivation": ""}
        extracted = {"business_type": "", "seller_motivation": ""}
        result = _merge_extracted(listing, extracted)
        self.assertEqual(
            result["business_type"],
            "",
            msg="Empty string extracted values should not fill listing fields",
        )
        self.assertEqual(
            result["seller_motivation"],
            "",
            msg="Empty string extracted seller_motivation should not overwrite listing field",
        )

    def test_original_listing_is_not_mutated(self):
        listing = {"business_type": "", "cash_flow_annual": None}
        original_listing = dict(listing)
        extracted = {"business_type": "vending route", "cash_flow_annual": 30000}
        _merge_extracted(listing, extracted)
        self.assertEqual(
            listing,
            original_listing,
            msg="_merge_extracted must return a copy and must NOT mutate the original listing dict",
        )


class TestEnrichListings(unittest.TestCase):
    def _make_listing(self, needs_extraction=True):
        if needs_extraction:
            return {
                "business_name": "Test Biz",
                "description": "A profitable cleaning route with 40 recurring clients, established in 2005.",
                "business_type": "",
                "cash_flow_annual": None,
                "gross_revenue_annual": None,
                "year_established": None,
            }
        return {
            "business_name": "Full Biz",
            "description": "Profitable laundromat.",
            "business_type": "laundromat",
            "cash_flow_annual": 80000,
            "gross_revenue_annual": 300000,
            "year_established": 2000,
        }

    @patch("field_extract.extract_fields_from_description")
    def test_listing_not_needing_extraction_passes_through_without_calling_extractor(self, mock_extract):
        listing = self._make_listing(needs_extraction=False)
        result = enrich_listings([listing], _MINIMAL_CFG)
        mock_extract.assert_not_called(
            # not a real assert_not_called arg, but msg supported via separate assert
        )
        self.assertEqual(
            len(result),
            1,
            msg="enrich_listings must return exactly 1 item when 1 listing provided",
        )
        self.assertEqual(
            result[0]["business_type"],
            "laundromat",
            msg="Listing that doesn't need extraction should be passed through unchanged",
        )
        mock_extract.assert_not_called()

    @patch("field_extract.extract_fields_from_description")
    def test_listing_needing_extraction_gets_missing_fields_filled(self, mock_extract):
        mock_extract.return_value = {
            "business_type": "cleaning service",
            "cash_flow_annual": 45000,
            "gross_revenue_annual": 150000,
            "year_established": 2005,
            "employees": "3 full-time",
            "seller_motivation": "retirement",
        }
        listing = self._make_listing(needs_extraction=True)
        result = enrich_listings([listing], _MINIMAL_CFG)
        self.assertEqual(
            result[0]["business_type"],
            "cleaning service",
            msg="business_type should be filled from extractor return value",
        )
        self.assertEqual(
            result[0]["cash_flow_annual"],
            45000,
            msg="cash_flow_annual should be filled from extractor return value",
        )

    @patch("field_extract.extract_fields_from_description")
    def test_extractor_returning_empty_dict_does_not_crash(self, mock_extract):
        mock_extract.return_value = {}
        listing = self._make_listing(needs_extraction=True)
        result = enrich_listings([listing], _MINIMAL_CFG)
        self.assertEqual(
            len(result),
            1,
            msg="enrich_listings must not crash when extractor returns empty dict",
        )
        self.assertEqual(
            result[0]["business_type"],
            "",
            msg="When extractor returns {}, listing fields should remain unchanged",
        )

    @patch("field_extract.extract_fields_from_description")
    def test_returns_same_number_of_items_as_input(self, mock_extract):
        mock_extract.return_value = {}
        listings = [
            self._make_listing(needs_extraction=True),
            self._make_listing(needs_extraction=False),
            self._make_listing(needs_extraction=True),
        ]
        result = enrich_listings(listings, _MINIMAL_CFG)
        self.assertEqual(
            len(result),
            3,
            msg="enrich_listings must return the same number of items as the input list",
        )


class TestExtractFieldsFromDescription(unittest.TestCase):
    def _cfg(self):
        return _MINIMAL_CFG

    @patch("config.llm_score_call")
    def test_returns_dict_when_llm_returns_valid_json(self, mock_llm):
        mock_llm.return_value = json.dumps({
            "business_type": "vending route",
            "year_established": 2010,
            "employees": "1",
            "cash_flow_annual": 30000,
            "gross_revenue_annual": 90000,
            "seller_motivation": "retirement",
        })
        description = "Established vending route generating $30k annually. Owner retiring after 15 years."
        result = extract_fields_from_description(description, self._cfg())
        self.assertIsInstance(
            result,
            dict,
            msg="extract_fields_from_description should return a dict when LLM returns valid JSON",
        )
        self.assertEqual(
            result.get("business_type"),
            "vending route",
            msg="Parsed business_type should match what the LLM returned",
        )

    @patch("config.llm_score_call")
    def test_returns_empty_dict_on_invalid_json(self, mock_llm):
        mock_llm.return_value = "This is not JSON at all ¯\\_(ツ)_/¯"
        description = "A solid cleaning business for sale, owner relocating out of state."
        result = extract_fields_from_description(description, self._cfg())
        self.assertEqual(
            result,
            {},
            msg="extract_fields_from_description should return {} (not raise) when LLM returns invalid JSON",
        )

    @patch("config.llm_score_call")
    def test_returns_empty_dict_when_llm_call_raises(self, mock_llm):
        mock_llm.side_effect = RuntimeError("API connection error")
        description = "Profitable restaurant available for acquisition. Owner health reasons."
        result = extract_fields_from_description(description, self._cfg())
        self.assertEqual(
            result,
            {},
            msg="extract_fields_from_description should return {} (not raise) when LLM call raises an exception",
        )

    @patch("config.llm_score_call")
    def test_returns_empty_dict_for_short_description(self, mock_llm):
        short_description = "short"  # fewer than 30 chars
        result = extract_fields_from_description(short_description, self._cfg())
        mock_llm.assert_not_called()
        self.assertEqual(
            result,
            {},
            msg="extract_fields_from_description should return {} without calling LLM when description is < 30 chars",
        )


if __name__ == "__main__":
    unittest.main()
