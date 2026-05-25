"""Tests for stale listing detection at card-level and normalize-level."""

import unittest

from source_adapters.parsing import is_stale_listing, parse_listing_cards
from scraper import normalize_listings


# ---------------------------------------------------------------------------
# Shared parse helper (mirrors test_parsing.py style)
# ---------------------------------------------------------------------------

CARD_SELECTORS = [".listing-card", "article", "li"]
TITLE_SELECTORS = [".listing-title h3", ".listing-title", "h3", "h2", "a"]
PRICE_SELECTORS = [".price", ".asking-price", ".financials"]
LOCATION_SELECTORS = [".location", ".city-state"]
DESCRIPTION_SELECTORS = [".description", ".summary", "p"]
LINK_SELECTORS = ["a[href*='business']", "a[href]"]
BASE_URL = "https://www.example.com"
SOURCE = "TestSource"


def parse(html: str, base_url: str = BASE_URL) -> list[dict]:
    return parse_listing_cards(
        html=html,
        base_url=base_url,
        source=SOURCE,
        card_selectors=CARD_SELECTORS,
        title_selectors=TITLE_SELECTORS,
        price_selectors=PRICE_SELECTORS,
        location_selectors=LOCATION_SELECTORS,
        description_selectors=DESCRIPTION_SELECTORS,
        link_selectors=LINK_SELECTORS,
    )


# ---------------------------------------------------------------------------
# Minimal valid listing factory for normalize_listings() tests
# ---------------------------------------------------------------------------

