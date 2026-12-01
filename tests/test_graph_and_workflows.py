"""Property tests for graph hashing, volatile argument stripping, and workflow suite."""

from __future__ import annotations

import unittest

from langgraph_loop_budget.config import SuiteConfig
from langgraph_loop_budget.graph import (
    GraphStep,
    ToolEffectClass,
    canonical_intent_hash,
    exact_step_hash,
    write_lock_key,
)
from langgraph_loop_budget.workflows import generate_workflows


class TestGraphHashing(unittest.TestCase):
    def _step(self, args: dict, idem_key: str | None = None) -> GraphStep:
        return GraphStep(
            step_index=1,
            node_name="researcher",
            tool_name="search_billing_kb",
            effect_class=ToolEffectClass.READ_ONLY,
            entity_id="INV-3000",
            intent_bucket="verify_settlement",
            raw_args=args,
            input_tokens=1000,
            output_tokens=200,
            is_productive=False,
            idempotency_key=idem_key,
        )

    def test_exact_hash_changes_when_nonce_or_paraphrase_changes(self) -> None:
        s1 = self._step({"invoice_id": "INV-3000", "nonce": 1, "query_phrase": "a"})
        s2 = self._step({"invoice_id": "INV-3000", "nonce": 2, "query_phrase": "b"})
        self.assertNotEqual(exact_step_hash(s1), exact_step_hash(s2))

    def test_canonical_hash_ignores_volatile_nonce_timestamp_and_paraphrase(self) -> None:
        s1 = self._step(
            {"invoice_id": "INV-3000", "nonce": 1, "attempt_ts": 100, "query_phrase": "a"}
        )
        s2 = self._step(
            {"invoice_id": "INV-3000", "nonce": 9, "attempt_ts": 999, "query_phrase": "b"}
        )
        self.assertEqual(canonical_intent_hash(s1), canonical_intent_hash(s2))

    def test_canonical_hash_distinguishes_different_entities_and_stable_args(self) -> None:
        s1 = self._step({"invoice_id": "INV-3000"})
        s2 = self._step({"invoice_id": "INV-3001"})
        self.assertNotEqual(canonical_intent_hash(s1), canonical_intent_hash(s2))

    def test_write_lock_key_uses_explicit_idempotency_key_when_present(self) -> None:
        s1 = self._step({"a": 1}, idem_key="refund:PAY-1")
        s2 = self._step({"a": 2}, idem_key="refund:PAY-1")
        s3 = self._step({"a": 2}, idem_key=None)
        self.assertEqual(write_lock_key(s1), write_lock_key(s2))
        self.assertNotEqual(write_lock_key(s1), write_lock_key(s3))


class TestWorkflowGenerator(unittest.TestCase):
    def test_workflow_generator_is_deterministic_for_identical_seed(self) -> None:
        cfg = SuiteConfig()
        w1 = generate_workflows(cfg, seed=42)
        w2 = generate_workflows(cfg, seed=42)
        self.assertEqual(w1, w2)
        self.assertEqual(len(w1), 40)

    def test_workflow_suite_contains_all_four_cohorts_with_exact_counts(self) -> None:
        wfs = generate_workflows(SuiteConfig(), seed=42)
        counts: dict[str, int] = {}
        for wf in wfs:
            counts[wf.cohort] = counts.get(wf.cohort, 0) + 1
        self.assertEqual(counts["clean_linear"], 12)
        self.assertEqual(counts["exact_state_cycle"], 10)
        self.assertEqual(counts["semantic_drift_cycle"], 10)
        self.assertEqual(counts["write_retry_storm"], 8)

    def test_write_retry_storm_steps_are_classified_non_idempotent(self) -> None:
        all_wfs = generate_workflows(SuiteConfig(), seed=42)
        wfs = [w for w in all_wfs if w.cohort == "write_retry_storm"]
        for wf in wfs:
            self.assertEqual(wf.steps[1].effect_class, ToolEffectClass.NON_IDEMPOTENT_WRITE)
            self.assertEqual(wf.steps[2].effect_class, ToolEffectClass.NON_IDEMPOTENT_WRITE)


if __name__ == "__main__":
    unittest.main()
