"""ExitAdviser URL builder for Grok-backed extraction."""
from __future__ import annotations

from source_adapters.parsing import parse_listing_cards


def build_urls(location: str, max_price: int, min_price: int = 0) -> list[tuple[str, str]]:
    price_param = f"&max_price={max_price}" if max_price else ""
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
            "ExitAdviser-Philadelphia",
            f"https://exitadviser.com/businesses-for-sale?state=PA&city=Philadelphia{price_param}",
        ))
    urls.extend([
        ("ExitAdviser-PA", f"https://exitadviser.com/businesses-for-sale?state=PA{price_param}"),
        ("ExitAdviser-PA-retiring", f"https://exitadviser.com/businesses-for-sale?state=PA&q=retiring{price_param}"),
    ])
    return urls


def parse_listings(html: str, source_url: str, label: str = "ExitAdviser") -> list[dict]:
    return parse_listing_cards(
        html=html,
        base_url=source_url,
        source=label,
        card_selectors=[
            ".listing-card",
            ".business-card",
            ".listing",
            ".result",
            "article",
            "li",
        ],
        title_selectors=[
            ".listing-title",
            ".business-name",
            "h3",
            "h2",
            "a",
        ],
        price_selectors=[
            ".price",
            ".asking-price",
            ".listing-price",
            ".financials",
        ],
        location_selectors=[
            ".location",
            ".city-state",
        ],
        description_selectors=[
            ".description",
            ".summary",
            ".teaser",
            "p",
        ],
        link_selectors=[
            "a[href*='businesses-for-sale']",
            "a[href*='listing']",
            "a[href]",
        ],
    )