def _listing(**overrides) -> dict:
    base = {
        "business_name": "Laundromat for Sale",
        "business_type": "laundry",
        "asking_price": 150000,
        "location": "Philadelphia, PA",
        "cash_flow_annual": 40000,
        "gross_revenue_annual": 120000,
        "year_established": None,
        "employees": "",
        "description": "Established laundromat with loyal customers.",
        "seller_motivation": "owner retiring",
        "source_url": "https://example.com/listing/1",
        "listing_date": "",
        "_source": "test",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# Tests for is_stale_listing()
# ---------------------------------------------------------------------------

class TestIsStaleListingSignals(unittest.TestCase):

    def test_business_sold_no_longer_available_is_stale(self):
        self.assertTrue(
            is_stale_listing("Business sold - no longer available"),
            msg="Expected True for text containing 'sold' and 'no longer available'",
        )

    def test_under_contract_deal_pending_is_stale(self):
        self.assertTrue(
            is_stale_listing("Under contract - deal pending"),
            msg="Expected True for text containing 'under contract'",
        )

    def test_listing_expired_is_stale_case_insensitive(self):
        self.assertTrue(
            is_stale_listing("Listing Expired"),
            msg="Expected True for 'Listing Expired' (mixed case — check is case-insensitive)",
        )

    def test_sold_uppercase_is_stale(self):
        self.assertTrue(
            is_stale_listing("SOLD"),
            msg="Expected True for uppercase 'SOLD'",
        )

    def test_active_laundromat_listing_is_not_stale(self):
        self.assertFalse(
            is_stale_listing("Established laundromat for sale, owner retiring"),
            msg="Expected False for a normal active listing text",
        )

    def test_route_business_is_not_stale(self):
        self.assertFalse(
            is_stale_listing("Route business with $45k cash flow"),
            msg="Expected False for a normal route business description",
        )

    def test_empty_string_is_not_stale(self):
        self.assertFalse(
            is_stale_listing(""),
            msg="Expected False for an empty string",
        )


# ---------------------------------------------------------------------------
# Tests for parse_listing_cards() staleness filtering
# ---------------------------------------------------------------------------

class TestParseListingCardsStaleFilter(unittest.TestCase):

    def test_card_with_sold_in_text_is_excluded(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Downtown Deli SOLD</h3></div>
          <span class="price">$120,000</span>
          <span class="location">Philadelphia, PA</span>
          <p>This business has been SOLD. No longer available.</p>
          <a href="/business/101">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 0,
            msg=f"Expected 0 listings when card text contains 'SOLD' but got {len(results)}",
        )

    def test_card_with_under_contract_badge_is_excluded(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Neighborhood Bakery</h3></div>
          <span class="badge">Under Contract</span>
          <span class="price">$95,000</span>
          <span class="location">Lancaster, PA</span>
          <a href="/business/202">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 0,
            msg=f"Expected 0 listings when card contains 'Under Contract' badge but got {len(results)}",
        )

    def test_card_with_no_stale_signals_is_included(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Profitable Pizza Shop</h3></div>
          <span class="price">$175,000</span>
          <span class="location">Allentown, PA</span>
          <p>Owner retiring. Great recurring customer base.</p>
          <a href="/business/303">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 1,
            msg=f"Expected 1 listing for an active card with no stale signals but got {len(results)}",
        )
        self.assertEqual(
            results[0]["business_name"], "Profitable Pizza Shop",
            msg=f"Expected business_name='Profitable Pizza Shop' but got {results[0]['business_name']!r}",
        )

    def test_mixed_cards_only_non_stale_returned(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Car Wash Business SOLD</h3></div>
          <span class="price">$200,000</span>
          <span class="location">Pittsburgh, PA</span>
          <p>Business sold - deal closed.</p>
          <a href="/business/401">details</a>
        </div>
        <div class="listing-card">
          <div class="listing-title"><h3>Active Vending Route</h3></div>
          <span class="price">$85,000</span>
          <span class="location">Chester County, PA</span>
          <p>Profitable vending route, 45 stops, great cash flow.</p>
          <a href="/business/402">details</a>
        </div>
        <div class="listing-card">
          <div class="listing-title"><h3>Listing Expired Cleaning Biz</h3></div>
          <span class="price">$60,000</span>
          <span class="location">Bucks County, PA</span>
          <a href="/business/403">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 1,
            msg=f"Expected exactly 1 non-stale listing from 3 cards (2 stale, 1 active) but got {len(results)}",
        )
        self.assertEqual(
            results[0]["business_name"], "Active Vending Route",
            msg=f"Expected the surviving listing to be 'Active Vending Route' but got {results[0]['business_name']!r}",
        )


# ---------------------------------------------------------------------------
# Tests for normalize_listings() stale filter
# ---------------------------------------------------------------------------

class TestNormalizeListingsStaleFilter(unittest.TestCase):

    def test_description_containing_business_sold_is_filtered(self):
        listings = [_listing(description="This business sold last month, no longer available.")]
        result = normalize_listings(listings)
        self.assertEqual(
            len(result), 0,
            msg="Expected listing with 'business sold' in description to be filtered out",
        )

    def test_business_name_containing_sold_prefix_is_filtered(self):
        listings = [_listing(business_name="Sold - Downtown Pizza Shop", description="Deal is closed.")]
        result = normalize_listings(listings)
        self.assertEqual(
            len(result), 0,
            msg="Expected listing with 'Sold -' in business_name to be filtered out",
        )

    def test_valid_listing_with_no_stale_signals_passes_through(self):
        listings = [_listing()]
        result = normalize_listings(listings)
        self.assertEqual(
            len(result), 1,
            msg="Expected a valid active listing to pass through normalize_listings unchanged",
        )
        self.assertEqual(
            result[0]["business_name"], "Laundromat for Sale",
            msg=f"Expected business_name='Laundromat for Sale' but got {result[0]['business_name']!r}",
        )

    def test_placeholder_name_removed_by_placeholder_check_not_stale_check(self):
        """A listing named 'string' should be removed by the placeholder check, not the stale check.

        Verifying this behaviorally: the placeholder filter runs before stale, so the
        listing is gone regardless — but we confirm the placeholder filter is still effective
        even when description contains no stale signals.
        """
        listings = [
            _listing(business_name="string", description="A perfectly normal description with no stale signals."),
        ]
        result = normalize_listings(listings)
        self.assertEqual(
            len(result), 0,
            msg="Expected placeholder name 'string' to be removed (by placeholder check)",
        )

    def test_stale_filter_does_not_remove_sale_related_active_listings(self):
        """A listing that mentions 'for sale' should NOT be caught by the stale filter."""
        listings = [_listing(
            business_name="Coin Laundry For Sale",
            description="Great laundromat for sale in Chester County, steady cash flow.",
        )]
        result = normalize_listings(listings)
        self.assertEqual(
            len(result), 1,
            msg="Expected 'for sale' in name/description not to trigger the stale filter",
        )


if __name__ == "__main__":
    unittest.main()
