<p align="center">
  <img src="docs/banner.svg" alt="langgraph-loop-budget: Canonical Cycle Detection, Token Circuit Breakers, and Write Locks" width="100%">
</p>

<p align="center">
  <a href="https://github.com/deepikanaiduv/langgraph-loop-budget/actions/workflows/ci.yml"><img src="https://github.com/deepikanaiduv/langgraph-loop-budget/actions/workflows/ci.yml/badge.svg" alt="CI Status"></a>
  <a href="https://deepikanaiduv.github.io/langgraph-loop-budget/"><img src="https://img.shields.io/badge/Interactive_Explorer-GitHub_Pages-38bdf8" alt="Interactive Explorer"></a>
  <img src="https://img.shields.io/badge/Python-3.11%20|%203.12%20|%203.13-3776ab" alt="Python Versions">
  <img src="https://img.shields.io/badge/Tests-73_passed-22c55e" alt="Tests">
  <img src="https://img.shields.io/badge/Line_Coverage-99.61%25-16a34a" alt="Line Coverage">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-64748b" alt="MIT License"></a>
</p>

<p align="center">
  <strong>Canonical state-fingerprint cycle detection, pre-call token-cost circuit breakers, and write-idempotency locks for stateful LLM agent graphs: treats LangGraph agents like distributed state machines with hard financial and side-effect bounds.</strong>
</p>

## The structural impossibility

A `max_steps` (`recursion_limit`) cap on a stateful agent graph counts graph edges, not tokens or side effects. No matter how low or high you set `recursion_limit`, it structurally **cannot** answer four production questions:

1. Because context history grows with every turn, how many dollars and tokens does a cyclic tool edge burn before hitting step 25?
2. When an upstream payment or email API times out after committing, how many duplicate `NON_IDEMPOTENT_WRITE` side effects (duplicate refunds, duplicate emails) leak before the step cap fires?
3. When a planner paraphrases its search query or increments a retry nonce on each loop iteration, why does raw exact-argument hashing fail to detect the cycle?
4. When you tighten cycle detection to eliminate all wasted tokens, how many **legitimate clean multi-turn workflows** get falsely halted?

## The uncomfortable numbers

Across the seeded **40 workflows** suite (`12` clean linear, `10` exact state cycles, `10` semantic-drift cycles, `8` write-retry storms; `max_steps=25`, `max_tokens=12,000`, `max_intent=2`):

- **Naive `recursion_limit=25`:** burns **3,664,851 total tokens** (**3,499,793 wasted tokens under naive**, **95.5% wasted tokens**, **$40.71 under naive** across just 40 runs) and leaks **184 duplicate non-idempotent writes**.
- **Exact-hash deduplication fails on drift and retries:** `exact_hash_guard` still burns **139,686 wasted tokens under exact-hash** (**45.84% exact-hash waste**) and still ships **24 leaked duplicate writes** because incrementing `retry_id` or paraphrasing `query_phrase` changes the raw argument hash.
- **Even the canonical guard has a non-zero safety-vs-waste tax:** `canonical_budget_guard` (`max_intent=2`) achieves a **94.47% token reduction** (**saves 3,462,125 tokens**, **202,726 canonical tokens**, **$2.69 with canonical**, `0` duplicate writes, `12/12` clean completion), **yet still burns 37,668 residual wasted tokens (18.58% residual waste)** because allowing 2 intent occurrences lets each read-only loop execute one wasted retry. Tightening to `max_intent=1` drops waste to `0.0%` at the cost of **3 false halts at max_intent=1** (only **9/12 clean workflows** finish).

Credibility receipt: **73 tests** passing at **99.61% line coverage**, zero mandatory runtime dependencies, and all 25 figures are re-verified directly against this document by `tools/check_numbers.py` in CI.

## Quickstart

Prerequisites: Python 3.11+ and `make` (no API keys, no cloud credentials, no network required).

```bash
git clone https://github.com/deepikanaiduv/langgraph-loop-budget.git
cd langgraph-loop-budget
python3 -m pip install --no-deps -e .

# Reproduce the three-guard token, cost, and duplicate-write comparison in one command
PYTHONPATH=src python3 -m langgraph_loop_budget.cli audit --compare

# Run full offline verification: hygiene, AST lint, 73 tests + coverage, and README receipts
make verify
```

## 1. Three-guard comparison across 40 workflows (Exp 1)

| Guard Policy | Total Tokens | Wasted Tokens | Waste Share | Cost (USD) | Duplicate Writes | Clean Completed | False Halts |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `naive_max_steps` | 3,664,851 | 3,499,793 | 95.50% | $40.71 | 184 | 12 / 12 | 0 |
| `exact_hash_guard` | 304,744 | 139,686 | 45.84% | $3.96 | 24 | 12 / 12 | 0 |
| `canonical_budget_guard` | 202,726 | 37,668 | 18.58% | $2.69 | 0 | 12 / 12 | 0 |

