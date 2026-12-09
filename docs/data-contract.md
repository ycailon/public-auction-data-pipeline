# Data contract — synthetic auction listing normalization

This document describes the implemented **offline fixture** contract. It does not replace source-specific agreements or legal compliance checks.

## Supported sources and mappings

`fixtures/sources.json` holds a `sources` array. Each source requires a nonempty `name`, `file`, `kind` (`csv`, `json`, or declared `html` cards), `source_url`, and timezone-aware ISO 8601 `observed_at` timestamp. An optional `mapping` object translates canonical fields to actual source field names. Files must resolve beneath the manifest directory; only `https://example.org/` and `https://example.com/` source URLs are accepted by this synthetic demo.

Empty `sources: []` is valid and creates an empty snapshot. Malformed manifest objects, unknown types, invalid timezones and missing source files are **fatal configuration errors**, not rejected listing records.

## Canonical normalized fields

| Field | Meaning |
| --- | --- |
| `record_key` | First 20 SHA-256 hex chars of `country:cadastre_id` (synthetic key only) |
| `country` | One of `HR`, `DE`, `FR`, `IT`, `AT` |
| `cadastre_id` | Uppercase alphanumeric or hyphen reference |
| `title` | Display title (at most 200 characters) |
| `auction_date` | Valid date in ISO, `dd.mm.yyyy` or `dd/mm/yyyy`, exported ISO |
| `price_eur`, `area_sqm` | Positive decimal numbers, exported with two decimal places |
| `language` | One of `hr`, `de`, `fr`, `it`, `en` |
| `source_name`, `source_record_id`, `source_url` | Declared original source provenance |
| `observed_at` | Source observation timestamp normalized to UTC ISO 8601 |

The fixture's currency is explicitly EUR. The parser does **not** infer other currencies or conduct FX conversion. `area_sqm` is a synthetic quantity.

### Numeric ambiguity rule

The parser accepts properly grouped European (`1.250.000,00`), US (`1,250,000.00`), space-grouped (`145 000,50`) and ordinary decimal (`82,50`) numbers. A **single** comma or dot followed by three digits (such as `1.234` or `1,234`) is interpreted as a thousands separator. Inconsistent groups such as `12.34.567,89` are rejected. This rule cannot distinguish every possible number convention; a production adapter must obtain the currency and locale from the publisher.

## Provenance and conflict rules

Canonical matching uses `country + cadastre_id`. For conflicting `price_eur`, `auction_date` or `area_sqm` fields, record both values, source names, normalized observation timestamps, selected source, and one of `incoming_newer`, `previous_newer`, or `first_seen_tie`. The more recently **observed** input becomes the current snapshot; equal observation instants keep the first-seen row. This does **not** verify legal correctness or suggest trusting a newer source inherently.

`rejected.jsonl` contains source name, input row number and reason; it deliberately does not reproduce entire input records. `rag_chunks.jsonl` includes source URL, source record ID, observation time, language, synthetic-unverified classification and whether the key had a reported conflict.

## Output consistency

Six files (`normalized.csv`, `rejected.jsonl`, `conflicts.jsonl`, `rag_chunks.jsonl`, `auctions.sqlite`, `summary.json`) are built in a temporary directory and then published. If building or normal publication fails, existing published files remain intact or are restored where possible. The last-published `summary.json` is a completion marker, **not a multi-file atomic commit guarantee**. Concurrent writers, abrupt host crashes, locks and historical updates require production-grade storage and orchestration.
