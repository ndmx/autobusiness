"""Tests for parse_listing_cards() in source_adapters/parsing.py."""

import unittest

from source_adapters.parsing import parse_listing_cards


# Shared selectors mirroring a generic adapter (similar to bizbuysell / bizquest)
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


class TestParseListingCards(unittest.TestCase):

    def test_well_formed_card_returns_one_listing_with_correct_fields(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Established Deli Shop</h3></div>
          <span class="price">$175,000</span>
          <span class="location">Philadelphia, PA</span>
          <a href="https://www.example.com/business/456">View listing</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 1,
            msg=f"Expected exactly 1 listing from a well-formed card but got {len(results)}",
        )
        listing = results[0]
        self.assertEqual(
            listing["business_name"], "Established Deli Shop",
            msg=f"Expected business_name='Established Deli Shop' but got {listing['business_name']!r}",
        )
        self.assertEqual(
            listing["asking_price"], 175000,
            msg=f"Expected asking_price=175000 but got {listing['asking_price']!r}",
        )
        self.assertEqual(
            listing["location"], "Philadelphia, PA",
            msg=f"Expected location='Philadelphia, PA' but got {listing['location']!r}",
        )
        self.assertIn(
            "/business/456", listing["source_url"],
            msg=f"Expected source_url to contain '/business/456' but got {listing['source_url']!r}",
        )

    def test_price_text_125000_parses_to_integer_125000(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Coin Laundry Route</h3></div>
          <span class="price">$125,000</span>
          <span class="location">Bucks County, PA</span>
          <a href="/business/999">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 1,
            msg="Expected exactly 1 listing from this card",
        )
        asking = results[0]["asking_price"]
        self.assertIsNotNone(
            asking,
            msg="Expected asking_price to be 125000 (an integer) but got None",
        )
        self.assertIsInstance(
            asking, int,
            msg=f"Expected asking_price to be an int but got {type(asking).__name__}: {asking!r}",
        )
        self.assertEqual(
            asking, 125000,
            msg=f"Expected asking_price=125000 but got {asking!r}",
        )

    def test_cash_flow_label_in_body_text_parses_to_45000(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Cleaning Service Business</h3></div>
          <span class="price">$200,000</span>
          <span class="location">Chester County, PA</span>
          <p>Cash Flow: $45,000 annually. Great opportunity.</p>
          <a href="/business/777">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 1,
            msg="Expected exactly 1 listing from this card",
        )
        cf = results[0]["cash_flow_annual"]
        self.assertEqual(
            cf, 45000,
            msg=f"Expected cash_flow_annual=45000 from 'Cash Flow: $45,000' but got {cf!r}",
        )

    def test_retiring_keyword_sets_seller_motivation(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Hardware Store</h3></div>
          <span class="price">$220,000</span>
          <span class="location">Lancaster, PA</span>
          <p>Owner is retiring after 25 years. Motivated to sell quickly.</p>
          <a href="/business/888">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 1,
            msg="Expected exactly 1 listing from this card",
        )
        motivation = results[0]["seller_motivation"]
        self.assertTrue(
            motivation and len(motivation) > 0,
            msg=f"Expected seller_motivation to be a non-empty string when 'retiring' appears in card text but got {motivation!r}",
        )

    def test_title_shorter_than_4_chars_is_filtered_out(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>AC</h3></div>
          <span class="price">$100,000</span>
          <span class="location">Pittsburgh, PA</span>
          <a href="/business/000">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 0,
            msg=f"Expected 0 listings when title is shorter than 4 chars ('AC') but got {len(results)}",
        )

    def test_empty_html_returns_empty_list_without_raising(self):
        try:
            results = parse("")
        except Exception as exc:
            self.fail(
                f"Expected parse('') to return [] without raising but got {type(exc).__name__}: {exc}"
            )
        self.assertEqual(
            results, [],
            msg=f"Expected empty HTML to return [] but got {results!r}",
        )

    def test_two_cards_in_same_html_return_two_listings(self):
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>First Business</h3></div>
          <span class="price">$100,000</span>
          <span class="location">Philadelphia, PA</span>
          <a href="/business/001">details</a>
        </div>
        <div class="listing-card">
          <div class="listing-title"><h3>Second Business</h3></div>
          <span class="price">$150,000</span>
          <span class="location">Pittsburgh, PA</span>
          <a href="/business/002">details</a>
        </div>
        """
        results = parse(html)
        self.assertEqual(
            len(results), 2,
            msg=f"Expected exactly 2 listings from two cards in the same HTML but got {len(results)}",
        )

    def test_relative_href_resolved_against_base_url(self):
        base = "https://www.example.com/listings/"
        html = """
        <div class="listing-card">
          <div class="listing-title"><h3>Vending Route PA</h3></div>
          <span class="price">$80,000</span>
          <span class="location">Allentown, PA</span>
          <a href="/business/123">details</a>
        </div>
        """
        results = parse(html, base_url=base)
        self.assertEqual(
            len(results), 1,
            msg="Expected exactly 1 listing from this card",
        )
        source_url = results[0]["source_url"]
        self.assertTrue(
            source_url.startswith("https://www.example.com"),
            msg=f"Expected relative href '/business/123' to be resolved to an absolute URL starting with 'https://www.example.com' but got {source_url!r}",
        )
        self.assertIn(
            "/business/123", source_url,
            msg=f"Expected resolved URL to contain '/business/123' but got {source_url!r}",
        )


if __name__ == "__main__":
    unittest.main()
