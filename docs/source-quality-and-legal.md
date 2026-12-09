
## Additional verified engineering safeguards (synthetic fixtures)

- Observations with explicit time zones are normalized to UTC before comparing source freshness; conflicting observations retain the selected source and decision context.
- Numeric parsing rejects malformed thousands groups instead of silently joining digits. A single three-digit separator is interpreted as grouping, but **publisher-specific currency and locale definitions are still required** for real sources.
- Source manifest structure and fixture paths are validated ahead of publishing; malformed rows continue to be quarantined separately from fatal source configuration errors.
- Snapshot outputs are staged before replacing published files, with best-effort rollback for ordinary publication exceptions. This is **not** an ACID multi-file transaction, and a host crash or concurrent reader can still observe inconsistent intermediate state.
- Text chunks retain source record reference, observation time, conflict indicator and `synthetic_unverified` classification. They are not source-authenticated citations or legally reliable RAG outputs.

See the [implemented data contract](data-contract.md), [case study](case-study.md), and [local test guide](local-testing.md). Any live adaptation requires independent checks of permitted access and publication rights; no external source calls are made here.
