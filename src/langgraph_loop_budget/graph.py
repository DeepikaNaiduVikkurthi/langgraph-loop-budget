"""Typed agent graph steps, tool effect classes, and canonical intent hashing.

Distinguishes exact raw-argument hashes (which break whenever a planner tweaks
a timestamp, nonce, or query paraphrase) from canonical intent fingerprints
that normalize volatile fields to detect semantic retry loops.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from typing import Any

VOLATILE_ARG_KEYS = frozenset({"nonce", "attempt_ts", "retry_id", "query_phrase", "trace_tag"})


class ToolEffectClass(str, Enum):
    """Side-effect safety classification for every tool node in the graph."""

    READ_ONLY = "READ_ONLY"
    IDEMPOTENT_WRITE = "IDEMPOTENT_WRITE"
    NON_IDEMPOTENT_WRITE = "NON_IDEMPOTENT_WRITE"


@dataclass(frozen=True)
class GraphStep:
    """Single planned node execution with token estimate and effect metadata."""

    step_index: int
    node_name: str
    tool_name: str
    effect_class: ToolEffectClass
    entity_id: str
    intent_bucket: str
    raw_args: dict[str, Any]
    input_tokens: int
    output_tokens: int
    is_productive: bool
    idempotency_key: str | None = None


@dataclass(frozen=True)
class WorkflowSpec:
    """Complete deterministic multi-hop agent workflow trace to execute under guards."""

    workflow_id: str
    cohort: str
    expected_clean_completion: bool
    productive_steps: int
    steps: tuple[GraphStep, ...]


def exact_step_hash(step: GraphStep) -> str:
    """Hash node, tool, and exact raw arguments using SHA-256."""
    payload = {
        "node": step.node_name,
        "tool": step.tool_name,
        "args": step.raw_args,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def canonical_intent_hash(step: GraphStep) -> str:
    """Hash node, tool, entity, intent bucket, and stable non-volatile arguments."""
    stable_args = {
        k: v for k, v in step.raw_args.items() if k not in VOLATILE_ARG_KEYS
    }
    payload = {
        "node": step.node_name,
        "tool": step.tool_name,
        "entity": step.entity_id,
        "intent": step.intent_bucket,
        "stable_args": stable_args,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:16]


def write_lock_key(step: GraphStep) -> str:
    """Derive a stable per-workflow lock key for NON_IDEMPOTENT_WRITE tools."""
    base = step.idempotency_key or f"{step.tool_name}:{step.entity_id}:{step.intent_bucket}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()[:16]
