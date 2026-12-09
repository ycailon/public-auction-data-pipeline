# Multi-Source Public Auction Data Pipeline

**Python ETL · European locale normalization · Data quality · Provenance · SQLite · RAG-ready exports**

An **independent, offline and entirely synthetic** portfolio demonstration of a data-engineering challenge: combining inconsistent source feeds into a traceable analytical dataset without silently discarding rejected rows or cross-source disagreements.

> **Not real auction intelligence.** All properties, cadastral references, listing URLs, prices and sources are fictional. This is not a real registry integration, legal verification service, live scraper, or deployed cloud system.

## What a client would use this for

A property-data analyst or an operations team can receive feeds in different formats and conventions. One price may appear as `125.000,00`, another as `125,000.00`; a later partner record may contradict the original. This project illustrates the controls needed before building search, reporting, or AI-assisted research on top of those feeds.

**Portfolio walkthrough:** [Case study](docs/case-study.md) · [Data contract](docs/data-contract.md) · [Local verification](docs/local-testing.md) · [Legal/source boundaries](docs/source-quality-and-legal.md).

![Data-quality metrics from verified synthetic example](docs/assets/auction-pipeline-overview.svg)

| Question | Implemented approach |
| --- | --- |
| Can I normalize CSV, JSON and HTML sources? | Fixture-specific mappings and parsers, with locale-aware date and monetary formatting |
| Which of two different values is current? | Observation instants normalized to UTC; newer observation wins; ties keep first-seen |
| Can a rejected or contradictory record be traced? | Rejected-row reasons and conflict records with both sources, timestamps and chosen winner |
| Is the output fit for downstream reporting? | Curated CSV, a replaceable SQLite snapshot, source-aware JSONL snippets and an output summary |
| Can I verify the example without any cloud account? | Python standard library tests and byte-for-byte regenerated synthetic visuals |

## Pipeline architecture

```mermaid
flowchart LR
    A[Croatian CSV fixture] --> D[Per-source field mapping]
    B[German JSON fixture] --> D
    C[Fictional HTML cards] --> D
    D --> E[Strict locale + UTC normalization]
    E --> F{Valid row?}
    F -->|No| G[Rejected-row audit]
    F -->|Yes| H[Country + cadastral key]
    H --> I[Conflict record + newest observation]
    I --> J[Staged snapshot validation]
    J --> K[SQLite + CSV + provenance JSONL]
    K --> L[Synthetic portfolio reporting]
```

The supported country codes are `HR`, `DE`, `FR`, `IT` and `AT` in this *declared synthetic schema*, not a claim of compliance with every country's property data practices.

## Run the offline demo

**Requirements:** Python 3.10 or newer; no paid service and no third-party Python packages required for the runtime.

macOS/Linux:

```bash
PYTHONPATH=src python -m auction_pipeline.cli demo
PYTHONPATH=src python -m unittest discover -s tests -v
python scripts/build_portfolio_preview.py --verify
```

Windows PowerShell:

```powershell
$env:PYTHONPATH = 'src'
python -m auction_pipeline.cli demo
python -m unittest discover -s tests -v
python scripts/build_portfolio_preview.py --verify
```

The CLI creates or replaces only these managed outputs under `output/`:

- `normalized.csv` — five canonical rows in the synthetic fixture.
- `rejected.jsonl` — one rejected invalid date, with source and reason.
- `conflicts.jsonl` — one price disagreement, both observations and the selected winner.
- `auctions.sqlite` — the current canonical snapshot.
- `rag_chunks.jsonl` — five source-aware, **synthetic/unverified** text chunks, not embeddings or an LLM.
- `summary.json` — input, canonical, rejection, conflict and snippet counts.

### Verified synthetic example

<details>
<summary>Expected reconciled counts</summary>

| Metric | Result |
| --- | ---: |
| Source rows | 7 |
| Canonical properties | 5 |
| Rejected rows | 1 |
| Reported conflicting changes | 1 |
| RAG-ready snippets | 5 |

The conflict is an event, **not another rejected property**. One newer partner record replaces an earlier source's canonical price. These figures are generated from the checked-in fictional fixtures only.

</details>

![Input-source and selected-record counts](docs/assets/auction-sources-synthetic.svg)

![Synthetic record conflict with original and incoming prices](docs/assets/auction-conflict-synthetic.svg)

The published [JSON portfolio summary](examples/portfolio_summary.json) and all three SVGs are generated from a **fresh executable pipeline run**, not hand-entered results:

```bash
python scripts/build_portfolio_preview.py --verify
```

To intentionally regenerate the committed example after modifying fixture logic, use `--write` and review the resulting changes. See [local testing](docs/local-testing.md).

## Engineering decisions

1. **Provenance before simplification.** Keep the source, record reference, observation timestamp and URL attached to the selected record.
2. **Explicit conflicts.** Report differences and winning source; do not pretend a newer source guarantees accuracy.
3. **Deterministic recency.** Normalize source observation timestamps to UTC before choosing a winner; equal instants keep the first record encountered.
4. **Conservative numeric parsing.** Require valid thousands groups; for a *single* separator with three trailing digits, interpret it as a thousands separator. This is a defined convention, not automatic country detection. See [data contract](docs/data-contract.md).
5. **Stage before publish.** Assemble all managed outputs including the SQLite database in temporary storage. Publication attempts restoration after ordinary filesystem write errors; no claim of full crash-atomicity or multiuser transactional behavior.
6. **No speculative integration claims.** This code does not request external URLs, handle OCR, connect to a vector database, or establish legal authority over listing records.

## Local quality status

The first repository improvement checkpoint was validated on Python 3.13 with **23 local `unittest` cases passing**, plus exact regeneration of four synthetic assets. That is an environment-specific result, not a promise of live-source reliability. Python 3.10–3.12, live sources, real legal-data use, runtime scaling and cloud deployments were not exercised.

## Deliverables and production boundary

The repository demonstrates normalization, provenance, conflicts, quarantine and quality reporting with real executable offline code. A paid client implementation would still need source licensing/permission checks, source-specific adapters, historical versions, access control, independent data validation and monitoring.

**Author:** Ysmael A. Cailon · [GitHub profile](https://github.com/ycailon) · [Case study](docs/case-study.md)
