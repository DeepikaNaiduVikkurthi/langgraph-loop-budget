# ADR-003: Boring Standard-Library State Machine With Validation-Before-Import Adapters

## Status
Accepted

## Context
Pulling `langgraph`, `langchain-core`, `openai`, and `google-genai` as mandatory runtime dependencies slows CI matrices, breaks air-gapped reproducibility, and hides validation bugs behind missing-package import errors.

## Decision
Build the deterministic graph runner, SHA-256 intent hasher, write-idempotency lock table, and SQLite trace views entirely in Python 3.11+ standard library. Place OpenAI GPT-4 tool payloads, Google Gemini function-call payloads, and optional `langgraph.graph.StateGraph` compilation behind `src/langgraph_loop_budget/adapters.py`, validating every argument BEFORE importing optional packages.

## Consequences
- `make verify` runs 73 tests at 99.61% line coverage in ~1.5 seconds with zero network calls across Python 3.11, 3.12, and 3.13.
- Monkeypatched `builtins.__import__` tests guarantee `AdapterValidationError` fires before `ModuleNotFoundError` when `langgraph` is absent.
