"""BusinessesForSale.com URL builder for Grok-backed extraction."""
from __future__ import annotations

from source_adapters.parsing import parse_listing_cards


def build_urls(location: str, max_price: int, min_price: int = 0) -> list[tuple[str, str]]:
    loc_lower = location.lower()
    is_statewide = (
        "pennsylvania" in loc_lower or loc_lower.strip() in {"pa", "statewide"}
    ) and "," not in loc_lower
    is_phillyish = any(
        x in loc_lower for x in ("philadelphia", "philly", "south jersey", "delaware valley")
    )

    urls: list[tuple[str, str]] = []
    if is_statewide or is_phillyish:
        urls.append((
            "BusinessesForSale-Philadelphia",
            "https://www.businessesforsale.com/us/search/businesses-for-sale/in-philadelphia-pa",
        ))
    urls.extend([
        ("BusinessesForSale-PA", "https://www.businessesforsale.com/us/search/businesses-for-sale/in-pennsylvania"),
        ("BusinessesForSale-PA-p2", "https://www.businessesforsale.com/us/search/businesses-for-sale/in-pennsylvania?page=2"),
        ("BusinessesForSale-PA-p3", "https://www.businessesforsale.com/us/search/businesses-for-sale/in-pennsylvania?page=3"),
    ])
    return urls


def parse_listings(html: str, source_url: str, label: str = "BusinessesForSale") -> list[dict]:
    return parse_listing_cards(
        html=html,
        base_url=source_url,
        source=label,
        card_selectors=[
            ".listing-card",
            ".business-listing",
            ".search-result",
            ".result-item",
            "article",
            "li",
        ],
        title_selectors=[
            ".listing-title",
            ".business-title",
            "h3",
            "h2",
            "a",
        ],
        price_selectors=[
            ".asking-price",
            ".price",
            ".listing-price",
            ".financials",
        ],
        location_selectors=[
            ".location",
            ".city-state",
            ".listing-location",
        ],
        description_selectors=[
            ".description",
            ".summary",
            ".listing-summary",
            "p",
        ],
        link_selectors=[
            "a[href*='businesses-for-sale']",
            "a[href*='business-for-sale']",
            "a[href]",
        ],
    )
