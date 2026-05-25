# autobiz — Project Wiki

> Autonomous business listing discovery, scoring, and ranking — Philadelphia-first, PA-wide.

---

## Table of Contents

1. [What autobiz does](#what-autobiz-does)
2. [System architecture](#system-architecture)
3. [Data flow](#data-flow)
4. [Entry points](#entry-points)
5. [Module reference](#module-reference)
6. [Source adapters](#source-adapters)
7. [External endpoints](#external-endpoints)
8. [Dashboard API routes](#dashboard-api-routes)
9. [Configuration](#configuration)
10. [Run artifacts](#run-artifacts)
11. [The proxy / Grok scrape layer](#the-proxy--grok-scrape-layer)
12. [Scoring model](#scoring-model)
13. [Cross-run memory](#cross-run-memory)
14. [Testing](#testing)

---

## What autobiz does

autobiz finds small businesses for sale in Pennsylvania (Philadelphia-first), filters them by asking price, scores each listing with an LLM, and ranks them from strongest to weakest acquisition candidate. It runs either fully autonomously via Grok web search or against a pre-scraped JSON file.

The target deal thesis: ~$50k down, seller carries a note, cash flow services the debt. The scoring framework in `program.md` encodes this entire thesis and is passed verbatim to Claude.

---

## System architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                          app.py (Flask)                          │
│   /dashboard  /settings  /jobs/*  /data/*  /status  /test-key  │
└────────────┬────────────────────────────────────────────────────┘
             │ triggers via HTTP POST
             ▼
┌─────────────────────────────────────────────────────────────────┐
│                        run_jobs.py                               │
│   background subprocess manager — scrape jobs + score jobs       │
└────┬───────────────────────────┬────────────────────────────────┘
     │ launches                  │ launches
     ▼                           ▼
┌──────────────┐        ┌─────────────────────────────────────────┐
│  scraper.py  │        │                 agent.py                 │
│              │        │   Orchestrator                           │
│  Craigslist  │        │   ├── SearchAgent × N  (Grok web search) │
│  + Playwright│        │   ├── ScoringAgent × M (Claude)          │
│  + Grok-     │        │   ├── DeepDiveAgent    (Grok)            │
│  proxied     │        │   └── GitAgent         (git commit/tag)  │
│  adapters    │        └──────────────┬──────────────────────────┘
└──────┬───────┘                       │
       │                               │ reads / writes
       │ writes                        ▼
       ▼                        runs/<timestamp>/
  scrapes/                        discovered.json
  <timestamp>_<slug>.json         scored.json
  <timestamp>_<slug>.csv          deep_dives.json
                                  report.txt
  custom_data/          ◄─────── dashboard.html
  (user-supplied files)           meta.json
```

---

## Data flow

### Scrape path (scraper.py)

```
config.json / env  →  config.py  →  scraper.py
                                       │
              ┌────────────────────────┤
              ▼                        ▼
  craigslist.py               grok_pages.py
  (direct HTTP)                    │
  → BeautifulSoup             ┌────┴─────────────────────────────┐
  → index pages               │                                  │
  → detail pages         direct_scrape_url()              grok_scrape_url()
  → Haiku field              │                            (xai_sdk live browse)
    extraction           ┌───┴─── step 1: requests ──────────────────────┐
                         │    step 2: browser.py (Playwright)             │
                         │    step 3: return [] → caller uses Grok        │
                         └───────────────────────────────────────────────┘
                              │
                         parsing.py  (parse_listing_cards + stale filter)
                              │
                         bizbuysell.py / businessbroker.py /
                         bizquest.py (pages 1–6) /
                         dealstream.py (pages 1–6) /
                         businessesforsale.py /
                         exitadviser.py
                              │
                         field_extract.py  ← Haiku cheap LLM pass
                         (fills missing business_type, year, employees,
                          cash_flow, gross_revenue from description text)
                              │
                    dedupe.py → listing_utils.py → proximity.py
                              │
                    scrapes/<timestamp>_<slug>.json / .csv
```

### Agent/scoring path (agent.py)

```
scrapes/<timestamp>.json  (or Grok autonomous search)
        │
        ▼
   discover_listings()   [research.py, via Grok]
   Discovery cap: 25 listings per round (raised from 10)
        │
   deduplicate()  [dedupe.py]
        │
   filter_and_rank_listings()  [listing_utils.py]
        │
  ┌─────────────────────────────────────────┐
  │  Parallel ScoringAgents (ThreadPool)    │
  │    market_enrich()  [Grok]              │
  │    build_scoring_prompt()  [research.py]│
  │    llm_score_call()  [config.py→Claude] │
  │    compute_weighted_score()             │
  └─────────────────────────────────────────┘
        │
   apply_hard_rules()   [agent.py]
        │
   verify_listings()   [Grok URL check]
        │
   deep_dive()   [research.py, Grok]
        │
   render_agent_report() + render_html_report()  [reporting.py]
        │
   runs/<timestamp>/  +  git commit  +  git tag (if A-tier)
```

### ETL / data management path (etl.py → dashboard)

```
list_data_files() scans 4 sources in priority order:
  1. scrapes/          → source_dir="scrapes"  (versioned scrape outputs)
  2. custom_data/      → source_dir="custom"   (user-dropped files)
  3. data_* in root    → source_dir="project"  (legacy files)
  4. data_uploads/     → source_dir="uploads"  (dashboard-uploaded files)

Each file dict carries a source_dir field used to render
colored badges in the Data Sources panel.
```

---

## Entry points

| Script | Purpose | Key flags |
|---|---|---|
| `scraper.py` | Pull raw listings from all sources | `--location`, `--budget`, `--min-budget`, `--no-grok`, `--no-craigslist`, `--no-field-extract` |
| `agent.py` | Full research + scoring pipeline | `--from-json`, `--rounds`, `--scoring-workers`, `--verify-top`, `--no-deep-dive`, `--no-commit` |
| `analyze.py` | Score an existing CSV (legacy) | `--csv`, `--top`, `--tier`, `--output`, `--report` |
| `research.py` | Standalone Grok search loop | `--rounds`, `--type`, `--location`, `--budget` |
| `app.py` | Flask dashboard + settings UI | `PORT=7860`, `AUTOBIZ_NO_BROWSER=1` |

---

## Module reference

### `config.py`
Central config loader. Reads `config.json` first, then `env/.env`, then shell env vars.

Key exports:
- `load_config()` → merged config dict
- `save_config(data)` → writes `config.json`
- `get_research_client(cfg)` → `XaiClient` (xAI/Grok)
- `get_scoring_client(cfg)` → `(provider_str, client)` supporting Anthropic, OpenAI, xAI, Gemini, or any OpenAI-compatible local provider
- `llm_score_call(prompt, cfg)` → provider-agnostic LLM call with retry
- `test_connection(provider, model, api_key)` → used by `/test-key` endpoint
- `resolve_api_key(provider, stored_key)` → key resolution with env fallback

### `scraper.py`
Orchestrates multi-source listing collection for a given location and price range.

Flow: Craigslist direct scrape → Grok-proxied adapters (requests → Playwright → Grok) → `normalize_listings()` → stale filter → `filter_by_budget()` → `enrich_listings()` (Haiku field extraction) → timestamped JSON + CSV output in `scrapes/`.

Key functions:
- `normalize_listings(listings)` — strips placeholder junk, runs stale filter, adds proximity fields, dedupes
- `filter_by_budget(listings, min, max)` — applies price filter and re-ranks
- `write_csv()` / `write_json()` — output writers

Key flags:
- `--no-field-extract` — skip the Haiku enrichment pass (faster, less accurate)

### `field_extract.py`
Cheap LLM pre-extraction pass that fills missing structured fields from free-text descriptions before expensive Claude scoring.

Key exports:
- `enrich_listings(listings, cfg, verbose=False)` — main entry point; iterates listings, calls extraction for those missing 2+ fields, merges results
- `extract_fields_from_description(description, cfg)` — calls `llm_score_call` with a cheap model (Haiku/gpt-4o-mini/grok-3/flash), returns `{}` on any error
- `_needs_extraction(listing)` — returns True if 2+ of: `business_type`, `cash_flow_annual`, `gross_revenue_annual`, `year_established` are missing
- `_merge_extracted(listing, extracted)` — never overwrites existing data; returns a copy

Uses the cheapest available model per provider:

| Provider | Model |
|---|---|
| anthropic | `claude-haiku-4-5-20251001` |
| openai | `gpt-4o-mini` |
| xai | `grok-3` |
| gemini | `gemini-2.0-flash` |

### `agent.py`
The orchestrator. Runs in phases: Discovery → Scoring → Verification → Deep Dive → Report → Git commit.

Key functions:
- `orchestrate(...)` — main pipeline
- `apply_hard_rules(results)` — post-LLM score caps (margin sanity, owner-only cap, estimated listing cap, missing cash flow cap)
- `verify_listings(grok, results, top_n)` — Grok URL verification of top candidates
- `build_search_queries_with_context(...)` — context-aware query builder using cross-run memory
- `git_commit_run(run_dir, message)` — stages and commits a run directory
- `scoring_agent(...)` / `search_agent(...)` — thread workers

### `research.py`
Lower-level Grok interaction and scoring logic. Both `agent.py` and `analyze.py` import from here.

Key exports:
- `discover_listings(grok, query)` — Grok web search → structured listing list (cap: 25 per round)
- `build_scoring_prompt(business, program, market_context, budget)` — builds the Claude scoring prompt
- `build_search_queries(location, budget, min_budget)` — generates search queries, including 2 Facebook Marketplace queries
- `compute_weighted_score(scores)` — applies the scoring weights
- `score_to_tier(score)` — maps 0–100 to A/B/C/D
- `deep_dive(grok, candidate)` — Grok due diligence on a single listing
- `market_enrich(grok, business)` — adds market context before scoring
- `grok_call(grok, prompt)` — unified xai_sdk chat wrapper
- `deduplicate(listings)` — cross-source dedup

### `dedupe.py`
Fuzzy cross-source deduplication. Normalizes names, uses token overlap to detect cross-site duplicates, merges higher-confidence data from duplicates before dropping them.

### `listing_utils.py`
Shared helpers:
- `financial_confidence(listing)` — returns `{score, level, provenance}` for a listing
- `financial_value_present(v)` — truthy check for financial fields
- `add_proximity_fields(item)` / `assign_proximity_ranks(listings)` — called during normalization
- `filter_and_rank_listings(listings, min, max)` — price filter + proximity sort used by agent.py
- `enrich_listing_for_philly(item)` — adds Philly distance fields to agent pipeline items
- `source_breakdown(listings)` / `proximity_breakdown(listings)` — summary stats

### `proximity.py`
Approximate distance-to-Philadelphia enrichment. Assigns:
- `distance_to_philly_miles`
- `proximity_bucket` (city / near / suburbs / regional / statewide)
- `proximity_rank`

Uses a hardcoded county/city lookup table — no external geo API calls. The `assign_proximity_ranks()` sort key uses `_coerce_distance()` to safely convert string distances to int before sorting.

### `reporting.py`
Text and HTML report rendering:
- `render_agent_report(results, deep_dives, budget)` → terminal report string
- `render_html_report(results, budget, title)` → standalone `dashboard.html`

### `dashboard_data.py`
Shared data shaping for the Flask dashboard template. Reads scored run JSON and formats it for the Jinja template. Includes `tier_a`, `tier_b`, `tier_c`, `tier_d` counts in the summary dict for the tier tile display.

### `etl.py`
Data management helpers:
- `list_data_files()` — scans 4 source directories in order: `scrapes/` → `custom_data/` → project-root `data_*` → `data_uploads/`. Each file dict carries a `source_dir` field (`"scrapes"`, `"custom"`, `"project"`, `"uploads"`).
- `combine_sources(file_ids)` — merges multiple data files into `raw_source.json`
- `delete_data_file(file_id)` — safe delete within project directory
- `raw_source_status()` — info about `raw_source.json`

`custom_data/` is created at import time if it doesn't exist.

### `run_jobs.py`
Background subprocess manager for dashboard-triggered jobs. Maintains a thread-safe in-memory job registry with file persistence at `runs/web_jobs/jobs.json`. Launches `scraper.py` and `agent.py` as subprocesses, streams stdout to per-job log files, monitors exit codes, recovers interrupted jobs on restart.

Scrape jobs write to timestamped paths: `scrapes/<YYYY-MM-DD_HHMMSS>_<location-slug>.json` and `.csv`. The subprocess environment includes `GRPC_ENABLE_FORK_SUPPORT=true` and `GRPC_VERBOSITY=ERROR` to suppress gRPC fork warnings from the xai_sdk gRPC threads in the parent Flask process.

### `app.py`
Flask web app. Serves the dashboard, settings page, and job control endpoints. Auto-opens browser on start (disable with `AUTOBIZ_NO_BROWSER=1`).

---

## Source adapters

All adapters live in `source_adapters/` and share the same interface:

```python
build_urls(location, max_price, min_price) -> list[tuple[label, url]]
parse_listings(html, source_url, label) -> list[dict]
```

| Adapter | Target site | Notes |
|---|---|---|
| `craigslist.py` | `*.craigslist.org/search/bfs` | Direct HTTP scrape. Fetches index + detail pages. Keyword filter for non-business posts. |
| `bizbuysell.py` | `bizbuysell.com` | Builds ~10 PA-specific URLs. Direct scrape → Playwright → Grok fallback. |
| `businessbroker.py` | `businessbroker.net` | Builds Philly + PA pages 1–7. Direct scrape → Playwright → Grok fallback. |
| `bizquest.py` | `bizquest.com` | Pages 1–6 via `?PageNumber=N`. Direct scrape → Playwright → Grok fallback. |
| `dealstream.py` | `dealstream.com` | Pages 1–6. Direct scrape → Playwright → Grok fallback. |
| `businessesforsale.py` | `businessesforsale.com` | 3–4 PA URLs. Direct scrape → Playwright → Grok fallback. |
| `exitadviser.py` | `exitadviser.com` | 2–3 PA URLs with `max_price` injection. Direct scrape → Playwright → Grok fallback. |
| `browser.py` | — | Playwright headless Chromium fetch. Used as intermediate step before Grok fallback. |
| `parsing.py` | — | Shared `parse_listing_cards()` used by all HTML parsers. Includes stale listing filter. |
| `grok_pages.py` | Orchestrates all non-CL adapters | `direct_scrape_url()` → Playwright → `grok_scrape_url()`. Also adds LoopNet-PA, PennBBA-PA, Sunbelt-PA, and Murphy-PA as Grok-only sources. |

---

## External endpoints

These are the live URLs the system hits:

### Craigslist (direct HTTP)

```
https://{subdomain}.craigslist.org/search/bfs?min_price=N&max_price=N&query=business
https://{subdomain}.craigslist.org/{listing-path}   ← detail page
```

Subdomains for Pennsylvania: `philadelphia`, `pittsburgh`, `allentown`, `harrisburg`, `lancaster`, `reading`, `scranton`, `pennstate`, `poconos`, `williamsport`, `york`, `southjersey`, `delaware`

### BizBuySell

```
https://www.bizbuysell.com/businesses-for-sale/?q=...&min_price=N&max_price=N
https://www.bizbuysell.com/pennsylvania-businesses-for-sale/?min_price=N&max_price=N&q=...
```

### BusinessBroker.net

```
https://www.businessbroker.net/businesses-for-sale/pennsylvania/?MinPrice=N&MaxPrice=N&Page=N
https://www.businessbroker.net/businesses-for-sale/philadelphia-pennsylvania.aspx?MinPrice=N&MaxPrice=N
```

### BizQuest (pages 1–6)

```
https://www.bizquest.com/businesses-for-sale/...?PageNumber=N
```

### DealStream (pages 1–6)

```
https://www.dealstream.com/search/.../N
```

### BusinessesForSale.com

```
https://www.businessesforsale.com/pennsylvania/businesses-for-sale
https://www.businessesforsale.com/philadelphia/businesses-for-sale
```

### ExitAdviser

```
https://exitadviser.com/buy-a-business?country=US&state=PA&max_price=N
```

### LoopNet (Grok-only, no parser)

```
https://www.loopnet.com/biz/pennsylvania-businesses-for-sale/
```

### PennBBA (Grok-only, no parser)

```
https://www.pennbba.com/buy_a_business.php
```

### Sunbelt Business Advisors (Grok-only, no parser)

```
https://www.sunbeltnetwork.com/listings/?state=PA
```

### Murphy Business (Grok-only, no parser)

```
https://murphybusiness.com/businesses-for-sale/?state=PA
```

### Facebook Marketplace (Grok discovery queries)

Used via Grok web search queries — not direct HTTP. Two queries per run targeting PA business-for-sale listings on Facebook Marketplace.

### xAI / Grok API

```
https://api.x.ai/v1   (via xai_sdk)
Model: grok-4.20-multi-agent-latest
Used for: web search discovery, live page browsing, market enrichment, deep dives, URL verification
```

### Anthropic API (default scoring)

```
https://api.anthropic.com   (via anthropic SDK)
Model: claude-opus-4-6 (default)
Used for: listing scoring
Field extraction: claude-haiku-4-5-20251001
```

### OpenAI-compatible scoring (optional)

```
https://api.openai.com/v1   or custom base_url
Used when scoring provider set to openai, xai, gemini, or local OpenAI-compatible endpoint
```

---

## Dashboard API routes

All routes are on `http://localhost:7860` (default port).

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Redirects to `/dashboard` |
| `GET` | `/dashboard` | Main listing dashboard. `?source=<path>` to load a specific file. |
| `GET` | `/settings` | Settings page (providers, API keys, defaults) |
| `POST` | `/save` | Save settings JSON |
| `POST` | `/test-key` | Test an API key connection. Body: `{provider, model, api_key}` |
| `GET` | `/status` | Current effective config with masked keys |
| `POST` | `/jobs/start-scrape` | Launch a scrape job as background subprocess |
| `POST` | `/jobs/start-score` | Launch a score job. Body: `{source: "<relative path>"}` |
| `GET` | `/jobs/status` | List all jobs with status |
| `GET` | `/jobs/log/<job_id>` | Raw log tail for a job |
| `GET` | `/jobs/artifact?path=<rel>` | Download a run artifact file |
| `GET` | `/data/sources` | List available data files + raw_source status |
| `POST` | `/data/upload` | Upload a CSV or JSON data file |
| `POST` | `/data/delete` | Delete a data file. Body: `{id: "<relative path>"}` |
| `POST` | `/data/combine` | Merge data files into raw_source.json. Body: `{ids: [...]}` |

---

## Configuration

### Priority order (highest wins)

1. `config.json` (written by the settings page)
2. `env/.env` (project-local dotenv)
3. Shell environment variables

### Key env vars

| Var | Purpose |
|---|---|
| `ANTHROPIC_API_KEY` | Scoring when provider=anthropic |
| `XAI_API_KEY` | Research/Grok client |
| `OPENAI_API_KEY` | Scoring when provider=openai |
| `GEMINI_API_KEY` | Scoring when provider=gemini |
| `AUTOBIZ_NO_BROWSER` | Set to `1` to suppress browser auto-open |
| `PORT` | Dashboard port (default: 7860) |
| `GRPC_ENABLE_FORK_SUPPORT` | Set to `true` in subprocess env to suppress gRPC fork warnings |
| `GRPC_VERBOSITY` | Set to `ERROR` in subprocess env to suppress gRPC info-level logs |

API keys are stored in `env/.env` and `config.json` — both are gitignored and never committed. Anyone pulling the repo should supply their own keys via the Settings page or their own `env/.env`.

### config.json structure

```json
{
  "scoring": {
    "provider": "anthropic",
    "model": "claude-opus-4-6",
    "api_key": ""
  },
  "research": {
    "provider": "xai",
    "model": "grok-4.20-multi-agent-latest",
    "api_key": ""
  },
  "defaults": {
    "location": "Pennsylvania",
    "budget_min": 75000,
    "budget_max": 250000
  },
  "providers": []
}
```

---

## Run artifacts

### Scrape outputs (`scrapes/`)

Each `scraper.py` run writes two timestamped files:

```
scrapes/<YYYY-MM-DD_HHMMSS>_<location-slug>.json
scrapes/<YYYY-MM-DD_HHMMSS>_<location-slug>.csv
```

These files are gitignored (runtime data). The dashboard scans `scrapes/` for the newest `.json` by mtime and shows it as a scrape artifact with a link to the matching `.csv`.

### Agent run outputs (`runs/<timestamp>/`)

Each `agent.py` run writes to `runs/<YYYY-MM-DD_HHMMSS>/`:

| File | Contents |
|---|---|
| `discovered.json` | Raw listings after discovery + dedup |
| `scored.json` | Listings with full scoring results |
| `deep_dives.json` | Grok due diligence on top 3 |
| `report.txt` | Terminal-formatted text report |
| `dashboard.html` | Self-contained HTML report |
| `meta.json` | Run stats: counts, timings, tier breakdown, top pick |

### Cross-run state

- `runs/seen.json` — type:location fingerprint counts across runs
- `runs/findings.md` — log of A/B tier findings across runs

### Dashboard job state

- `runs/web_jobs/jobs.json` — persisted job registry (survives Flask restarts; running jobs at shutdown are marked `interrupted`)

### Custom data directory (`custom_data/`)

Drop any `.json` or `.csv` files here to make them available in the Data Sources panel without going through the upload flow. Files in `custom_data/` are tagged `source_dir="custom"` and shown with a blue badge. This directory is gitignored; a `README.md` inside explains usage.

---

## The proxy / Grok scrape layer

This is the part of the system that handles sites which block direct scraping (BizBuySell, BusinessBroker, BizQuest, DealStream, BusinessesForSale, ExitAdviser).

### How it works (3-step fallback)

1. **Direct attempt** (`requests.get()` + Chrome User-Agent): Passed to the adapter's `parse_listings()`. Works when the site serves plain HTML without bot detection.

2. **Playwright browser** (`browser.py`): If direct returns no listings, a headless Chromium instance fetches the page, executes JavaScript, and returns rendered HTML. This handles JS-rendered sites and lighter bot detection without the Grok API cost.

3. **Grok fallback** (`grok_scrape_url()`): If Playwright also returns no listings, the system sends the URL to Grok with a structured prompt. Grok's `grok-4.20-multi-agent-latest` model has native live web access — it browses the URL as a first-party model user, bypassing CAPTCHAs and sophisticated detection. The prompt instructs Grok to check detail pages for cash flow and revenue data in addition to listing cards.

### The GROK_SCRAPE_PROMPT

The Grok scrape prompt in `grok_pages.py` instructs Grok to:
- Browse the given URL using live web access
- Extract a list of structured listing dicts with all standard fields
- Follow detail page links to retrieve cash flow and gross revenue where available
- Return only real businesses with an asking price

### When sites update detection

If direct scraping starts returning empty results:
- Playwright kicks in automatically as step 2 — no code change needed
- If Playwright also fails, Grok takes over as step 3
- If all three steps fail, update `GROK_SCRAPE_PROMPT` in `grok_pages.py` with more specific instructions (mention exact CSS selectors or page structure)
- Adding new CSS selector fallbacks in `parse_listing_cards()` in `parsing.py` fixes HTML parser breakage without touching Grok

### The User-Agent

`craigslist.py` exports `HEADERS` (Chrome 122 on macOS) and it's reused by `grok_pages.py` for all direct HTTP attempts. Craigslist itself doesn't require Playwright or Grok — it serves plain HTML reliably.

---

## Stale listing filter

`parsing.py` maintains a `_STALE_SIGNALS` list of phrases that indicate a listing is no longer active (`"sold"`, `"under contract"`, `"no longer available"`, etc.). The `is_stale_listing(text)` function checks combined name+description against this list.

The stale check runs at two points:
1. **Card-level** in `parse_listing_cards()` — drops cards before they reach normalization
2. **Normalize-level** in `scraper.normalize_listings()` — second pass for anything that slipped through

---

## Scoring model

Scores are 1–5 per dimension, then weighted:

| Dimension | Weight |
|---|---|
| ROI / Payback period | 25% |
| Revenue multiple | 15% |
| Profit margin | 15% |
| Business age | 15% |
| Owner independence | 15% |
| Market position | 10% |
| Red flag penalty | up to −25 |

Final score is 0–100. Tiers: A (80+), B (60–79), C (40–59), D (<40).

The dashboard shows tier breakdown as four tiles (A/B/C/D) when any tier has results.

### Hard rules (post-LLM caps)

Applied in `apply_hard_rules()` after Claude scores, to prevent score inflation:

| Rule | Cap |
|---|---|
| Margin > 2× industry norm | −2 penalty, recomputed score |
| Owner-only (independence ≤ 1) | Score capped at 74 |
| Estimated / unverified listing | Score capped at 79 (B-tier max) |
| Missing cash flow | Score capped at 69 |
| Very low financial confidence (<30) | Score capped at 49 |
| Low financial confidence (30–55) | Score capped at 59–69 depending on cash flow |

---

## Cross-run memory

autobiz maintains state across runs in two files:

**`runs/seen.json`** — tracks how many times each `type:location` combo has been searched. The query builder in `agent.py` steers future queries away from over-explored combos (count ≥ 2).

**`runs/findings.md`** — appends the top A/B tier finds from each run. Future search queries include recent findings as "similar to these but different" context.

This is what prevents the system from surfacing the same listings run after run.

---

## Testing

```bash
# Unit tests
uv run python -m unittest discover -s tests

# Compile check all modules
uv run python -m compileall app.py agent.py scraper.py listing_utils.py proximity.py reporting.py dashboard_data.py dedupe.py source_adapters tests

# E2E browser tests (requires running server)
npm install
AUTOBIZ_NO_BROWSER=1 PORT=7864 uv run app.py &
BASE_URL=http://127.0.0.1:7864 npm run test:e2e
```

**143 tests** across 19 test files. Every assertion includes a `msg=` argument for exact point-of-failure identification.

| File | Coverage |
|---|---|
| `test_config.py` | Config loading, key resolution |
| `test_scraper_normalization.py` | `normalize_listings`, `filter_by_budget`, Craigslist business filter, Grok URL priority ordering |
| `test_source_parsers.py` | Per-adapter `parse_listings` |
| `test_url_builders.py` | URL generation for all adapters including businessesforsale and exitadviser; pagination counts; Grok-only sources |
| `test_parsing.py` | `parse_listing_cards()` shared parser across adapter HTML |
| `test_stale_filter.py` | Stale signal detection (sold, under contract, withdrawn, etc.) at card and normalize level |
| `test_browser_scrape.py` | Playwright `browser_fetch()` import guard, timeout handling, `direct_scrape_url()` 3-step fallback |
| `test_field_extract.py` | Field extraction from description text, `_needs_extraction` threshold, `_merge_extracted` no-overwrite guarantee, `enrich_listings` end-to-end |
| `test_discovery_prompt.py` | `DISCOVERY_PROMPT_TEMPLATE` pagination instruction, 25-listing cap, `build_search_queries` Facebook Marketplace entries |
| `test_dedupe.py` | Fuzzy dedup logic |
| `test_listing_utils.py` | `financial_confidence`, proximity helpers |
| `test_proximity.py` | Distance and bucket assignment |
| `test_reporting.py` | Report rendering |
| `test_dashboard_data.py` | Dashboard context shaping, tier counts |
| `test_dashboard.py` | Flask route smoke tests |
| `test_etl.py` | 4-source scan, `source_dir` labels, `custom_data/` creation, `combine_sources` |
| `test_app_run_helpers.py` | `run_jobs.py` job lifecycle |
| `test_run_jobs.py` | Timestamped scrape command paths, `scrapes/` dir creation, gRPC env vars |
