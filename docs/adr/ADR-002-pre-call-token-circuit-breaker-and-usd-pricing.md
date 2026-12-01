# ADR-002: Pre-Call Token Circuit Breakers and Explicit USD Cost Pricing

## Status
Accepted

## Context
Checking token budgets *after* an LLM call completes lets a single large-context turn blow past the workflow budget ceiling. Even worse, relying purely on token budgets without structural cycle detection forces teams into a losing choice: tight ceilings truncate legitimate multi-hop workflows, while loose ceilings let undetected loops burn tens of thousands of tokens.

## Decision
Evaluate `total_tokens + step_tokens > max_tokens_per_workflow` **before** executing each node, and price every step using explicit input/output USD rates (`config/default_policy.json`). Keep the token circuit breaker as a secondary backstop behind canonical cycle detection and write locks.

## Consequences
- Experiment 3 proves that under `canonical_budget_guard`, raising `max_tokens_per_workflow` from 12,000 to 40,000 adds zero extra wasted tokens (flat at 37,668) and zero duplicate writes, whereas `exact_hash_guard` explodes to 664,955 wasted tokens and 88 duplicate writes.
- Setting `max_tokens_per_workflow` below 12,000 (e.g., 8,000) truncates 3 clean linear workflows, showing why ceilings must sit above the 99th-percentile clean workflow size.
