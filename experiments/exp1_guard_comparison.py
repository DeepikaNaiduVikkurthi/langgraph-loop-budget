"""Experiment 1: Three-guard comparison across 40 clean and adversarial workflows."""

from __future__ import annotations

import json
from pathlib import Path

from langgraph_loop_budget.config import load_policy
from langgraph_loop_budget.guard import GUARD_NAMES, run_budget_audit

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "docs" / "experiments" / "exp1_guard_comparison.json"


def run() -> dict:
    policy = load_policy(ROOT / "config" / "default_policy.json")
    report = run_budget_audit(policy)

    naive = report.summaries["naive_max_steps"]
    canon = report.summaries["canonical_budget_guard"]
    saved_tok = naive.total_tokens - canon.total_tokens
    saved_pct = round(100.0 * saved_tok / naive.total_tokens, 2)

    payload = {
        "experiment": "exp1_guard_comparison",
        "seed": policy.seed,
        "total_workflows": report.total_workflows,
        "naive_max_steps": policy.limits.naive_max_steps,
        "max_tokens_per_workflow": policy.limits.max_tokens_per_workflow,
        "max_same_canonical_intent": policy.limits.max_same_canonical_intent,
        "canonical_vs_naive_tokens_saved": saved_tok,
        "canonical_vs_naive_tokens_saved_pct": saved_pct,
        "guards": {
            g: {
                "total_tokens": report.summaries[g].total_tokens,
                "wasted_tokens": report.summaries[g].wasted_tokens,
                "wasted_token_pct": report.summaries[g].wasted_token_pct,
                "total_cost_usd": report.summaries[g].total_cost_usd,
                "duplicate_writes": report.summaries[g].duplicate_writes,
                "clean_completed": report.summaries[g].clean_completed,
                "clean_total": report.summaries[g].clean_total,
                "false_halts": report.summaries[g].false_halts,
            }
            for g in GUARD_NAMES
        },
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
