"""Command-line interface with guard comparison tables and strict exit codes.

Exit codes:
  0  Audit completed and gated guard had zero duplicate writes and zero false halts.
  2  Selected --gate-guard leaked duplicate writes or triggered false halts.
  3  Invalid CLI arguments or policy validation failure.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from langgraph_loop_budget.config import BudgetPolicy, PolicyError, load_policy
from langgraph_loop_budget.guard import GUARD_NAMES, BudgetAuditReport, run_budget_audit
from langgraph_loop_budget.storage import persist_budget_report

DEFAULT_POLICY_PATH = Path(__file__).resolve().parents[2] / "config" / "default_policy.json"


def _format_comparison(report: BudgetAuditReport) -> str:
    lim = report.policy.limits
    lines = [
        "LangGraph Loop Budget & Side-Effect Guard Audit",
        (
            f"Suite: {report.total_workflows} workflows | max_steps={lim.naive_max_steps} | "
            f"max_tokens={lim.max_tokens_per_workflow} | "
            f"max_intent={lim.max_same_canonical_intent}"
        ),
        "",
        (
            f"{'Guard Policy':<25} {'Total Tok':>10} {'Wasted Tok':>11} {'Waste %':>8} "
            f"{'Cost USD':>9} {'Dup Writes':>10} {'False Halts':>11}"
        ),
        f"{'-' * 25} {'-' * 10} {'-' * 11} {'-' * 8} {'-' * 9} {'-' * 10} {'-' * 11}",
    ]
    for gname in GUARD_NAMES:
        s = report.summaries[gname]
        lines.append(
            f"{gname:<25} {s.total_tokens:>10,d} {s.wasted_tokens:>11,d} "
            f"{s.wasted_token_pct:>7.2f}% ${s.total_cost_usd:>8.2f} "
            f"{s.duplicate_writes:>10d} {s.false_halts:>11d}"
        )

    naive = report.summaries["naive_max_steps"]
    exact = report.summaries["exact_hash_guard"]
    canon = report.summaries["canonical_budget_guard"]
    saved_tok = naive.total_tokens - canon.total_tokens
    saved_pct = round(100.0 * saved_tok / naive.total_tokens, 2) if naive.total_tokens else 0.0
    lines.extend(
        [
            "",
            (
                f"Canonical vs Naive: saved {saved_tok:,d} tokens ({saved_pct:.2f}%), "
                f"cut duplicate writes {naive.duplicate_writes} -> {canon.duplicate_writes}, "
                f"clean completion {canon.clean_completed}/{canon.clean_total}"
            ),
            (
                f"Exact-Hash blind spot: still burned {exact.wasted_tokens:,d} wasted tokens "
                f"({exact.wasted_token_pct:.2f}%) and leaked {exact.duplicate_writes} "
                "duplicate non-idempotent writes"
            ),
        ]
    )
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="langgraph-loop-budget",
        description="Cycle detection, token circuit breakers, and write locks for agent graphs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    audit_p = sub.add_parser("audit", help="Run three-guard loop-budget comparison audit.")
    audit_p.add_argument("--policy", default=str(DEFAULT_POLICY_PATH))
    audit_p.add_argument("--max-tokens", type=int, default=None)
    audit_p.add_argument("--max-intent", type=int, default=None)
    audit_p.add_argument("--compare", action="store_true")
    audit_p.add_argument("--json", action="store_true", dest="as_json")
    audit_p.add_argument("--sqlite-out", type=str, default=None)
    audit_p.add_argument("--gate-guard", choices=GUARD_NAMES, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint returning explicit exit codes."""
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        policy: BudgetPolicy = load_policy(args.policy)
        policy = policy.with_overrides(
            max_tokens_per_workflow=args.max_tokens,
            max_same_canonical_intent=args.max_intent,
        )
    except PolicyError as exc:
        print(f"Policy error: {exc}", file=sys.stderr)
        return 3

    report = run_budget_audit(policy)
    if args.sqlite_out:
        persist_budget_report(report, args.sqlite_out, run_id="cli-audit")

    if args.as_json:
        payload = {
            "total_workflows": report.total_workflows,
            "guards": {
                g: {
                    "total_tokens": s.total_tokens,
                    "wasted_tokens": s.wasted_tokens,
                    "wasted_token_pct": s.wasted_token_pct,
                    "total_cost_usd": s.total_cost_usd,
                    "duplicate_writes": s.duplicate_writes,
                    "false_halts": s.false_halts,
                    "clean_completed": s.clean_completed,
                    "clean_total": s.clean_total,
                }
                for g, s in report.summaries.items()
            },
        }
        print(json.dumps(payload, indent=2))
    else:
        print(_format_comparison(report))

    if args.gate_guard is not None:
        s = report.summaries[args.gate_guard]
        if s.duplicate_writes > 0 or s.false_halts > 0:
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
