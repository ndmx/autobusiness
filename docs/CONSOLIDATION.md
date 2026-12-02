# Local consolidation — 2026-09-23

`autobusiness/` is the canonical checkout. Its application code matched `autobiz/`; the newer pytest configuration and dashboard empty-state assertion were retained from `autobusiness`. The original `autobiz` Git history and working tree are preserved in `../.archive/consolidation-2026-09-23/autobiz-original/`.

The old `../autobiz` path now points here via a symlink. Existing local scripts using that path reach the same source and data. The remote remains `https://github.com/ndmx/autobusiness.git`; this did not merge or modify the remote `ndmx/autobiz` repository.

## Imported material

- Unique local `.env`, `config.json`, and `env_keys` files, with owner-only permissions. These remain ignored by Git.
- Additional listing datasets, reports, run artifacts, and local agent instructions.
- Both distinct records from the old `runs/jobs.json` manifests. These are historical records; their recorded statuses were preserved. The current dashboard uses `runs/web_jobs/jobs.json`, so this merge does not resume those jobs or add them to the live job queue.
- The former workspace-root CSV, now `custom_data/business-listings.csv`. It appears in the dashboard's existing custom-data source list.
- The Philadelphia real-estate project, now `experiments/real-estate/`, including its existing SQLite database and outputs. It remains a separate experiment with its own requirements; its data is not automatically combined with business listings.

No shared file was overwritten with an older copy. The only combined runtime file is the legacy jobs manifest. A complete pre-change snapshot, file checksums, and migration map are in `../.archive/consolidation-2026-09-23/`.

Use `uv sync --frozen --python 3.12` to recreate the business app environment used for consolidation verification. Start the app with `uv run app.py` from this directory.

## Verification

- `uv run --frozen python -m unittest discover -s tests`: 143 tests passed from this checkout.
- Flask test-client smoke checks: `/` redirects; `/dashboard`, `/settings`, `/data/sources`, and `/jobs/status` return 200.
- `custom_data/business-listings.csv` appears in the data-source list with 50 rows.
- All 318 snapshot checksums and all 42 imported unique files verified; moved datasets, research reports, and real-estate outputs preserve their original bytes.
- Credentials, imported data, historical jobs, and real-estate runtime output remain ignored by Git.
- The real-estate launcher passed Bash syntax validation and the experiment's Python files parsed successfully. Its UI/ETL were not run; the launcher now resolves its own directory and fails early on a missing environment or ETL error.

These are local checks. No live scraping, paid model requests, training, push, or deployment was performed.
