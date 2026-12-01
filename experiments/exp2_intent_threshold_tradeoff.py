"""Experiment 2: Canonical intent repeat cap sweep (false halts vs. wasted tokens)."""

from __future__ import annotations

import json
from pathlib import Path

from langgraph_loop_budget.config import load_policy
from langgraph_loop_budget.guard import run_budget_audit
from langgraph_loop_budget.workflows import generate_workflows

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "docs" / "experiments" / "exp2_intent_threshold_tradeoff.json"


def run() -> dict:
    base = load_policy(ROOT / "config" / "default_policy.json")
    wfs = generate_workflows(base.suite, max_steps_horizon=30, seed=base.seed)
    sweep: list[dict] = []

    for cap in (1, 2, 3, 4):
        pol = base.with_overrides(max_same_canonical_intent=cap)
        rep = run_budget_audit(pol, workflows=wfs)
        c = rep.summaries["canonical_budget_guard"]
        sweep.append(
            {
                "max_same_canonical_intent": cap,
                "total_tokens": c.total_tokens,
                "wasted_tokens": c.wasted_tokens,
                "wasted_token_pct": c.wasted_token_pct,
                "total_cost_usd": c.total_cost_usd,
                "false_halts": c.false_halts,
                "clean_completed": c.clean_completed,
                "clean_total": c.clean_total,
                "duplicate_writes": c.duplicate_writes,
            }
        )

    payload = {
        "experiment": "exp2_intent_threshold_tradeoff",
        "seed": base.seed,
        "sweep": sweep,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
