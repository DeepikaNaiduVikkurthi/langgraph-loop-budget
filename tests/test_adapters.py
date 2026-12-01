"""Property tests for GPT-4, Gemini, and LangGraph validation-before-import adapters."""

from __future__ import annotations

import builtins
import sys
import types
import unittest

from langgraph_loop_budget.adapters import (
    AdapterValidationError,
    build_gemini_function_call_payload,
    build_openai_gpt4_tool_payload,
    compile_guarded_langgraph,
)


class TestAdapters(unittest.TestCase):
    def test_openai_gpt4_tool_payload_formats_tools_correctly(self) -> None:
        p = build_openai_gpt4_tool_payload(
            system_prompt="You are a billing agent.",
            user_message="Check order ORD-1000.",
            tool_names=["fetch_order", "issue_refund"],
        )
        self.assertEqual(p["model"], "gpt-4")
        self.assertEqual(len(p["tools"]), 2)
        self.assertEqual(p["tools"][0]["function"]["name"], "fetch_order")

    def test_openai_gpt4_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(AdapterValidationError):
            build_openai_gpt4_tool_payload(system_prompt="", user_message="u", tool_names=["t"])
        with self.assertRaises(AdapterValidationError):
            build_openai_gpt4_tool_payload(system_prompt="s", user_message="u", tool_names=[])
        with self.assertRaises(AdapterValidationError):
            build_openai_gpt4_tool_payload(
                system_prompt="s", user_message="u", tool_names=["t"], max_tokens=4
            )

    def test_gemini_function_call_payload_formats_declarations(self) -> None:
        p = build_gemini_function_call_payload(
            prompt="Lookup invoice INV-3000.",
            function_names=["fetch_account", "search_billing_kb"],
        )
        self.assertEqual(p["model"], "gemini-2.0-flash")
        decls = p["tools"][0]["functionDeclarations"]
        self.assertEqual([d["name"] for d in decls], ["fetch_account", "search_billing_kb"])

    def test_gemini_rejects_invalid_inputs(self) -> None:
        with self.assertRaises(AdapterValidationError):
            build_gemini_function_call_payload(prompt=" ", function_names=["f"])
        with self.assertRaises(AdapterValidationError):
            build_gemini_function_call_payload(prompt="p", function_names=[])
        with self.assertRaises(AdapterValidationError):
            build_gemini_function_call_payload(
                prompt="p", function_names=["f"], max_output_tokens=99999
            )

    def test_langgraph_validation_runs_before_optional_import(self) -> None:
        real_import = builtins.__import__

        def refuse(name: str, *args, **kwargs):
            if name.startswith("langgraph"):
                raise ModuleNotFoundError("No module named 'langgraph'")
            return real_import(name, *args, **kwargs)

        builtins.__import__ = refuse
        try:
            with self.assertRaises(AdapterValidationError):
                compile_guarded_langgraph([], max_tokens=2000)
            with self.assertRaises(AdapterValidationError):
                compile_guarded_langgraph(["planner"], max_tokens=100)
            with self.assertRaises(AdapterValidationError):
                compile_guarded_langgraph(
                    ["planner"], max_tokens=2000, max_same_canonical_intent=0
                )
        finally:
            builtins.__import__ = real_import

    def test_langgraph_adapter_compiles_with_fake_backend(self) -> None:
        fake_pkg = types.ModuleType("langgraph")
        fake_graph = types.ModuleType("langgraph.graph")
        fake_graph.END = "__END__"

        class _FakeStateGraph:
            def __init__(self, state_type):
                self.nodes = []
                self.edges = []
                self.entry = None

            def add_node(self, name, fn):
                self.nodes.append(name)

            def set_entry_point(self, name):
                self.entry = name

            def add_edge(self, a, b):
                self.edges.append((a, b))

            def compile(self):
                return {"entry": self.entry, "nodes": self.nodes, "edges": self.edges}

        fake_graph.StateGraph = _FakeStateGraph
        old_pkg = sys.modules.get("langgraph")
        old_g = sys.modules.get("langgraph.graph")
        sys.modules["langgraph"] = fake_pkg
        sys.modules["langgraph.graph"] = fake_graph
        try:
            compiled = compile_guarded_langgraph(["planner", "executor"], max_tokens=4000)
            self.assertEqual(compiled["entry"], "planner")
            self.assertEqual(compiled["edges"], [("planner", "executor"), ("executor", "__END__")])
        finally:
            if old_pkg is None:
                sys.modules.pop("langgraph", None)
            else:
                sys.modules["langgraph"] = old_pkg
            if old_g is None:
                sys.modules.pop("langgraph.graph", None)
            else:
                sys.modules["langgraph.graph"] = old_g


if __name__ == "__main__":
    unittest.main()
