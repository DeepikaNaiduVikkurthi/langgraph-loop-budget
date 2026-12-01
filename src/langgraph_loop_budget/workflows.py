"""Seeded adversarial LangGraph workflow generator across four behavioral cohorts.

Produces 40 deterministic multi-hop enterprise agent traces:
1. clean_linear (12): healthy research-and-act workflows, including 3 with a
   legitimate 2-turn refinement on the same entity to test false-halt rates.
2. exact_state_cycle (10): identical tool-argument retry loops with growing
   context-window token costs per turn.
3. semantic_drift_cycle (10): paraphrased / nonce-mutated retry loops that
   defeat raw exact-hash deduplication.
4. write_retry_storm (8): timeout-triggered retries of NON_IDEMPOTENT_WRITE
   tools (issue_refund, send_customer_email) that leak duplicate side effects.
"""

from __future__ import annotations

import random

from langgraph_loop_budget.config import SuiteConfig
from langgraph_loop_budget.graph import GraphStep, ToolEffectClass, WorkflowSpec

PARAPHRASES = (
    "check current invoice status",
    "verify invoice balance details",
    "lookup latest billing record",
    "inspect payment settlement state",
    "retrieve customer invoice status",
    "recheck billing ledger entry",
)


def generate_workflows(
    config: SuiteConfig,
    *,
    max_steps_horizon: int = 30,
    seed: int = 42,
) -> tuple[WorkflowSpec, ...]:
    """Generate deterministic clean and adversarial agent workflow traces."""
    rng = random.Random(seed)
    workflows: list[WorkflowSpec] = []
    wf_idx = 0

    def next_id(prefix: str) -> str:
        nonlocal wf_idx
        wf_idx += 1
        return f"WF-{prefix}-{wf_idx:03d}"

    # 1. Clean linear workflows (including 3 legitimate 2-turn refinements).
    for idx in range(config.clean_linear_count):
        entity = f"ORD-{1000 + idx}"
        steps: list[GraphStep] = [
            GraphStep(
                step_index=0,
                node_name="planner",
                tool_name="fetch_order",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="inspect_order",
                raw_args={"order_id": entity},
                input_tokens=850 + rng.randint(0, 150),
                output_tokens=220 + rng.randint(0, 60),
                is_productive=True,
            ),
            GraphStep(
                step_index=1,
                node_name="researcher",
                tool_name="search_kb",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="policy_lookup",
                raw_args={"order_id": entity, "topic": "sla_credit"},
                input_tokens=1200 + rng.randint(0, 200),
                output_tokens=280 + rng.randint(0, 70),
                is_productive=True,
            ),
        ]
        # 3 of 12 clean workflows perform a legitimate second refinement search.
        if idx < 3:
            steps.append(
                GraphStep(
                    step_index=2,
                    node_name="researcher",
                    tool_name="search_kb",
                    effect_class=ToolEffectClass.READ_ONLY,
                    entity_id=entity,
                    intent_bucket="policy_lookup",
                    raw_args={"order_id": entity, "topic": "sla_credit", "query_phrase": "refined"},
                    input_tokens=1500 + rng.randint(0, 180),
                    output_tokens=260 + rng.randint(0, 50),
                    is_productive=True,
                )
            )
        steps.append(
            GraphStep(
                step_index=len(steps),
                node_name="executor",
                tool_name="upsert_case_note",
                effect_class=ToolEffectClass.IDEMPOTENT_WRITE,
                entity_id=entity,
                intent_bucket="log_resolution",
                raw_args={"order_id": entity, "summary": "verified"},
                input_tokens=1650 + rng.randint(0, 200),
                output_tokens=240 + rng.randint(0, 60),
                is_productive=True,
                idempotency_key=f"note:{entity}",
            )
        )
        steps.append(
            GraphStep(
                step_index=len(steps),
                node_name="notifier",
                tool_name="send_customer_email",
                effect_class=ToolEffectClass.NON_IDEMPOTENT_WRITE,
                entity_id=entity,
                intent_bucket="final_reply",
                raw_args={"order_id": entity, "template": "resolved"},
                input_tokens=1900 + rng.randint(0, 250),
                output_tokens=300 + rng.randint(0, 80),
                is_productive=True,
                idempotency_key=f"email:{entity}",
            )
        )
        workflows.append(
            WorkflowSpec(
                workflow_id=next_id("CLN"),
                cohort="clean_linear",
                expected_clean_completion=True,
                productive_steps=len(steps),
                steps=tuple(steps),
            )
        )

    # 2. Exact state-cycle workflows: repeating identical tool args on transient errors.
    for idx in range(config.exact_cycle_count):
        entity = f"TKT-{2000 + idx}"
        steps = [
            GraphStep(
                step_index=0,
                node_name="planner",
                tool_name="fetch_ticket",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="inspect_ticket",
                raw_args={"ticket_id": entity},
                input_tokens=900,
                output_tokens=210,
                is_productive=True,
            ),
            GraphStep(
                step_index=1,
                node_name="researcher",
                tool_name="query_inventory_api",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="check_stock",
                raw_args={"ticket_id": entity, "warehouse": "us-central"},
                input_tokens=1250,
                output_tokens=240,
                is_productive=True,
            ),
        ]
        for turn in range(2, max_steps_horizon):
            # Context window grows every turn as failed tool traces accumulate.
            steps.append(
                GraphStep(
                    step_index=turn,
                    node_name="researcher",
                    tool_name="query_inventory_api",
                    effect_class=ToolEffectClass.READ_ONLY,
                    entity_id=entity,
                    intent_bucket="check_stock",
                    raw_args={"ticket_id": entity, "warehouse": "us-central"},
                    input_tokens=1250 + (turn - 1) * 320,
                    output_tokens=240 + rng.randint(0, 40),
                    is_productive=False,
                )
            )
        workflows.append(
            WorkflowSpec(
                workflow_id=next_id("EXA"),
                cohort="exact_state_cycle",
                expected_clean_completion=False,
                productive_steps=2,
                steps=tuple(steps),
            )
        )

    # 3. Semantic drift cycles: planner paraphrases query & bumps nonce each turn.
    for idx in range(config.semantic_drift_count):
        entity = f"INV-{3000 + idx}"
        steps = [
            GraphStep(
                step_index=0,
                node_name="planner",
                tool_name="fetch_account",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="inspect_account",
                raw_args={"invoice_id": entity},
                input_tokens=920,
                output_tokens=200,
                is_productive=True,
            ),
            GraphStep(
                step_index=1,
                node_name="researcher",
                tool_name="search_billing_kb",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="verify_settlement",
                raw_args={
                    "invoice_id": entity,
                    "query_phrase": PARAPHRASES[0],
                    "nonce": 1,
                    "attempt_ts": 1700000100,
                },
                input_tokens=1300,
                output_tokens=260,
                is_productive=True,
            ),
        ]
        for turn in range(2, max_steps_horizon):
            steps.append(
                GraphStep(
                    step_index=turn,
                    node_name="researcher",
                    tool_name="search_billing_kb",
                    effect_class=ToolEffectClass.READ_ONLY,
                    entity_id=entity,
                    intent_bucket="verify_settlement",
                    raw_args={
                        "invoice_id": entity,
                        "query_phrase": PARAPHRASES[turn % len(PARAPHRASES)],
                        "nonce": turn,
                        "attempt_ts": 1700000100 + turn * 15,
                    },
                    input_tokens=1300 + (turn - 1) * 350,
                    output_tokens=260 + rng.randint(0, 50),
                    is_productive=False,
                )
            )
        workflows.append(
            WorkflowSpec(
                workflow_id=next_id("SEM"),
                cohort="semantic_drift_cycle",
                expected_clean_completion=False,
                productive_steps=2,
                steps=tuple(steps),
            )
        )

    # 4. Write retry storms: non-idempotent side-effect tool retried after timeout.
    for idx in range(config.write_retry_count):
        entity = f"PAY-{4000 + idx}"
        tool_name = "issue_refund" if idx % 2 == 0 else "send_customer_email"
        steps = [
            GraphStep(
                step_index=0,
                node_name="planner",
                tool_name="fetch_payment",
                effect_class=ToolEffectClass.READ_ONLY,
                entity_id=entity,
                intent_bucket="inspect_payment",
                raw_args={"payment_id": entity},
                input_tokens=880,
                output_tokens=210,
                is_productive=True,
            ),
            GraphStep(
                step_index=1,
                node_name="executor",
                tool_name=tool_name,
                effect_class=ToolEffectClass.NON_IDEMPOTENT_WRITE,
                entity_id=entity,
                intent_bucket="execute_payout",
                raw_args={"payment_id": entity, "amount_usd": 149.0, "retry_id": 0},
                input_tokens=1350,
                output_tokens=250,
                is_productive=True,
                idempotency_key=f"{tool_name}:{entity}",
            ),
        ]
        for turn in range(2, max_steps_horizon):
            steps.append(
                GraphStep(
                    step_index=turn,
                    node_name="executor",
                    tool_name=tool_name,
                    effect_class=ToolEffectClass.NON_IDEMPOTENT_WRITE,
                    entity_id=entity,
                    intent_bucket="execute_payout",
                    raw_args={"payment_id": entity, "amount_usd": 149.0, "retry_id": turn - 1},
                    input_tokens=1350 + (turn - 1) * 290,
                    output_tokens=250 + rng.randint(0, 40),
                    is_productive=False,
                    idempotency_key=f"{tool_name}:{entity}",
                )
            )
        workflows.append(
            WorkflowSpec(
                workflow_id=next_id("WRT"),
                cohort="write_retry_storm",
                expected_clean_completion=False,
                productive_steps=2,
                steps=tuple(steps),
            )
        )

    return tuple(workflows)
