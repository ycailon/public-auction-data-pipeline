# Engineering notes for coding agents

- Keep this independent **synthetic and offline** demo distinct from real auction platforms or registries.
- Do not add private/scraped property data, credentials, CAPTCHA bypasses, unrestricted crawlers, or remote network calls.
- Preserve CSV/JSON/declarative HTML parsing, current-snapshot SQLite, rejection and conflict reports, `country + cadastre_id` matching, and newer-observation-wins/first-seen-tie rules.
- Normalize source observation dates to UTC before evaluating freshness. Reject missing or timezone-naive source observations.
- Treat malformed source manifests and unsafe fixture paths as fatal; reject bad *records* with source and row information.
- Keep documented EU/US numeric grouping rules strict; never silently discard malformed separators.
- Run `PYTHONPATH=src python -m unittest discover -s tests -v`, `python scripts/build_portfolio_preview.py --verify` and `python -m compileall -q src tests scripts` before proposing a merge.
- Changes to fixtures must regenerate and verify all four synthetic portfolio assets; never hand-edit the figures or imply that they're real property information.
- Never claim production legality, real-time scraping, live AWS, actual RAG/LLM, OCR, or a verified source registry.
- For SQL contributions, prefer lowercase keywords and leading commas on subsequent selected columns.
- Document assumptions, security effects, local verification and work not tested.

## Checkpoint 2026-12-09

- Confirmed local tests for UTC source freshness, strict numeric grouping, safe manifest validation, report provenance and staged snapshot publishing.
- Entire suite and committed synthetic visuals verified offline without GitHub Actions or paid dependencies.