## 2. Canonical intent cap trade-off: false halts vs. wasted tokens (Exp 2)

Every clean workflow suite contains legitimate multi-turn refinements (here, 3 of 12 clean workflows refine a `search_kb` query once on the same order). Sweeping `max_same_canonical_intent` prices false halts against wasted loop tokens (see [ADR-001](docs/adr/ADR-001-canonical-intent-fingerprinting-over-max-steps.md)):

| `max_same_canonical_intent` | Total Tokens | Wasted Tokens | Waste Share | Cost (USD) | Clean Completed | False Halts |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 146,625 | 0 | 0.00% | $1.97 | 9 / 12 | 3 |
| 2 | 202,726 | 37,668 | 18.58% | $2.69 | 12 / 12 | 0 |
| 3 | 246,978 | 81,920 | 33.17% | $3.24 | 12 / 12 | 0 |
| 4 | 298,109 | 133,051 | 44.63% | $3.86 | 12 / 12 | 0 |

Relaxing the threshold to `4` leaves **133,051 wasted tokens at max_intent=4** (`44.63%` waste), proving that `max_intent=2` is the Pareto knee on this workload.

## 3. Token-budget ceiling frontier (Exp 3)

Sweeping `max_tokens_per_workflow` from `4,000` to `40,000` exposes why a token ceiling alone cannot substitute for structural cycle detection and write locks (see [ADR-002](docs/adr/ADR-002-pre-call-token-circuit-breaker-and-usd-pricing.md)):

| Token Ceiling | Exact-Hash Waste | Exact-Hash Dup Writes | Canonical Waste | Canonical Dup Writes | Clean False Halts |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4,000 | 0 | 0 | 0 | 0 | 12 |
| 6,000 | 52,946 | 8 | 37,668 | 0 | 12 |
| 8,000 | 93,333 | 16 | 37,668 | 0 | 3 |
| 12,000 | 139,686 | 24 | 37,668 | 0 | 0 |
| 20,000 | 313,335 | 48 | 37,668 | 0 | 0 |
| 40,000 | 664,955 | 88 | 37,668 | 0 | 0 |

Under `exact_hash_guard`, lifting the ceiling to 40,000 explodes to **664,955 wasted tokens at 40k ceiling** and **88 duplicate writes at 40k ceiling**. Under `canonical_budget_guard`, waste stays completely flat at 37,668 and duplicate writes stay at 0, while setting the ceiling too low produces **3 clean workflows truncated at 8k**.

## 4. Per-cohort leakage breakdown (Exp 4)

| Cohort | Workflows | Naive Waste | Exact-Hash Waste | Canonical Waste | Naive Dup Writes | Exact-Hash Dup Writes | Canonical Dup Writes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `clean_linear` | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| `exact_state_cycle` | 10 | 1,230,434 | 18,280 | 18,280 | 0 | 0 | 0 |
| `semantic_drift_cycle` | 10 | 1,330,856 | 68,613 | 19,388 | 0 | 0 | 0 |
| `write_retry_storm` | 8 | 938,503 | 52,793 | 0 | 184 | 24 | 0 |

On `semantic_drift_cycle`, `exact_hash_guard` burns **68,613 semantic-drift tokens under exact-hash** (halting only when the 12k token cap fires at step 5), while `canonical_budget_guard` catches the cycle at step 3 with **19,388 semantic-drift tokens under canonical**.

## Architecture

<p align="center">
  <img src="docs/architecture.svg" alt="langgraph-loop-budget Architecture" width="100%">
</p>

```mermaid-source
flowchart LR
  W[40 Seeded Workflows<br/>4 Behavioral Cohorts] --> PRE[Pre-Call Guard Layer]
  PRE -->|Check 1| TOK[Token Budget Circuit Breaker]
  PRE -->|Check 2| WLK[NON_IDEMPOTENT_WRITE Lock]
  PRE -->|Check 3| CAN[Canonical Intent SHA-256 Counter]
  CAN -->|Allow| EXEC[Execute Node + Account USD]
  EXEC --> DB[SQLite Views<br/>v_guard_summary & v_cohort_leakage]
```

## Evidence and interactive explorer

