import unittest
from unittest.mock import patch

from listing_utils import assumed_down_payment, partition_scoreable, scoreable_listing
from research import build_scoring_prompt, deep_dive, market_enrich


class ScoringGuardTests(unittest.TestCase):
    def test_string_prices_do_not_crash_market_enrichment(self):
        context = market_enrich(None, {
            "business_type": "laundromat",
            "location": "Philadelphia",
            "asking_price": "$180,000",
            "cash_flow_annual": "not stated",
        })
        self.assertIn("skipped", context)

    def test_numeric_strings_are_formatted_before_the_market_call(self):
        with patch("research.grok_call", return_value="market ok") as grok_call:
            context = market_enrich(object(), {
                "business_type": "laundromat",
                "location": "Philadelphia",
                "asking_price": "$180,000",
                "cash_flow_annual": "72000",
            })
        self.assertEqual(context, "market ok")
        prompt = grok_call.call_args.args[1]
        self.assertIn("$180,000", prompt)
        self.assertIn("$72,000", prompt)

    def test_down_payment_is_the_same_number_in_the_prompt(self):
        self.assertEqual(assumed_down_payment(250000), 50000)
        self.assertEqual(assumed_down_payment(40000), 40000)
        prompt = build_scoring_prompt(
            {"business_name": "Route", "business_type": "vending", "source_url": "https://example.com/a"},
            "framework",
            "market",
            budget=40000,
        )
        self.assertNotIn("flexible", prompt)
        self.assertIn("$40,000", prompt)
        self.assertIn('"down_payment": 40000', prompt)

    def test_deep_dive_accepts_string_money(self):
        with patch("research.grok_call", return_value="brief") as grok_call:
            brief = deep_dive(object(), {
                "business_name": "Route",
                "asking_price_usd": "$90,000",
                "extracted_financials": {"cash_flow_annual": "30000"},
            })
        self.assertEqual(brief, "brief")
        self.assertIn("$90,000", grok_call.call_args.args[1])

    def test_only_real_urls_with_a_price_are_scored(self):
        listings = [
            {"source_url": "https://example.com/real", "asking_price": "$150,000"},
            {"source_url": "estimated", "asking_price": 90000},
            {"source_url": "", "asking_price": 120000},
            {"source_url": "unknown", "asking_price": "80000"},
            {"source_url": "https://example.com/no-price", "asking_price": None},
        ]
        ready, skipped = partition_scoreable(listings)
        self.assertEqual(len(ready), 1)
        self.assertTrue(scoreable_listing(ready[0]))
        self.assertEqual(len(skipped), 4)
