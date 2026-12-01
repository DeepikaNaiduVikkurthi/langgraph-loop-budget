"""Policy schema, JSON loading, and boundary validation for agent loop budgets.

Keeps workflow cohort sizes, recursion caps, token ceilings, intent repeat
thresholds, and LLM token pricing out of source code so every experiment is
governed by config/default_policy.json.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any


class PolicyError(ValueError):
    """Raised when a loop-budget policy violates a safety invariant."""


@dataclass(frozen=True)
class SuiteConfig:
    """Workflow counts across clean and adversarial cohorts."""

    clean_linear_count: int = 12
    exact_cycle_count: int = 10
    semantic_drift_count: int = 10
    write_retry_count: int = 8


@dataclass(frozen=True)
class LimitsConfig:
    """Recursion, token-budget, cycle-repeat, and side-effect thresholds."""

    naive_max_steps: int = 25
    max_tokens_per_workflow: int = 12000
    max_same_exact_hash: int = 2
    max_same_canonical_intent: int = 2
    max_non_idempotent_repeats: int = 0


@dataclass(frozen=True)
class PricingConfig:
    """Token USD pricing per 1,000 input/output tokens."""

    input_usd_per_1k: float = 0.01
    output_usd_per_1k: float = 0.03


@dataclass(frozen=True)
class BudgetPolicy:
    """Complete validated configuration for an agent loop-budget audit."""

    seed: int = 42
    suite: SuiteConfig = SuiteConfig()
    limits: LimitsConfig = LimitsConfig()
    pricing: PricingConfig = PricingConfig()

    def validate(self) -> None:
        """Validate all policy constraints before executing any workflow."""
        if self.seed < 0:
            raise PolicyError("seed must be non-negative")
        s = self.suite
        counts = (
            s.clean_linear_count,
            s.exact_cycle_count,
            s.semantic_drift_count,
            s.write_retry_count,
        )
        if any(c < 1 for c in counts):
            raise PolicyError("every workflow cohort count must be at least 1")

        lim = self.limits
        if lim.naive_max_steps < 5 or lim.naive_max_steps > 200:
            raise PolicyError("naive_max_steps must be between 5 and 200")
        if lim.max_tokens_per_workflow < 500:
            raise PolicyError("max_tokens_per_workflow must be at least 500")
        if lim.max_same_exact_hash < 1:
            raise PolicyError("max_same_exact_hash must be at least 1")
        if lim.max_same_canonical_intent < 1:
            raise PolicyError("max_same_canonical_intent must be at least 1")
        if lim.max_non_idempotent_repeats < 0:
            raise PolicyError("max_non_idempotent_repeats must be non-negative")

        pr = self.pricing
        if pr.input_usd_per_1k <= 0.0 or pr.output_usd_per_1k <= 0.0:
            raise PolicyError("token pricing rates must be strictly positive")

    def with_overrides(
        self,
        *,
        max_tokens_per_workflow: int | None = None,
        max_same_canonical_intent: int | None = None,
        naive_max_steps: int | None = None,
    ) -> BudgetPolicy:
        """Return a validated copy with selected limits overridden."""
        new_lim = replace(
            self.limits,
            max_tokens_per_workflow=(
                max_tokens_per_workflow
                if max_tokens_per_workflow is not None
                else self.limits.max_tokens_per_workflow
            ),
            max_same_canonical_intent=(
                max_same_canonical_intent
                if max_same_canonical_intent is not None
                else self.limits.max_same_canonical_intent
            ),
            naive_max_steps=(
                naive_max_steps
                if naive_max_steps is not None
                else self.limits.naive_max_steps
            ),
        )
        updated = replace(self, limits=new_lim)
        updated.validate()
        return updated


def _require_dict(raw: dict[str, Any], key: str) -> dict[str, Any]:
    val = raw.get(key, {})
    if not isinstance(val, dict):
        raise PolicyError(f"policy section '{key}' must be a JSON object")
    return val


def load_policy(path: str | Path) -> BudgetPolicy:
    """Load and validate a BudgetPolicy from a JSON file."""
    p = Path(path)
    if not p.is_file():
        raise PolicyError(f"policy file not found: {p}")
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PolicyError(f"invalid JSON in policy file: {exc}") from exc
    if not isinstance(raw, dict):
        raise PolicyError("policy root must be a JSON object")

    try:
        policy = BudgetPolicy(
            seed=int(raw.get("seed", 42)),
            suite=SuiteConfig(**_require_dict(raw, "suite")),
            limits=LimitsConfig(**_require_dict(raw, "limits")),
            pricing=PricingConfig(**_require_dict(raw, "pricing")),
        )
    except TypeError as exc:
        raise PolicyError(f"unexpected field in policy JSON: {exc}") from exc

    policy.validate()
    return policy
