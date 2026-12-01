# ADR-004: Declared Tool Effect Classes and Per-Workflow Write-Idempotency Locks

## Status
Accepted

## Context
Treating all tool calls identically under a repeat cap (`max_intent=2`) still permits a `NON_IDEMPOTENT_WRITE` tool (`issue_refund`, `send_customer_email`) to execute twice if the planner retries after an upstream timeout. A single duplicate refund or customer email is a production incident even when total token spend stays small.

## Decision
Require every tool node to declare a `ToolEffectClass` (`READ_ONLY`, `IDEMPOTENT_WRITE`, or `NON_IDEMPOTENT_WRITE`). Enforce a dedicated per-workflow write lock (`write_lock_key`) on `NON_IDEMPOTENT_WRITE` tools with `max_non_idempotent_repeats = 0`, checked before cycle counters.

## Consequences
- Cuts duplicate non-idempotent side effects from 184 (naive) and 24 (exact-hash) down to 0 across all 8 write-retry-storm workflows while preserving 100% completion on `IDEMPOTENT_WRITE` updates.
- Requires tool authors to classify side effects honestly at registration time; misclassifying a mutating tool as `READ_ONLY` bypasses the write lock.
