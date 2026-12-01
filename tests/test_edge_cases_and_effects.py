"""Additional edge-case and effect-class property tests for langgraph-loop-budget."""

from __future__ import annotations

import unittest

from langgraph_loop_budget.config import BudgetPolicy, LimitsConfig, PricingConfig, SuiteConfig
from langgraph_loop_budget.graph import (
    VOLATILE_ARG_KEYS,
    GraphStep,
    ToolEffectClass,
    WorkflowSpec,
    canonical_intent_hash,
    exact_step_hash,
    write_lock_key,
)
from langgraph_loop_budget.guard import execute_workflow, run_budget_audit
from langgraph_loop_budget.workflows import generate_workflows


class TestEffectClassesAndEdgeCases(unittest.TestCase):
    def _custom_step(
        self,
        idx: int,
        effect: ToolEffectClass,
        args: dict,
        *,
        in_tok: int = 1000,
        out_tok: int = 200,
        productive: bool = True,
        idem_key: str | None = None,
    ) -> GraphStep:
        return GraphStep(
            step_index=idx,
            node_name="worker",
            tool_name="op_tool",
            effect_class=effect,
            entity_id="ENT-1",
            intent_bucket="act",
            raw_args=args,
            input_tokens=in_tok,
            output_tokens=out_tok,
            is_productive=productive,
            idempotency_key=idem_key,
        )

    def test_idempotent_write_is_not_blocked_by_non_idempotent_write_lock(self) -> None:
        wf = WorkflowSpec(
            workflow_id="WF-IDEM",
            cohort="clean_linear",
            expected_clean_completion=True,
            productive_steps=2,
            steps=(
                self._custom_step(0, ToolEffectClass.IDEMPOTENT_WRITE, {"v": 1}, idem_key="k1"),
                self._custom_step(1, ToolEffectClass.IDEMPOTENT_WRITE, {"v": 2}, idem_key="k1"),
            ),
        )
        tr = execute_workflow(wf, "canonical_budget_guard", BudgetPolicy())
        self.assertEqual(tr.status, "COMPLETED")
        self.assertEqual(tr.duplicate_writes, 0)

    def test_non_idempotent_write_blocked_on_second_call_even_with_different_args(self) -> None:
        wf = WorkflowSpec(
            workflow_id="WF-NONIDEM",
            cohort="write_retry_storm",
            expected_clean_completion=False,
            productive_steps=1,
            steps=(
                self._custom_step(0, ToolEffectClass.NON_IDEMPOTENT_WRITE, {"retry_id": 0}),
                self._custom_step(
                    1, ToolEffectClass.NON_IDEMPOTENT_WRITE, {"retry_id": 1}, productive=False
                ),
            ),
        )
        tr = execute_workflow(wf, "canonical_budget_guard", BudgetPolicy())
        self.assertEqual(tr.status, "HALTED")
        self.assertEqual(tr.halt_reason, "write_idempotency_lock")
        self.assertEqual(tr.duplicate_writes, 0)

    def test_non_idempotent_write_allowed_once_per_distinct_entity(self) -> None:
        s1 = GraphStep(
            0, "exec", "issue_refund", ToolEffectClass.NON_IDEMPOTENT_WRITE,
            "PAY-1", "refund", {"id": "PAY-1"}, 800, 100, True, "refund:PAY-1"
        )
        s2 = GraphStep(
            1, "exec", "issue_refund", ToolEffectClass.NON_IDEMPOTENT_WRITE,
            "PAY-2", "refund", {"id": "PAY-2"}, 800, 100, True, "refund:PAY-2"
        )
        wf = WorkflowSpec("WF-TWO", "clean_linear", True, 2, (s1, s2))
        tr = execute_workflow(wf, "canonical_budget_guard", BudgetPolicy())
        self.assertEqual(tr.status, "COMPLETED")
        self.assertEqual(tr.steps_executed, 2)

    def test_exact_hash_guard_halts_on_exact_state_cycle(self) -> None:
        s = self._custom_step(0, ToolEffectClass.READ_ONLY, {"k": "v"})
        wf = WorkflowSpec("WF-CYC", "exact_state_cycle", False, 1, (s, s, s, s))
        tr = execute_workflow(wf, "exact_hash_guard", BudgetPolicy())
        self.assertEqual(tr.status, "HALTED")
        self.assertEqual(tr.halt_reason, "exact_state_cycle")
        self.assertEqual(tr.steps_executed, 2)

    def test_pre_call_token_circuit_breaker_prevents_exceeding_max_tokens(self) -> None:
        s1 = self._custom_step(0, ToolEffectClass.READ_ONLY, {"a": 1}, in_tok=600, out_tok=200)
        s2 = self._custom_step(1, ToolEffectClass.READ_ONLY, {"a": 2}, in_tok=600, out_tok=200)
        wf = WorkflowSpec("WF-BUD", "clean_linear", True, 2, (s1, s2))
        pol = BudgetPolicy(limits=LimitsConfig(max_tokens_per_workflow=1000))
        tr = execute_workflow(wf, "canonical_budget_guard", pol)
        self.assertEqual(tr.status, "HALTED")
        self.assertEqual(tr.halt_reason, "token_budget_exceeded")
        self.assertEqual(tr.total_tokens, 800)
        self.assertTrue(tr.false_halt)

    def test_all_volatile_keys_are_stripped_from_canonical_hash(self) -> None:
        base = self._custom_step(0, ToolEffectClass.READ_ONLY, {"stable": "x"})
        mutated_args = {"stable": "x", **{k: f"val-{k}" for k in VOLATILE_ARG_KEYS}}
        mutated = self._custom_step(1, ToolEffectClass.READ_ONLY, mutated_args)
        self.assertEqual(canonical_intent_hash(base), canonical_intent_hash(mutated))
        self.assertNotEqual(exact_step_hash(base), exact_step_hash(mutated))

    def test_exact_step_hash_is_16_hex_characters(self) -> None:
        h = exact_step_hash(self._custom_step(0, ToolEffectClass.READ_ONLY, {"a": 1}))
        self.assertEqual(len(h), 16)
        int(h, 16)

    def test_canonical_intent_hash_is_16_hex_characters(self) -> None:
        h = canonical_intent_hash(self._custom_step(0, ToolEffectClass.READ_ONLY, {"a": 1}))
        self.assertEqual(len(h), 16)
        int(h, 16)

    def test_write_lock_key_is_16_hex_characters(self) -> None:
        k = write_lock_key(self._custom_step(0, ToolEffectClass.NON_IDEMPOTENT_WRITE, {"a": 1}))
        self.assertEqual(len(k), 16)
        int(k, 16)

    def test_pricing_doubling_doubles_total_cost_usd(self) -> None:
        p1 = BudgetPolicy(pricing=PricingConfig(input_usd_per_1k=0.01, output_usd_per_1k=0.03))
        p2 = BudgetPolicy(pricing=PricingConfig(input_usd_per_1k=0.02, output_usd_per_1k=0.06))
        c1 = run_budget_audit(p1).summaries["canonical_budget_guard"].total_cost_usd
        c2 = run_budget_audit(p2).summaries["canonical_budget_guard"].total_cost_usd
        self.assertAlmostEqual(c2, c1 * 2.0, places=2)

    def test_naive_guard_hits_max_steps_on_every_adversarial_workflow(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        for t in rep.summaries["naive_max_steps"].traces:
            if t.cohort != "clean_linear":
                self.assertEqual(t.halt_reason, "max_steps_exceeded")
                self.assertEqual(t.steps_executed, 25)

    def test_clean_linear_completes_under_naive_max_steps(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        naive = rep.summaries["naive_max_steps"]
        self.assertEqual(naive.clean_completed, naive.clean_total)
        self.assertEqual(naive.false_halts, 0)

    def test_small_custom_suite_scales_proportionally(self) -> None:
        pol = BudgetPolicy(
            suite=SuiteConfig(
                clean_linear_count=2,
                exact_cycle_count=2,
                semantic_drift_count=2,
                write_retry_count=2,
            )
        )
        rep = run_budget_audit(pol)
        self.assertEqual(rep.total_workflows, 8)
        self.assertEqual(rep.summaries["canonical_budget_guard"].duplicate_writes, 0)

    def test_different_seeds_preserve_zero_duplicate_writes_under_canonical_guard(self) -> None:
        for seed in (1, 13, 99):
            rep = run_budget_audit(BudgetPolicy(seed=seed))
            self.assertEqual(rep.summaries["canonical_budget_guard"].duplicate_writes, 0)
            self.assertEqual(rep.summaries["canonical_budget_guard"].false_halts, 0)

    def test_exact_hash_guard_leaks_duplicate_writes_when_retry_id_increments(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        wrt_traces = [
            t
            for t in rep.summaries["exact_hash_guard"].traces
            if t.cohort == "write_retry_storm"
        ]
        self.assertTrue(all(t.duplicate_writes > 0 for t in wrt_traces))

    def test_wasted_token_percentage_is_bounded_between_zero_and_100(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        for s in rep.summaries.values():
            self.assertGreaterEqual(s.wasted_token_pct, 0.0)
            self.assertLessEqual(s.wasted_token_pct, 100.0)

    def test_empty_workflow_completes_with_zero_tokens_and_zero_cost(self) -> None:
        wf = WorkflowSpec("WF-EMPTY", "clean_linear", True, 0, ())
        tr = execute_workflow(wf, "canonical_budget_guard", BudgetPolicy())
        self.assertEqual(tr.status, "COMPLETED")
        self.assertEqual(tr.total_tokens, 0)
        self.assertEqual(tr.cost_usd, 0.0)

    def test_write_retry_storm_alternates_refund_and_email_tools(self) -> None:
        all_wfs = generate_workflows(SuiteConfig(), seed=42)
        tools = {w.steps[1].tool_name for w in all_wfs if w.cohort == "write_retry_storm"}
        self.assertEqual(tools, {"issue_refund", "send_customer_email"})

    def test_semantic_drift_steps_have_growing_input_tokens(self) -> None:
        all_wfs = generate_workflows(SuiteConfig(), seed=42)
        sem = next(w for w in all_wfs if w.cohort == "semantic_drift_cycle")
        self.assertGreater(sem.steps[5].input_tokens, sem.steps[2].input_tokens)

    def test_exact_cycle_steps_have_identical_raw_args_after_step_one(self) -> None:
        all_wfs = generate_workflows(SuiteConfig(), seed=42)
        exa = next(w for w in all_wfs if w.cohort == "exact_state_cycle")
        self.assertEqual(exa.steps[1].raw_args, exa.steps[2].raw_args)
        self.assertEqual(exa.steps[2].raw_args, exa.steps[3].raw_args)

    def test_naive_guard_wasted_share_exceeds_90_percent_on_default_suite(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        self.assertGreater(rep.summaries["naive_max_steps"].wasted_token_pct, 90.0)

    def test_canonical_guard_saves_over_3_million_tokens_vs_naive(self) -> None:
        rep = run_budget_audit(BudgetPolicy())
        saved = (
            rep.summaries["naive_max_steps"].total_tokens
            - rep.summaries["canonical_budget_guard"].total_tokens
        )
        self.assertGreater(saved, 3_000_000)


if __name__ == "__main__":
    unittest.main()
