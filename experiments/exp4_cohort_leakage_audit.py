"""Experiment 4: Per-cohort wasted tokens, leaked writes, and detection-step latency."""

from __future__ import annotations

import json
from pathlib import Path

from langgraph_loop_budget.config import load_policy
from langgraph_loop_budget.guard import GUARD_NAMES, run_budget_audit

ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = ROOT / "docs" / "experiments" / "exp4_cohort_leakage_audit.json"


def run() -> dict:
    policy = load_policy(ROOT / "config" / "default_policy.json")
    report = run_budget_audit(policy)

    cohorts = (
        "clean_linear",
        "exact_state_cycle",
        "semantic_drift_cycle",
        "write_retry_storm",
    )
    rows: list[dict] = []
    for cohort in cohorts:
        entry: dict = {"cohort": cohort}
        for gname in GUARD_NAMES:
            traces = [t for t in report.summaries[gname].traces if t.cohort == cohort]
            entry[gname] = {
                "workflows": len(traces),
                "wasted_tokens": sum(t.wasted_tokens for t in traces),
                "duplicate_writes": sum(t.duplicate_writes for t in traces),
                "avg_steps": round(sum(t.steps_executed for t in traces) / len(traces), 2),
                "false_halts": sum(1 for t in traces if t.false_halt),
            }
        rows.append(entry)

    payload = {
        "experiment": "exp4_cohort_leakage_audit",
        "seed": policy.seed,
        "cohorts": rows,
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
