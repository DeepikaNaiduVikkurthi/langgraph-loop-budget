-- Schema for persisting LangGraph workflow traces, token spend, and side-effect audits.

CREATE TABLE IF NOT EXISTS budget_runs (
    run_id TEXT PRIMARY KEY,
    created_utc TEXT NOT NULL,
    seed INTEGER NOT NULL,
    total_workflows INTEGER NOT NULL,
    naive_max_steps INTEGER NOT NULL,
    max_tokens_per_workflow INTEGER NOT NULL,
    max_same_canonical_intent INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS workflow_traces (
    run_id TEXT NOT NULL,
    guard_name TEXT NOT NULL,
    workflow_id TEXT NOT NULL,
    cohort TEXT NOT NULL,
    status TEXT NOT NULL,
    halt_reason TEXT NOT NULL,
    steps_executed INTEGER NOT NULL,
    total_tokens INTEGER NOT NULL,
    wasted_tokens INTEGER NOT NULL,
    cost_usd REAL NOT NULL,
    duplicate_writes INTEGER NOT NULL,
    false_halt INTEGER NOT NULL,
    PRIMARY KEY (run_id, guard_name, workflow_id),
    FOREIGN KEY (run_id) REFERENCES budget_runs(run_id)
);

CREATE INDEX IF NOT EXISTS idx_wf_traces_guard_cohort
    ON workflow_traces (run_id, guard_name, cohort);
