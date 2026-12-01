"""Additional property tests pinning monotonic token bounds, determinism, and cost invariants."""

from __future__ import annotations

import unittest

from langgraph_loop_budget.config import BudgetPolicy
from langgraph_loop_budget.guard import run_budget_audit


class TestBudgetInvariants(unittest.TestCase):
    def test_audit_is_bit_identical_across_repeated_runs(self) -> None:
        p = BudgetPolicy()
        r1 = run_budget_audit(p)
        r2 = run_budget_audit(p)
        for g in ("naive_max_steps", "exact_hash_guard", "canonical_budget_guard"):
            self.assertEqual(r1.summaries[g].total_tokens, r2.summaries[g].total_tokens)
            self.assertEqual(r1.summaries[g].duplicate_writes, r2.summaries[g].duplicate_writes)
            self.assertEqual(r1.summaries[g].total_cost_usd, r2.summaries[g].total_cost_usd)

    def test_wasted_tokens_never_exceed_total_tokens_for_any_workflow(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        for s in rep.summaries.values():
            for t in s.traces:
                self.assertGreaterEqual(t.wasted_tokens, 0)
                self.assertLessEqual(t.wasted_tokens, t.total_tokens)

    def test_every_workflow_respects_max_tokens_under_budgeted_guards(self) -> None:
        pol = BudgetPolicy().with_overrides(max_tokens_per_workflow=10000)
        rep = run_budget_audit(pol)
        for g in ("exact_hash_guard", "canonical_budget_guard"):
            for t in rep.summaries[g].traces:
                self.assertLessEqual(t.total_tokens, 10000)

    def test_every_workflow_respects_naive_max_steps_ceiling(self) -> None:
        pol = BudgetPolicy().with_overrides(naive_max_steps=15)
        rep = run_budget_audit(pol)
        for s in rep.summaries.values():
            for t in s.traces:
                self.assertLessEqual(t.steps_executed, 15)

    def test_higher_max_intent_monotonically_increases_or_preserves_wasted_tokens(self) -> None:
        w1 = run_budget_audit(
            BudgetPolicy().with_overrides(max_same_canonical_intent=1)
        ).summaries["canonical_budget_guard"].wasted_tokens
        w2 = run_budget_audit(
            BudgetPolicy().with_overrides(max_same_canonical_intent=2)
        ).summaries["canonical_budget_guard"].wasted_tokens
        w3 = run_budget_audit(
            BudgetPolicy().with_overrides(max_same_canonical_intent=3)
        ).summaries["canonical_budget_guard"].wasted_tokens
        self.assertLessEqual(w1, w2)
        self.assertLessEqual(w2, w3)

    def test_higher_max_intent_monotonically_reduces_or_preserves_false_halts(self) -> None:
        f1 = run_budget_audit(
            BudgetPolicy().with_overrides(max_same_canonical_intent=1)
        ).summaries["canonical_budget_guard"].false_halts
        f2 = run_budget_audit(
            BudgetPolicy().with_overrides(max_same_canonical_intent=2)
        ).summaries["canonical_budget_guard"].false_halts
        self.assertGreaterEqual(f1, f2)
        self.assertEqual(f2, 0)

    def test_clean_linear_workflows_burn_zero_wasted_tokens_under_all_guards(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        for s in rep.summaries.values():
            for t in s.traces:
                if t.cohort == "clean_linear":
                    self.assertEqual(t.wasted_tokens, 0)
                    self.assertEqual(t.duplicate_writes, 0)

    def test_exact_cycle_cohort_is_caught_by_both_exact_and_canonical_guards(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        for g in ("exact_hash_guard", "canonical_budget_guard"):
            for t in rep.summaries[g].traces:
                if t.cohort == "exact_state_cycle":
                    self.assertEqual(t.status, "HALTED")
                    self.assertLess(t.steps_executed, 5)

    def test_cost_usd_scales_strictly_with_token_spend(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        n = rep.summaries["naive_max_steps"].total_cost_usd
        e = rep.summaries["exact_hash_guard"].total_cost_usd
        c = rep.summaries["canonical_budget_guard"].total_cost_usd
        self.assertGreater(n, e)
        self.assertGreater(e, c)


if __name__ == "__main__":
    unittest.main()
