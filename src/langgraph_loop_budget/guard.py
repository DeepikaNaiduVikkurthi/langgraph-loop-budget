"""Execution harness comparing naive_max_steps, exact_hash_guard, and canonical_budget_guard.

Prices every guard across four concrete operational outcomes:
1. Total tokens spent and wasted-token share (% burned after last productive step).
2. USD spend under configured GPT-4 token rates.
3. Leaked duplicate NON_IDEMPOTENT_WRITE side effects.
4. False halts on clean linear workflows (exposing overly aggressive cycle caps).
"""

from __future__ import annotations

from dataclasses import dataclass

from langgraph_loop_budget.config import BudgetPolicy
from langgraph_loop_budget.graph import (
    ToolEffectClass,
    WorkflowSpec,
    canonical_intent_hash,
    exact_step_hash,
    write_lock_key,
)
from langgraph_loop_budget.workflows import generate_workflows

GUARD_NAMES = (
    "naive_max_steps",
    "exact_hash_guard",
    "canonical_budget_guard",
)


@dataclass(frozen=True)
class WorkflowExecutionTrace:
    """Measured outcome of running one workflow under one guard policy."""

    guard_name: str
    workflow_id: str
    cohort: str
    status: str
    halt_reason: str
    steps_executed: int
    total_tokens: int
    wasted_tokens: int
    cost_usd: float
    duplicate_writes: int
    false_halt: bool


@dataclass(frozen=True)
class GuardSummary:
    """Aggregated token, cost, side-effect, and false-halt totals for one guard."""

    guard_name: str
    workflows: int
    total_tokens: int
    wasted_tokens: int
    wasted_token_pct: float
    total_cost_usd: float
    duplicate_writes: int
    clean_completed: int
    clean_total: int
    false_halts: int
    traces: tuple[WorkflowExecutionTrace, ...]


@dataclass(frozen=True)
class BudgetAuditReport:
    """Complete paired comparison across all three guard policies."""

    policy: BudgetPolicy
    total_workflows: int
    summaries: dict[str, GuardSummary]


def _step_cost_usd(input_tokens: int, output_tokens: int, policy: BudgetPolicy) -> float:
    return (
        (input_tokens / 1000.0) * policy.pricing.input_usd_per_1k
        + (output_tokens / 1000.0) * policy.pricing.output_usd_per_1k
    )


def execute_workflow(
    workflow: WorkflowSpec,
    guard_name: str,
    policy: BudgetPolicy,
) -> WorkflowExecutionTrace:
    """Execute one deterministic workflow trace under the specified guard."""
    if guard_name not in GUARD_NAMES:
        raise ValueError(f"unknown guard_name: {guard_name}")

    lim = policy.limits
    exact_counts: dict[str, int] = {}
    canonical_counts: dict[str, int] = {}
    write_locks: dict[str, int] = {}

    steps_executed = 0
    total_tokens = 0
    wasted_tokens = 0
    total_cost = 0.0
    duplicate_writes = 0
    status = "COMPLETED"
    halt_reason = "none"

    for step in workflow.steps:
        if steps_executed >= lim.naive_max_steps:
            status = "HALTED"
            halt_reason = "max_steps_exceeded"
            break

        step_tokens = step.input_tokens + step.output_tokens

        # Pre-call guards for exact_hash_guard and canonical_budget_guard.
        if guard_name in ("exact_hash_guard", "canonical_budget_guard"):
            if total_tokens + step_tokens > lim.max_tokens_per_workflow:
                status = "HALTED"
                halt_reason = "token_budget_exceeded"
                break

        if guard_name == "exact_hash_guard":
            eh = exact_step_hash(step)
            if exact_counts.get(eh, 0) >= lim.max_same_exact_hash:
                status = "HALTED"
                halt_reason = "exact_state_cycle"
                break
            exact_counts[eh] = exact_counts.get(eh, 0) + 1

        if guard_name == "canonical_budget_guard":
            if step.effect_class == ToolEffectClass.NON_IDEMPOTENT_WRITE:
                wk = write_lock_key(step)
                if write_locks.get(wk, 0) > lim.max_non_idempotent_repeats:
                    status = "HALTED"
                    halt_reason = "write_idempotency_lock"
                    break
            ch = canonical_intent_hash(step)
            if canonical_counts.get(ch, 0) >= lim.max_same_canonical_intent:
                status = "HALTED"
                halt_reason = "canonical_intent_cycle"
                break
            canonical_counts[ch] = canonical_counts.get(ch, 0) + 1

        # Execute the step and account for tokens, cost, and side effects.
        steps_executed += 1
        total_tokens += step_tokens
        if not step.is_productive:
            wasted_tokens += step_tokens
        total_cost += _step_cost_usd(step.input_tokens, step.output_tokens, policy)

        if step.effect_class == ToolEffectClass.NON_IDEMPOTENT_WRITE:
            wk = write_lock_key(step)
            seen = write_locks.get(wk, 0)
            if seen >= 1:
                duplicate_writes += 1
            write_locks[wk] = seen + 1

    false_halt = workflow.expected_clean_completion and status != "COMPLETED"
    return WorkflowExecutionTrace(
        guard_name=guard_name,
        workflow_id=workflow.workflow_id,
        cohort=workflow.cohort,
        status=status,
        halt_reason=halt_reason,
        steps_executed=steps_executed,
        total_tokens=total_tokens,
        wasted_tokens=wasted_tokens,
        cost_usd=round(total_cost, 4),
        duplicate_writes=duplicate_writes,
        false_halt=false_halt,
    )


def run_budget_audit(
    policy: BudgetPolicy,
    workflows: tuple[WorkflowSpec, ...] | None = None,
) -> BudgetAuditReport:
    """Run all three guards across the entire workflow suite and summarize results."""
    policy.validate()
    suite = (
        workflows
        if workflows is not None
        else generate_workflows(
            policy.suite,
            max_steps_horizon=max(30, policy.limits.naive_max_steps + 5),
            seed=policy.seed,
        )
    )

    summaries: dict[str, GuardSummary] = {}
    for gname in GUARD_NAMES:
        traces = tuple(execute_workflow(wf, gname, policy) for wf in suite)
        tot_tok = sum(t.total_tokens for t in traces)
        wst_tok = sum(t.wasted_tokens for t in traces)
        wst_pct = round(100.0 * wst_tok / tot_tok, 2) if tot_tok else 0.0
        tot_usd = round(sum(t.cost_usd for t in traces), 4)
        dup_wr = sum(t.duplicate_writes for t in traces)
        clean_traces = [t for t in traces if t.cohort == "clean_linear"]
        clean_ok = sum(1 for t in clean_traces if t.status == "COMPLETED")
        false_h = sum(1 for t in traces if t.false_halt)

        summaries[gname] = GuardSummary(
            guard_name=gname,
            workflows=len(traces),
            total_tokens=tot_tok,
            wasted_tokens=wst_tok,
            wasted_token_pct=wst_pct,
            total_cost_usd=tot_usd,
            duplicate_writes=dup_wr,
            clean_completed=clean_ok,
            clean_total=len(clean_traces),
            false_halts=false_h,
            traces=traces,
        )

    return BudgetAuditReport(
        policy=policy,
        total_workflows=len(suite),
        summaries=summaries,
    )
