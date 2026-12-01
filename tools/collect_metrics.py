"""Collect verified test, coverage, and experiment metrics into docs/metrics.json."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = ROOT / "docs" / "experiments"
OUT_PATH = ROOT / "docs" / "metrics.json"


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"required report missing: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def _run_cmd(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Collect verified agent budget metrics.")
    parser.add_argument("--skip-tests", action="store_true")
    parser.add_argument("--skip-experiments", action="store_true")
    args = parser.parse_args(argv)

    if not args.skip_tests:
        _run_cmd(
            [
                sys.executable,
                "tools/run_tests.py",
                "--junit",
                "reports/junit.xml",
                "--coverage-json",
                "reports/coverage.json",
            ]
        )

    if not args.skip_experiments:
        _run_cmd([sys.executable, "experiments/run_all.py"])

    cov = _load_json(ROOT / "reports" / "coverage.json")
    exp1 = _load_json(EXP_DIR / "exp1_guard_comparison.json")
    exp2 = _load_json(EXP_DIR / "exp2_intent_threshold_tradeoff.json")
    exp3 = _load_json(EXP_DIR / "exp3_budget_cap_frontier.json")
    exp4 = _load_json(EXP_DIR / "exp4_cohort_leakage_audit.json")

    g = exp1["guards"]
    e2 = {row["max_same_canonical_intent"]: row for row in exp2["sweep"]}
    e3 = {row["max_tokens_per_workflow"]: row for row in exp3["sweep"]}
    e4 = {row["cohort"]: row for row in exp4["cohorts"]}

    metrics = {
        "tests_total": cov["tests_total"],
        "coverage_line_pct": cov["coverage_line_pct"],
        "total_workflows": exp1["total_workflows"],
        "naive_total_tokens": g["naive_max_steps"]["total_tokens"],
        "naive_wasted_tokens": g["naive_max_steps"]["wasted_tokens"],
        "naive_wasted_pct": g["naive_max_steps"]["wasted_token_pct"],
        "naive_cost_usd": round(g["naive_max_steps"]["total_cost_usd"], 2),
        "naive_dup_writes": g["naive_max_steps"]["duplicate_writes"],
        "exact_wasted_tokens": g["exact_hash_guard"]["wasted_tokens"],
        "exact_wasted_pct": g["exact_hash_guard"]["wasted_token_pct"],
        "exact_dup_writes": g["exact_hash_guard"]["duplicate_writes"],
        "canonical_total_tokens": g["canonical_budget_guard"]["total_tokens"],
        "canonical_wasted_tokens": g["canonical_budget_guard"]["wasted_tokens"],
        "canonical_wasted_pct": g["canonical_budget_guard"]["wasted_token_pct"],
        "canonical_cost_usd": round(g["canonical_budget_guard"]["total_cost_usd"], 2),
        "canonical_saved_tokens": exp1["canonical_vs_naive_tokens_saved"],
        "canonical_saved_pct": exp1["canonical_vs_naive_tokens_saved_pct"],
        "cap1_false_halts": e2[1]["false_halts"],
        "cap1_clean_completed": e2[1]["clean_completed"],
        "cap4_wasted_tokens": e2[4]["wasted_tokens"],
        "cap40k_exact_wasted_tokens": e3[40000]["exact_wasted_tokens"],
        "cap40k_exact_dup_writes": e3[40000]["exact_duplicate_writes"],
        "cap8k_canonical_false_halts": e3[8000]["canonical_false_halts"],
        "sem_drift_exact_wasted": e4["semantic_drift_cycle"]["exact_hash_guard"]["wasted_tokens"],
        "sem_drift_canon_wasted": e4["semantic_drift_cycle"]["canonical_budget_guard"][
            "wasted_tokens"
        ],
    }

    anchors = {
        "tests_total": ["{} tests"],
        "coverage_line_pct": ["{}% line coverage"],
        "total_workflows": ["{} workflows"],
        "naive_total_tokens": ["{} total tokens"],
        "naive_wasted_tokens": ["{} wasted tokens under naive"],
        "naive_wasted_pct": ["{}% wasted tokens"],
        "naive_cost_usd": ["${} under naive"],
        "naive_dup_writes": ["{} duplicate non-idempotent writes"],
        "exact_wasted_tokens": ["{} wasted tokens under exact-hash"],
        "exact_wasted_pct": ["{}% exact-hash waste"],
        "exact_dup_writes": ["{} leaked duplicate writes"],
        "canonical_total_tokens": ["{} canonical tokens"],
        "canonical_wasted_tokens": ["{} residual wasted tokens"],
        "canonical_wasted_pct": ["{}% residual waste"],
        "canonical_cost_usd": ["${} with canonical"],
        "canonical_saved_tokens": ["saves {} tokens"],
        "canonical_saved_pct": ["{}% token reduction"],
        "cap1_false_halts": ["{} false halts at max_intent=1"],
        "cap1_clean_completed": ["{}/12 clean workflows"],
        "cap4_wasted_tokens": ["{} wasted tokens at max_intent=4"],
        "cap40k_exact_wasted_tokens": ["{} wasted tokens at 40k ceiling"],
        "cap40k_exact_dup_writes": ["{} duplicate writes at 40k ceiling"],
        "cap8k_canonical_false_halts": ["{} clean workflows truncated at 8k"],
        "sem_drift_exact_wasted": ["{} semantic-drift tokens under exact-hash"],
        "sem_drift_canon_wasted": ["{} semantic-drift tokens under canonical"],
    }

    payload = {
        "metrics": metrics,
        "anchors": anchors,
        "checked_documents": [
            "README.md",
            "CHANGELOG.md",
            "docs/adr/ADR-001-canonical-intent-fingerprinting-over-max-steps.md",
            "docs/adr/ADR-002-pre-call-token-circuit-breaker-and-usd-pricing.md",
            "docs/adr/ADR-003-boring-stdlib-state-machine-and-optional-langgraph-adapters.md",
            "docs/adr/ADR-004-tool-effect-classes-and-write-idempotency-locks.md",
            "docs/adr/ADR-005-offline-replay-boundary.md",
        ],
        "note": "Every value is produced by running the test suite and deterministic experiments.",
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(metrics)} verified metrics to {OUT_PATH.relative_to(ROOT)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
