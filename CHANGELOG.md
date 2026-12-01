# Changelog

All notable architectural milestones and measured benchmarks for `langgraph-loop-budget`.

## [1.0.0] - 2026-12-02
### Added
- Committed visual evidence pipeline (`tools/generate_evidence.py`) generating `docs/banner.svg`, light-background `docs/architecture.svg`, two labeled matplotlib charts, 1280x640 OpenGraph card (`assets/social-preview.png`), terminal replay (`docs/video/demo.gif`, `docs/video/demo.mp4`, `docs/video/manifest.json`), and zero-CDN GitHub Pages explorer (`docs/index.html`).
- Five Architecture Decision Records (`ADR-001` through `ADR-005`) covering canonical intent fingerprinting, pre-call token circuit breakers, boring stdlib state machines, tool effect classes, and the offline replay boundary.
- Full `README.md` with all 25 published metrics guarded directly by anchored phrases in `tools/check_numbers.py`.

## [0.3.0] - 2026-12-02
### Added
- `tools/collect_metrics.py`, `tools/check_numbers.py`, and `tools/check_repo_hygiene.py`.
- Cross-version Python 3.11, 3.12, and 3.13 GitHub Actions CI matrix verifying hygiene, AST lint, 73 tests, and committed receipts without optional extras.

## [0.2.0] - 2026-12-02
### Added
- 73 property-named unit tests reaching 99.61% line coverage via zero-dependency `tools/run_tests.py`.
- Four deterministic experiments (`exp1` through `exp4`) measuring guard token savings, `max_intent` false-halt trade-offs, budget ceiling frontiers, and per-cohort leakage.

## [0.1.0] - 2026-12-02
### Added
- Core deterministic 40-workflow adversarial suite (`clean_linear`, `exact_state_cycle`, `semantic_drift_cycle`, `write_retry_storm`), canonical SHA-256 intent hashing, per-workflow `NON_IDEMPOTENT_WRITE` locks, SQLite trace views, optional GPT-4 / Gemini / LangGraph adapters, and Streamlit trace inspector.
