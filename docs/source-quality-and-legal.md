# Source quality, compliance, and production boundary

The sample inputs are fictional. `example.org` / `example.com` URLs are documentation placeholders, not scraped registries. This project makes **no real network requests** and does not validate a property title, lien, reserve price, auction outcome, court filing, parcel ID, or legal encumbrance.

## What is actually implemented

- Offline CSV/JSON/illustrative HTML-card parsers and source-specific mapping.
- Normalization for select European number, date, country and language patterns.
- Deterministic property keys based on source-provided country + cadastral reference.
- Source observation timestamps, source IDs and original source URLs kept with output.
- Data-quality quarantine, cross-source conflict reporting and deterministic precedence.
- SQLite current-snapshot table plus curated JSONL text for downstream RAG experiments.
- Tested reruns; no extraction of restricted, personal or password-protected information.

## Production requirements not implemented

1. Confirm each official source's terms of use, licensing, robots policies, access permissions, privacy/retention constraints, and appropriate lawful legal basis before collecting data.
2. Build *source-specific adapters* with robust pagination, dynamic HTML parsing, localized encodings, retry/backoff, rate-limit handling, CAPTCHA **non-circumvention**, structured logs, and monitoring. This project does not circumvent any site restrictions.
3. Handle genuinely multilingual documents (PDF text, scanned image OCR, entity extraction, natural-language disambiguation), with language-specific tests and human review.
4. Replace this simplistic cadastral key with verified identifiers and country-specific registry matching. Conflicting prices may reflect amended auctions or different legal rights, not a bad source.
5. Maintain versioned history / bitemporal validity instead of only current snapshot. Persist conflicts and rejects to monitored storage.
6. Confirm auction price currency and conversion. Demo examples accept only EUR; currency is not inferred from mixed-country production listings.
7. RAG: supply embeddings, vector store, retrieval quality tests, redaction, hallucination checks, and citation correctness before suggesting downstream legal-investment use.
8. Add infrastructure for AWS or other approved platform, secrets, IAM, deployment, alerting, recovery, and a controlled change process.

## Suggested initial freelance scope

Take one officially permitted public source, define an extraction contract and provenance requirements, build a controlled incremental ingestion path and quality dashboard, and demonstrate how bad/conflicting data is flagged before downstream AI processing.

## Additional verified engineering safeguards (synthetic fixtures)

- Observations with explicit time zones are normalized to UTC before comparing source freshness; conflicting observations retain the selected source and decision context.
- Numeric parsing rejects malformed thousands groups instead of silently joining digits. A single three-digit separator is interpreted as grouping, but **publisher-specific currency and locale definitions are still required** for real sources.
- Source manifest structure and fixture paths are validated ahead of publishing; malformed rows continue to be quarantined separately from fatal source configuration errors.
- Snapshot outputs are staged before replacing published files, with best-effort rollback for ordinary publication exceptions. This is **not** an ACID multi-file transaction, and a host crash or concurrent reader can still observe inconsistent intermediate state.
- Text chunks retain source record reference, observation time, conflict indicator and `synthetic_unverified` classification. They are not source-authenticated citations or legally reliable RAG outputs.

See the [implemented data contract](data-contract.md), [case study](case-study.md), and [local test guide](local-testing.md). Any live adaptation requires independent checks of permitted access and publication rights; no external source calls are made here.
