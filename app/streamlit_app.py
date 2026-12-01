"""Optional local Streamlit trace inspector reading docs/experiments/*.json.

Run with: streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXP_DIR = ROOT / "docs" / "experiments"


def load_experiment_bundle(exp_dir: Path = EXP_DIR) -> dict[str, dict]:
    """Load committed experiment JSON outputs from disk."""
    bundle: dict[str, dict] = {}
    for path in sorted(exp_dir.glob("*.json")):
        bundle[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return bundle


def main() -> None:
    """Render local Streamlit dashboard when streamlit is installed."""
    import streamlit as st  # type: ignore[import-not-found]

    st.set_page_config(page_title="langgraph-loop-budget Inspector", layout="wide")
    st.title("langgraph-loop-budget: Agent Cycle & Side-Effect Audit")

    bundle = load_experiment_bundle()
    exp1 = bundle.get("exp1_guard_comparison", {})
    if not exp1:
        st.warning("Run `make experiments` first to generate docs/experiments/*.json.")
        return

    st.dataframe(exp1["guards"], use_container_width=True)


if __name__ == "__main__":
    main()
