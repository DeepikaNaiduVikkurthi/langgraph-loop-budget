"""Offline wire adapters for OpenAI GPT-4, Google Gemini, and optional LangGraph.

All input contracts are validated BEFORE importing optional langgraph or
langchain_core packages so minimal no-extras environments fail fast with
AdapterValidationError instead of ModuleNotFoundError.
"""

from __future__ import annotations

from typing import Any


class AdapterValidationError(ValueError):
    """Raised when an LLM or graph adapter receives invalid inputs."""


def build_openai_gpt4_tool_payload(
    *,
    system_prompt: str,
    user_message: str,
    tool_names: list[str],
    model: str = "gpt-4",
    max_tokens: int = 512,
) -> dict[str, Any]:
    """Build an offline OpenAI Chat Completions tool-calling JSON payload."""
    if not system_prompt.strip() or not user_message.strip():
        raise AdapterValidationError("system_prompt and user_message must be non-empty")
    if not tool_names or any(not t.strip() for t in tool_names):
        raise AdapterValidationError("tool_names must contain non-empty tool names")
    if max_tokens < 16 or max_tokens > 32768:
        raise AdapterValidationError("max_tokens must be between 16 and 32768")

    return {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": system_prompt.strip()},
            {"role": "user", "content": user_message.strip()},
        ],
        "tools": [
            {
                "type": "function",
                "function": {"name": t.strip(), "parameters": {"type": "object"}},
            }
            for t in tool_names
        ],
    }


def build_gemini_function_call_payload(
    *,
    prompt: str,
    function_names: list[str],
    model: str = "gemini-2.0-flash",
    max_output_tokens: int = 512,
) -> dict[str, Any]:
    """Build an offline Google Gemini generateContent function-calling JSON payload."""
    if not prompt.strip():
        raise AdapterValidationError("prompt must be non-empty")
    if not function_names or any(not fn.strip() for fn in function_names):
        raise AdapterValidationError("function_names must contain non-empty names")
    if max_output_tokens < 16 or max_output_tokens > 8192:
        raise AdapterValidationError("max_output_tokens must be between 16 and 8192")

    return {
        "model": model,
        "contents": [{"role": "user", "parts": [{"text": prompt.strip()}]}],
        "tools": [
            {
                "functionDeclarations": [
                    {"name": fn.strip(), "parameters": {"type": "OBJECT"}}
                    for fn in function_names
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.0,
            "maxOutputTokens": max_output_tokens,
        },
    }


def compile_guarded_langgraph(
    node_names: list[str],
    *,
    max_tokens: int,
    max_same_canonical_intent: int = 2,
) -> Any:
    """Validate graph spec BEFORE importing optional langgraph.graph.StateGraph."""
    if not node_names or any(not n.strip() for n in node_names):
        raise AdapterValidationError("node_names must contain at least one non-empty name")
    if max_tokens < 500:
        raise AdapterValidationError("max_tokens must be at least 500")
    if max_same_canonical_intent < 1:
        raise AdapterValidationError("max_same_canonical_intent must be at least 1")

    from langgraph.graph import END, StateGraph  # type: ignore[import-not-found]

    builder = StateGraph(dict)
    for name in node_names:
        builder.add_node(name, lambda state: state)
    builder.set_entry_point(node_names[0])
    for prev, nxt in zip(node_names, node_names[1:]):
        builder.add_edge(prev, nxt)
    builder.add_edge(node_names[-1], END)
    return builder.compile()
