-- Analytical SQL views summarizing wasted tokens, USD spend, and leaked side effects.

CREATE VIEW IF NOT EXISTS v_guard_summary AS
SELECT
    run_id,
    guard_name,
    COUNT(*) AS workflows,
    SUM(total_tokens) AS total_tokens,
    SUM(wasted_tokens) AS wasted_tokens,
    ROUND(100.0 * SUM(wasted_tokens) / NULLIF(SUM(total_tokens), 0), 2) AS wasted_token_pct,
    ROUND(SUM(cost_usd), 4) AS total_cost_usd,
    SUM(duplicate_writes) AS duplicate_writes,
    SUM(false_halt) AS false_halts
FROM workflow_traces
GROUP BY run_id, guard_name;

CREATE VIEW IF NOT EXISTS v_cohort_leakage AS
SELECT
    run_id,
    guard_name,
    cohort,
    COUNT(*) AS workflows,
    SUM(wasted_tokens) AS wasted_tokens,
    SUM(duplicate_writes) AS duplicate_writes,
    ROUND(AVG(steps_executed), 2) AS avg_steps
FROM workflow_traces
GROUP BY run_id, guard_name, cohort;
