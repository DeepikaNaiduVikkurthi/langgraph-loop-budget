"""SQLite persistence layer applying sql/schema.sql and sql/budget_views.sql.

Persists workflow trace summaries and leaked side-effect counts so FinOps and
reliability teams can query guard efficiency with standard SQL.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langgraph_loop_budget.guard import BudgetAuditReport

_REPO_ROOT = Path(__file__).resolve().parents[2]
_DEFAULT_SCHEMA = _REPO_ROOT / "sql" / "schema.sql"
_DEFAULT_VIEWS = _REPO_ROOT / "sql" / "budget_views.sql"


def persist_budget_report(
    report: BudgetAuditReport,
    db_path: str | Path,
    run_id: str = "run-default",
    *,
    schema_path: Path = _DEFAULT_SCHEMA,
    views_path: Path = _DEFAULT_VIEWS,
) -> Path:
    """Write a BudgetAuditReport to SQLite and create analytical views."""
    target = Path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target))
    try:
        conn.executescript(schema_path.read_text(encoding="utf-8"))
        conn.executescript(views_path.read_text(encoding="utf-8"))

        created_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        lim = report.policy.limits
        conn.execute("DELETE FROM workflow_traces WHERE run_id = ?", (run_id,))
        conn.execute("DELETE FROM budget_runs WHERE run_id = ?", (run_id,))
        conn.execute(
            """
            INSERT INTO budget_runs (
                run_id, created_utc, seed, total_workflows,
                naive_max_steps, max_tokens_per_workflow,
                max_same_canonical_intent
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                created_utc,
                report.policy.seed,
                report.total_workflows,
                lim.naive_max_steps,
                lim.max_tokens_per_workflow,
                lim.max_same_canonical_intent,
            ),
        )
        rows = [
            (
                run_id,
                t.guard_name,
                t.workflow_id,
                t.cohort,
                t.status,
                t.halt_reason,
                t.steps_executed,
                t.total_tokens,
                t.wasted_tokens,
                t.cost_usd,
                t.duplicate_writes,
                int(t.false_halt),
            )
            for summary in report.summaries.values()
            for t in summary.traces
        ]
        conn.executemany(
            """
            INSERT INTO workflow_traces (
                run_id, guard_name, workflow_id, cohort, status, halt_reason,
                steps_executed, total_tokens, wasted_tokens, cost_usd,
                duplicate_writes, false_halt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        conn.commit()
    finally:
        conn.close()
    return target


def query_guard_summary(db_path: str | Path, run_id: str) -> list[dict[str, Any]]:
    """Read aggregated guard summary rows from SQL view v_guard_summary."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT guard_name, workflows, total_tokens, wasted_tokens,
                   wasted_token_pct, total_cost_usd, duplicate_writes, false_halts
            FROM v_guard_summary
            WHERE run_id = ?
            ORDER BY total_tokens DESC, guard_name ASC
            """,
            (run_id,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
