"""Run all four deterministic agent-budget experiments and print a compact summary."""

from __future__ import annotations

from experiments import (
    exp1_guard_comparison,
    exp2_intent_threshold_tradeoff,
    exp3_budget_cap_frontier,
    exp4_cohort_leakage_audit,
)


def main() -> int:
    e1 = exp1_guard_comparison.run()
    e2 = exp2_intent_threshold_tradeoff.run()
    e3 = exp3_budget_cap_frontier.run()
    e4 = exp4_cohort_leakage_audit.run()

    print("Completed 4 deterministic experiments:")
    print(
        f"  Exp 1 (Guards):     Saved {e1['canonical_vs_naive_tokens_saved']:,d} tokens "
        f"({e1['canonical_vs_naive_tokens_saved_pct']}%) | "
        f"Exact-Hash dup writes={e1['guards']['exact_hash_guard']['duplicate_writes']}"
    )
    print(
        f"  Exp 2 (Intent Cap): cap=1 false_halts={e2['sweep'][0]['false_halts']} (0 waste) -> "
        f"cap=2 false_halts={e2['sweep'][1]['false_halts']} "
        f"({e2['sweep'][1]['wasted_tokens']:,d} waste)"
    )
    print(f"  Exp 3 (Budget Cap): {len(e3['sweep'])} token ceilings swept")
    print(f"  Exp 4 (Cohorts):    {len(e4['cohorts'])} cohorts profiled across 3 guards")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
