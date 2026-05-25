"""
field_extract.py — LLM-based field extraction for listings with missing metadata.

Uses the cheapest model available on the configured scoring provider.
Only processes listings where key fields are missing to keep costs low.
"""
from __future__ import annotations

import copy
import json
import re
import time

# Cheapest model per provider — used instead of the full scoring model
_CHEAP_MODELS: dict[str, str] = {
    "anthropic": "claude-haiku-4-5-20251001",
    "openai": "gpt-4o-mini",
    "xai": "grok-3",
    "gemini": "gemini-2.0-flash",
}

_EXTRACT_PROMPT = """Extract structured fields from this business listing description.
Return ONLY a valid JSON object — no markdown, no explanation, nothing else.

{{
  "business_type": "category like laundromat, cleaning service, vending route, restaurant — short phrase or null",
  "year_established": <4-digit integer year or null>,
  "employees": "<count or description like '3 full-time' — string or null>",
  "cash_flow_annual": <annual cash flow in dollars as integer or null>,
  "gross_revenue_annual": <annual gross revenue in dollars as integer or null>,
  "seller_motivation": "<why selling e.g. retirement, health, relocation — short phrase or empty string>"
}}

Description:
{description}
"""


def _needs_extraction(listing: dict) -> bool:
    """True if the listing is missing enough fields to be worth an LLM call."""
    missing = 0
    if not listing.get("business_type"):
        missing += 1
    if listing.get("cash_flow_annual") is None:
        missing += 1
    if listing.get("gross_revenue_annual") is None:
        missing += 1
    if not listing.get("year_established"):
        missing += 1
    return missing >= 2


def _cheap_cfg(cfg: dict) -> dict:
    """Return a copy of cfg with the scoring model swapped to the cheapest available."""
    c = copy.deepcopy(cfg)
    provider = c["scoring"]["provider"]
    if provider in _CHEAP_MODELS:
        c["scoring"]["model"] = _CHEAP_MODELS[provider]
    return c


def extract_fields_from_description(description: str, cfg: dict) -> dict:
    """
    Call the LLM to extract structured fields from a listing description.
    Returns a dict with extracted values (may be null/empty). Never raises.
    """
    from config import llm_score_call
    if not description or len(description.strip()) < 30:
        return {}
    try:
        prompt = _EXTRACT_PROMPT.format(description=description[:1500])
        raw = llm_score_call(prompt, cfg=_cheap_cfg(cfg), max_tokens=200)
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())
    except (json.JSONDecodeError, Exception):
        return {}


def _merge_extracted(listing: dict, extracted: dict) -> dict:
    """Fill missing listing fields with extracted values. Never overwrites existing data."""
    result = dict(listing)
    for field, value in extracted.items():
        if value is None or value == "":
            continue
        existing = result.get(field)
        if existing is None or existing == "" or existing == []:
            result[field] = value
    return result


def enrich_listings(listings: list[dict], cfg: dict, verbose: bool = False) -> list[dict]:
    """
    Run LLM field extraction on listings that are missing key metadata.
    Returns a new list — input is not mutated.
    """
    results = []
    candidates = [l for l in listings if _needs_extraction(l)]
    if verbose and candidates:
        print(f"  [FieldExtract] Enriching {len(candidates)}/{len(listings)} listings with Haiku...")

    for listing in listings:
        if not _needs_extraction(listing):
            results.append(listing)
            continue
        description = listing.get("description", "")
        extracted = extract_fields_from_description(description, cfg)
        results.append(_merge_extracted(listing, extracted))
        time.sleep(0.05)  # avoid burst rate limits

    return results
