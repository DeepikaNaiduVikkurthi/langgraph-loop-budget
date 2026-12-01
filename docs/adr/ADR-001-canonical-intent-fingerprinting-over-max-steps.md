# ADR-001: Canonical Intent Fingerprinting Over Recursion Limits and Raw Hashing

## Status
Accepted

## Context
Stateful LLM agent frameworks (such as LangGraph) ship with a single loop safeguard: `recursion_limit` (step count). A step cap cannot bound token spend (because context history expands linearly per turn, making step 24 far more expensive than step 2) and cannot stop duplicate non-idempotent side effects before step 25. Adding exact raw-argument hashing still fails when a planner mutates a timestamp, retry nonce, or query paraphrase across turns.

## Decision
Introduce canonical intent fingerprinting (`canonical_intent_hash`) that strips volatile keys (`nonce`, `attempt_ts`, `retry_id`, `query_phrase`, `trace_tag`) and hashes `(node_name, tool_name, entity_id, intent_bucket, stable_args)` with SHA-256. Pair it with a configurable repeat threshold (`max_same_canonical_intent`, default `2`).

## Consequences
- Cuts semantic-drift cycle waste from 68,613 tokens under exact-hash down to 19,388 tokens.
- Leaves an honest precision-vs-safety trade-off: `max_intent=1` eliminates all 37,668 residual wasted tokens but causes 3 false halts on clean 2-turn refinement workflows; `max_intent=2` achieves 12/12 clean completion with 18.58% residual waste.