- **Interactive GitHub Pages Explorer:** Open [`docs/index.html`](https://deepikanaiduv.github.io/langgraph-loop-budget/) for a zero-CDN browser explorer backed by the committed JSON receipts.
- **Optional Local Streamlit App:** Run `streamlit run app/streamlit_app.py` (when `[ui]` extra is installed) to inspect committed experiment outputs locally.

<p align="center">
  <img src="docs/charts/guard_cost_comparison.png" alt="Guard Policy Cost and Duplicate Writes Comparison" width="49%">
  <img src="docs/charts/budget_cap_frontier.png" alt="Token Budget Ceiling Frontier: Exact-Hash vs Canonical" width="49%">
</p>

<p align="center">
  <img src="docs/video/demo.gif" alt="Terminal replay of langgraph-loop-budget CLI and receipts check" width="90%">
</p>

*The GIF above is a deterministic replay of real captured stdout paced by measured execution ([MP4 version](docs/video/demo.mp4), [command manifest with exit codes](docs/video/manifest.json)).*

## What this cannot measure

Documented in full in [ADR-005](docs/adr/ADR-005-offline-replay-boundary.md):

- **Verified offline:** Exact vs. canonical intent cycle detection, volatile-argument stripping, pre-call token-budget enforcement, per-workflow `NON_IDEMPOTENT_WRITE` locking, false-halt vs. waste trade-offs across `max_same_canonical_intent`, and SQLite trace aggregation.
- **Requires live GPT-4 / Gemini + LangGraph execution:** Novel semantic loops where the LLM mutates the `intent_bucket` or target entity without repeating a canonical key, real BPE tokenizer counts, and distributed mid-flight crash recovery against live payment/email APIs.

## Layout, exit codes, and reproduction

```text
langgraph-loop-budget/
├── config/default_policy.json       # Cohort counts, recursion/token/intent caps, USD pricing
├── sql/                             # SQLite schema + v_guard_summary & v_cohort_leakage
├── src/langgraph_loop_budget/       # Zero-dep core, CLI, SQLite store, GPT-4/Gemini/LangGraph adapters
├── experiments/                     # 4 deterministic experiments writing docs/experiments/*.json
├── tests/                           # 73 property-named tests (99.61% line coverage)
├── tools/                           # AST linter, coverage runner, receipts, hygiene, evidence gen
├── app/streamlit_app.py             # Optional local Streamlit trace inspector
└── docs/                            # Committed SVGs, charts, replay, 5 ADRs, metrics, Pages explorer
```

CLI exit codes (`python3 -m langgraph_loop_budget.cli audit`):
- `0`: Audit completed and gated guard had zero duplicate writes and zero false halts.
- `2`: Selected `--gate-guard` leaked duplicate non-idempotent writes or triggered false halts.
- `3`: Invalid CLI arguments or policy validation failure.

Make targets: `make hygiene`, `make lint`, `make test`, `make experiments`, `make receipts`, `make evidence`, and `make verify`.

## Tech stack and Architecture Decision Records

| Component | Role in `langgraph-loop-budget` | Why chosen here |
| --- | --- | --- |
| Python 3.11+ stdlib | Deterministic graph runner, SHA-256 hashing, write locks | Zero-dependency offline verification across Python 3.11 to 3.13 |
| SQLite + SQL views | Persistent trace store and cohort leakage aggregations | Portable FinOps SQL (`sql/budget_views.sql`) matching warehouse schemas |
| Wire adapters (`adapters.py`) | OpenAI GPT-4, Google Gemini, optional LangGraph `StateGraph` | Validation-before-import contracts verified without SDK installs |
| `tools/run_tests.py` + `check_lint.py` | 73 property tests, AST coverage, 100-char lint | Reproducible air-gapped JUnit XML and coverage JSON |
| Matplotlib + Pillow + ffmpeg | Cost & frontier charts, social card, terminal replay | Regenerable evidence synced directly to `docs/metrics.json` |

ADRs:
- [ADR-001: Canonical Intent Fingerprinting Over Recursion Limits and Raw Hashing](docs/adr/ADR-001-canonical-intent-fingerprinting-over-max-steps.md)
- [ADR-002: Pre-Call Token Circuit Breakers and Explicit USD Cost Pricing](docs/adr/ADR-002-pre-call-token-circuit-breaker-and-usd-pricing.md)
- [ADR-003: Boring Standard-Library State Machine With Validation-Before-Import Adapters](docs/adr/ADR-003-boring-stdlib-state-machine-and-optional-langgraph-adapters.md)
- [ADR-004: Declared Tool Effect Classes and Per-Workflow Write-Idempotency Locks](docs/adr/ADR-004-tool-effect-classes-and-write-idempotency-locks.md)
- [ADR-005: Offline Replay Boundary and What Requires Live LLM Stochasticity](docs/adr/ADR-005-offline-replay-boundary.md)

## The Pivot and future work

**Intentionally out of scope (The Pivot):** Embedding-based semantic loop clustering (calling an auxiliary encoder on every agent turn) is excluded from v1 because deterministic volatile-key normalization catches 100% of structured tool-call drift with zero extra inference latency. Trigger condition to add embedding-based loop detection: when production traces show >5% of halted budgets coming from free-form text loops that change `intent_bucket` labels across turns.

Next steps for v2:
- Add distributed Redis/Firestore idempotency-key leases behind `write_lock_key` so write locks survive worker restarts across GKE pods.
- Integrate `adapters.compile_guarded_langgraph` as a drop-in LangGraph `Checkpointer` middleware hook.
- First metric to watch in production: weekly `wasted_token_pct` and `false_halts` per agent workflow type.
