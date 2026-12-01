"""Property tests for CLI comparison output, JSON export, SQLite, and exit codes."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from langgraph_loop_budget.cli import main

REPO_ROOT = Path(__file__).resolve().parents[1]


class TestCLI(unittest.TestCase):
    def test_cli_compare_mode_and_sqlite_export_return_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "traces.sqlite"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["audit", "--compare", "--sqlite-out", str(db)])
            self.assertEqual(rc, 0)
            out = buf.getvalue()
            self.assertIn("canonical_budget_guard", out)
            self.assertIn("exact_hash_guard", out)
            self.assertTrue(db.is_file())

    def test_cli_json_mode_returns_all_three_guards(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["audit", "--json"])
        self.assertEqual(rc, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["total_workflows"], 40)
        self.assertEqual(data["guards"]["canonical_budget_guard"]["duplicate_writes"], 0)

    def test_cli_gate_returns_exit_2_on_exact_hash_guard(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["audit", "--gate-guard", "exact_hash_guard"])
        self.assertEqual(rc, 2)

    def test_cli_gate_returns_exit_0_on_canonical_budget_guard(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = main(["audit", "--gate-guard", "canonical_budget_guard"])
        self.assertEqual(rc, 0)

    def test_cli_returns_exit_3_on_missing_policy(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            rc = main(["audit", "--policy", str(REPO_ROOT / "config" / "missing.json")])
        self.assertEqual(rc, 3)
        self.assertIn("Policy error:", err.getvalue())

    def test_streamlit_bundle_loader_reads_json_directory(self) -> None:
        if str(REPO_ROOT) not in sys.path:
            sys.path.insert(0, str(REPO_ROOT))
        from app.streamlit_app import load_experiment_bundle

        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "exp1.json").write_text(json.dumps({"ok": 1}), encoding="utf-8")
            self.assertEqual(load_experiment_bundle(Path(tmp)), {"exp1": {"ok": 1}})


if __name__ == "__main__":
    unittest.main()
