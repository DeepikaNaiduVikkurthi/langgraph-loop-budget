# ADR-005: Offline Replay Boundary and What Requires Live LLM Stochasticity

## Status
Accepted

## Context
A deterministic offline trace harness cannot replicate every failure mode of live GPT-4 or Gemini inference. Stating what the fixture proves and what it cannot prove prevents overclaiming during architecture review.

## Decision
Record the exact measurement boundary:
1. **Verified offline:** Exact vs. canonical intent cycle detection, volatile-argument stripping, pre-call token-budget enforcement, per-workflow write-idempotency locking, false-halt vs. waste trade-offs across `max_same_canonical_intent`, and SQLite trace aggregation.
2. **Requires live GPT-4 / Gemini + LangGraph execution:** Novel semantic loops where the LLM changes the `intent_bucket` or target entity across turns without repeating a canonical key, real tokenizer byte-pair counts (vs. simulated step token estimates), and distributed crash-recovery across external payment/email APIs when a network timeout happens mid-flight.
3. **Requires production telemetry:** Calibrating `max_tokens_per_workflow` against real p99 clean workflow token distributions so legitimate long-horizon sessions are not truncated.

## Consequences
- Teams adopting `langgraph-loop-budget` know which guarantees hold structurally (zero duplicate writes under declared `NON_IDEMPOTENT_WRITE` locks and hard token caps) and where live shadow-trace telemetry is required to tune intent normalization.
