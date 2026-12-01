"""Property tests for three-guard execution, write locks, and false-halt trade-offs."""

from __future__ import annotations

import unittest

from langgraph_loop_budget.config import BudgetPolicy
from langgraph_loop_budget.guard import execute_workflow, run_budget_audit
from langgraph_loop_budget.workflows import generate_workflows


class TestGuardPolicies(unittest.TestCase):
    def test_canonical_guard_eliminates_duplicate_writes_and_cuts_over_90_pct_tokens(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        naive = rep.summaries["naive_max_steps"]
        exact = rep.summaries["exact_hash_guard"]
        canon = rep.summaries["canonical_budget_guard"]

        self.assertGreater(naive.duplicate_writes, 100)
        self.assertGreater(exact.duplicate_writes, 0)
        self.assertEqual(canon.duplicate_writes, 0)
        self.assertEqual(canon.false_halts, 0)
        self.assertEqual(canon.clean_completed, canon.clean_total)
        self.assertLess(canon.total_tokens, naive.total_tokens * 0.10)

    def test_exact_hash_guard_fails_to_stop_semantic_drift_before_budget_cap(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        sem_traces = [
            t
            for t in rep.summaries["exact_hash_guard"].traces
            if t.cohort == "semantic_drift_cycle"
        ]
        for t in sem_traces:
            self.assertEqual(t.halt_reason, "token_budget_exceeded")

    def test_canonical_guard_halts_semantic_drift_via_canonical_intent_cycle(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        sem_traces = [
            t
            for t in rep.summaries["canonical_budget_guard"].traces
            if t.cohort == "semantic_drift_cycle"
        ]
        for t in sem_traces:
            self.assertEqual(t.halt_reason, "canonical_intent_cycle")

    def test_canonical_guard_halts_write_retry_storm_via_write_idempotency_lock(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        wrt_traces = [
            t
            for t in rep.summaries["canonical_budget_guard"].traces
            if t.cohort == "write_retry_storm"
        ]
        for t in wrt_traces:
            self.assertEqual(t.halt_reason, "write_idempotency_lock")
            self.assertEqual(t.duplicate_writes, 0)

    def test_max_intent_1_causes_3_false_halts_on_clean_refinements(self) -> None:
        pol = BudgetPolicy().with_overrides(max_same_canonical_intent=1)
        rep = run_budget_audit(pol)
        canon = rep.summaries["canonical_budget_guard"]
        self.assertEqual(canon.false_halts, 3)
        self.assertEqual(canon.wasted_tokens, 0)

    def test_tight_token_budget_truncates_clean_workflows_with_false_halts(self) -> None:
        pol = BudgetPolicy().with_overrides(max_tokens_per_workflow=2500)
        rep = run_budget_audit(pol)
        self.assertGreater(rep.summaries["canonical_budget_guard"].false_halts, 0)

    def test_unknown_guard_name_raises_value_error(self) -> None:
        wf = generate_workflows(BudgetPolicy().suite, seed=42)[0]
        with self.assertRaises(ValueError):
            execute_workflow(wf, "nonexistent_guard", BudgetPolicy())


if __name__ == "__main__":
    unittest.main()
