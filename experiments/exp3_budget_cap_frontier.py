"""Experiment 3: Per-workflow token-budget ceiling sweep across exact and canonical guards."""

from __future__ import annotations

import json
from pathlib import Path

from langgraph_loop_budget.config import load_policy
from langgraph_loop_budget.guard import run_budget_audit
from langgraph_loop_budget.workflows import generate_workflows

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "docs" / "experiments" / "exp3_budget_cap_frontier.json"


def run() -> dict:
    base = load_policy(ROOT / "config" / "default_policy.json")
    wfs = generate_workflows(base.suite, max_steps_horizon=30, seed=base.seed)
    caps = (4000, 6000, 8000, 12000, 20000, 40000)
    sweep: list[dict] = []

    for cap in caps:
        pol = base.with_overrides(max_tokens_per_workflow=cap)
        rep = run_budget_audit(pol, workflows=wfs)
        ex = rep.summaries["exact_hash_guard"]
        ca = rep.summaries["canonical_budget_guard"]
        sweep.append(
            {
                "max_tokens_per_workflow": cap,
                "exact_wasted_tokens": ex.wasted_tokens,
                "exact_duplicate_writes": ex.duplicate_writes,
                "exact_false_halts": ex.false_halts,
                "canonical_wasted_tokens": ca.wasted_tokens,
                "canonical_duplicate_writes": ca.duplicate_writes,
                "canonical_false_halts": ca.false_halts,
                "canonical_cost_usd": ca.total_cost_usd,
            }
        )

    payload = {
        "experiment": "exp3_budget_cap_frontier",
        "seed": base.seed,
        "sweep": sweep,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
