"""Property tests for policy validation, overrides, and SQLite budget views."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from langgraph_loop_budget.config import (
    BudgetPolicy,
    LimitsConfig,
    PolicyError,
    PricingConfig,
    SuiteConfig,
    load_policy,
)
from langgraph_loop_budget.guard import run_budget_audit
from langgraph_loop_budget.storage import persist_budget_report, query_guard_summary

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestPolicyValidation(unittest.TestCase):
    def test_default_policy_loads_and_validates(self) -> None:
        p = load_policy(REPO_ROOT / "config" / "default_policy.json")
        self.assertEqual(p.seed, 42)
        self.assertEqual(p.limits.naive_max_steps, 25)
        self.assertEqual(p.limits.max_tokens_per_workflow, 12000)

    def test_missing_policy_raises_policy_error(self) -> None:
        with self.assertRaises(PolicyError):
            load_policy(REPO_ROOT / "config" / "missing.json")

    def test_malformed_json_raises_policy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.json"
            p.write_text("{bad", encoding="utf-8")
            with self.assertRaises(PolicyError):
                load_policy(p)

    def test_non_object_root_raises_policy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "list.json"
            p.write_text("[1, 2]", encoding="utf-8")
            with self.assertRaises(PolicyError):
                load_policy(p)

    def test_non_object_section_raises_policy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "sec.json"
            p.write_text(json.dumps({"limits": "bad"}), encoding="utf-8")
            with self.assertRaises(PolicyError):
                load_policy(p)

    def test_unknown_field_raises_policy_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "extra.json"
            p.write_text(json.dumps({"limits": {"bad_key": 1}}), encoding="utf-8")
            with self.assertRaises(PolicyError):
                load_policy(p)

    def test_negative_seed_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(seed=-1).validate()

    def test_zero_cohort_count_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(suite=SuiteConfig(clean_linear_count=0)).validate()

    def test_invalid_naive_max_steps_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(limits=LimitsConfig(naive_max_steps=2)).validate()

    def test_small_max_tokens_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(limits=LimitsConfig(max_tokens_per_workflow=100)).validate()

    def test_invalid_exact_hash_limit_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(limits=LimitsConfig(max_same_exact_hash=0)).validate()

    def test_invalid_canonical_intent_limit_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(limits=LimitsConfig(max_same_canonical_intent=0)).validate()

    def test_negative_non_idempotent_repeats_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(limits=LimitsConfig(max_non_idempotent_repeats=-1)).validate()

    def test_non_positive_pricing_rejected(self) -> None:
        with self.assertRaises(PolicyError):
            BudgetPolicy(pricing=PricingConfig(input_usd_per_1k=0.0)).validate()
        with self.assertRaises(PolicyError):
            BudgetPolicy(pricing=PricingConfig(output_usd_per_1k=-0.01)).validate()

    def test_with_overrides_returns_new_validated_policy(self) -> None:
        base = BudgetPolicy()
        mod = base.with_overrides(
            max_tokens_per_workflow=8000,
            max_same_canonical_intent=1,
            naive_max_steps=15,
        )
        self.assertEqual(mod.limits.max_tokens_per_workflow, 8000)
        self.assertEqual(mod.limits.max_same_canonical_intent, 1)
        self.assertEqual(mod.limits.naive_max_steps, 15)
        self.assertEqual(base.limits.max_tokens_per_workflow, 12000)


class TestSQLiteStorage(unittest.TestCase):
    def test_persist_and_query_views_match_python_totals(self) -> None:
        report = run_budget_audit(BudgetPolicy())
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "budget.sqlite"
            persist_budget_report(report, db, run_id="r1")
            persist_budget_report(report, db, run_id="r1")
            rows = query_guard_summary(db, "r1")
            self.assertEqual(len(rows), 3)
            for row in rows:
                s = report.summaries[row["guard_name"]]
                self.assertEqual(row["total_tokens"], s.total_tokens)
                self.assertEqual(row["wasted_tokens"], s.wasted_tokens)
                self.assertEqual(row["duplicate_writes"], s.duplicate_writes)

            conn = sqlite3.connect(str(db))
            try:
                cohorts = conn.execute(
                    "SELECT COUNT(*) FROM v_cohort_leakage WHERE run_id = ?",
                    ("r1",),
                ).fetchone()
                self.assertEqual(cohorts[0], 12)
            finally:
                conn.close()


if __name__ == "__main__":
    unittest.main()
