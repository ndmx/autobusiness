# autobiz — Agent Instructions

## Wiki maintenance

`docs/WIKI.md` is the canonical reference for this project. After any session where you add a module, modify a module's public interface, add/remove a source adapter, change data flow, add/remove external endpoints, change configuration, add test files, or change the directory structure — update the relevant section(s) of `docs/WIKI.md` before finishing.

Sections most likely to need updates:
- **System architecture** diagram — if the data flow or major modules change
- **Data flow** — if scrape/agent/ETL paths change
- **Module reference** — if a module is added, removed, or its key exports change
- **Source adapters table** — if adapters are added or pagination changes
- **External endpoints** — if new sites are targeted
- **Run artifacts** — if output paths or file names change
- **Configuration** — if new env vars or config keys are introduced
- **Testing** — if test files are added or the test count changes

Do not update the wiki for internal refactors that don't change the public interface or data flow.

## Security

- `env/.env` and `config.json` contain API keys. Both are gitignored. Never commit them.
- Never add AI agents as co-authors on git commits.
