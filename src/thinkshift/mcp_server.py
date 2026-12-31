"""Zero-dependency stdio MCP (Model Context Protocol) server exposing ThinkShift review gates."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any, TextIO

from thinkshift.contracts import ChecklistRule, ReviewVerdict
from thinkshift.effort import (
    ANTHROPIC_EFFORT,
    ANTHROPIC_THINKING_TYPE,
    OPENAI_REASONING_EFFORT,
    Effort,
    gemini_thinking_level,
)
from thinkshift.providers.base import ModelProvider, ProviderRequest
from thinkshift.providers.gemini import DEFAULT_GEMINI_MODELS
from thinkshift.yaml_loader import MAX_YAML_BYTES, load_pipeline_yaml

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "thinkshift-mcp", "version": "0.2.1"}

# Opt-in allowlist directory for run_yaml_pipeline file paths. Unset (the
# default) means the tool accepts inline YAML text only and never reads a
# caller-supplied local path.
YAML_ROOT_ENV = "THINKSHIFT_MCP_YAML_ROOT"
MAX_TASK_CHARS = 100_000

MOCK_WARNING = (
    "MOCK provider: this verdict is scripted demo output, NOT a real model "
    "review. Do not use it as a quality gate. Start the server with a real "
    "provider (e.g. --provider gemini) for actual reviews."
)

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "isolated_lead_review",
        "description": (
            "Run a zero-leak, context-isolated lead-model review on a candidate artifact "
            "against checklist rules and optional global invariants. Returns a typed ReviewVerdict "
            "with decision, score, and actionable blockers (supporting item targets like 'shots[2]')."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "task": {"type": "string", "description": "Original task or requirement specification."},
                "artifact": {
                    "type": "object",
                    "description": "Candidate structured artifact (JSON object) to inspect.",
                },
                "checklist": {
                    "type": "array",
                    "description": "List of review criteria objects with 'id' and 'description'.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "description": {"type": "string"},
                        },
                        "required": ["id", "description"],
                    },
                },
                "global_invariants": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional global constraints that must never be violated.",
                },
                "item_field": {
                    "type": "string",
                    "description": "Optional list field name on artifact (e.g. 'shots') for indexed targeting.",
                },
                "effort": {
                    "type": "string",
                    "enum": ["none", "low", "medium", "high", "max"],
                    "default": "high",
                },
                "role": {"type": "string", "default": "Lead Reviewer"},
                "min_score": {"type": "number", "default": 8.0},
            },
            "required": ["task", "artifact", "checklist"],
        },
    },
    {
        "name": "run_yaml_pipeline",
        "description": (
            "Execute a declarative ThinkShift YAML pipeline (with inline schemas, tiered effort "
            "routing, isolated review gate, and surgical rework escalation) and return verified "
            "artifacts plus cost/savings telemetry. yaml_source must be inline YAML text; local "
            "file paths are rejected unless the server operator sets THINKSHIFT_MCP_YAML_ROOT "
            "to an allowlist directory containing the file."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "yaml_source": {
                    "type": "string",
                    "description": (
                        "Inline YAML pipeline string. A local file path is only accepted "
                        "inside the operator-configured THINKSHIFT_MCP_YAML_ROOT directory."
                    ),
                },
                "task": {"type": "string", "description": "Task prompt to execute."},
            },
            "required": ["yaml_source", "task"],
        },
    },
    {
        "name": "list_effort_tiers",
        "description": "Return ThinkShift's cross-provider thinking-effort parameter mapping table.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _checked_task(args: Mapping[str, Any]) -> str:
    task = str(args["task"])
    if len(task) > MAX_TASK_CHARS:
        raise ValueError(f"task exceeds {MAX_TASK_CHARS} characters.")
    return task


def _run_isolated_review_tool(args: Mapping[str, Any], provider: ModelProvider) -> dict[str, Any]:
    task = _checked_task(args)
    artifact = args["artifact"]
    raw_checklist = args.get("checklist") or []
    checklist = [
        ChecklistRule(id=str(item["id"]), description=str(item["description"]))
        for item in raw_checklist
    ]
    invariants = [str(inv) for inv in (args.get("global_invariants") or [])]
    item_field = str(args["item_field"]) if args.get("item_field") else None
    effort = Effort(str(args.get("effort", "high")).lower())
    role = str(args.get("role") or "Lead Reviewer")
    min_score = float(args.get("min_score", 8.0))

    target_hint = (
        f"Target defective elements as '{item_field}[<0-based-index>]', or 'stage' otherwise."
        if item_field
        else "Set issue.target to 'stage'."
    )
    sys_prompt = (
        f"You are {role}, an independent skeptical Lead Reviewer with ZERO access to author history. "
        f"Only approve if score >= {min_score:.1f} with zero blockers. {target_hint}"
    )
    checklist_md = "\n".join(f"- [{r.id}]: {r.description}" for r in checklist)
    sections = [
        f"## Original Task\n{task}",
        f"## Review Checklist\n{checklist_md}",
    ]
    if invariants:
        inv_md = "\n".join(f"- {inv}" for inv in invariants)
        sections.append(f"## Global Invariants (Must Never Be Violated)\n{inv_md}")
    sections.append(f"## Artifact Under Review\n{json.dumps(artifact, indent=2, ensure_ascii=False)}")

    req = ProviderRequest(
        stage_id="mcp_lead_review",
        kind="review",
        role=role,
        system_prompt=sys_prompt,
        user_prompt="\n\n".join(sections),
        effort=effort,
        round_index=0,
        metadata={
            "isolate_context": True,
            "artifact": artifact,
            "checklist": [r.id for r in checklist],
            "global_invariants": invariants,
        },
    )
    resp = provider.generate_structured(req, ReviewVerdict)
    is_mock = provider.name == "mock"
    verdict = resp.data.model_dump()
    verdict["mock"] = is_mock
    payload: dict[str, Any] = {
        "model": resp.model,
        "effort": effort.value,
        "context_isolated": True,
        "mock": is_mock,
        "verdict": verdict,
        "usage": resp.usage.model_dump(),
    }
    if is_mock:
        payload["warning"] = MOCK_WARNING
    return payload


def _resolve_yaml_source(yaml_source: str) -> str:
    """Return inline YAML text for run_yaml_pipeline, rejecting local paths.

    A single-line value naming an existing file is treated as a path attempt:
    it is only read when the server operator opted in via
    THINKSHIFT_MCP_YAML_ROOT and the resolved file sits inside that directory.
    Anything else is passed through as inline YAML (the loader enforces size
    and expansion caps, and a bare path string simply fails YAML validation).
    """
    if "\n" in yaml_source:
        return yaml_source
    root = os.environ.get(YAML_ROOT_ENV, "").strip()
    root_path = Path(root).expanduser().resolve() if root else None
    names_existing_file = Path(yaml_source).exists() or (
        root_path is not None and (root_path / yaml_source).exists()
    )
    if not names_existing_file:
        return yaml_source
    if root_path is None:
        raise ValueError(
            "run_yaml_pipeline accepts inline YAML text only; local file paths are "
            f"rejected. Pass the pipeline YAML inline, or have the server operator "
            f"set {YAML_ROOT_ENV} to an allowlist directory."
        )
    candidate = Path(yaml_source).expanduser().resolve()
    if not candidate.is_relative_to(root_path):
        # Also accept a path relative to the allowlist root itself.
        candidate = (root_path / yaml_source).resolve()
    if not candidate.is_relative_to(root_path) or not candidate.is_file():
        raise ValueError(
            f"Pipeline file must live inside the {YAML_ROOT_ENV} allowlist directory."
        )
    if candidate.stat().st_size > MAX_YAML_BYTES:
        raise ValueError(f"Pipeline YAML file exceeds {MAX_YAML_BYTES} bytes.")
    # Hand the loader the file text, never the path, so its path-reading
    # branch stays unreachable from MCP callers.
    return candidate.read_text(encoding="utf-8")


def _call_tool(name: str, args: Mapping[str, Any], provider: ModelProvider) -> dict[str, Any]:
    if name == "isolated_lead_review":
        return _run_isolated_review_tool(args, provider)
    if name == "run_yaml_pipeline":
        pipeline = load_pipeline_yaml(_resolve_yaml_source(str(args["yaml_source"])))
        result = pipeline.run(_checked_task(args), provider=provider)
        trace = result.to_trace_dict()
        trace["mock"] = provider.name == "mock"
        if trace["mock"]:
            trace["warning"] = MOCK_WARNING
        return trace
    if name == "list_effort_tiers":
        return {
            "tiers": [
                {
                    "effort": tier.value,
                    "gemini_model": DEFAULT_GEMINI_MODELS[tier],
                    "gemini_thinking_level": gemini_thinking_level(
                        DEFAULT_GEMINI_MODELS[tier], tier
                    ),
                    "openai_reasoning_effort": OPENAI_REASONING_EFFORT[tier],
                    "anthropic_thinking_type": ANTHROPIC_THINKING_TYPE[tier],
                    "anthropic_effort": ANTHROPIC_EFFORT[tier],
                }
                for tier in Effort
            ]
        }
    raise ValueError(f"Unknown MCP tool: '{name}'")


def _invalid_request(message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": message}}


def handle_jsonrpc_message(
    message: Any,
    *,
    provider: ModelProvider,
) -> dict[str, Any] | None:
    """Process one MCP JSON-RPC 2.0 request and return the response dict (or None for notifications).

    Malformed messages (non-object JSON, missing/non-string method, non-object
    params, invalid id type) get a -32600 Invalid Request response instead of
    crashing the server. Messages without an id are notifications: only
    ``notifications/*`` methods are accepted and nothing is executed — in
    particular a notification ``tools/call`` never runs a tool (and never
    spends provider budget).
    """
    if not isinstance(message, Mapping):
        return _invalid_request("Invalid Request: message must be a JSON object.")
    msg_id = message.get("id")
    if msg_id is not None and (isinstance(msg_id, bool) or not isinstance(msg_id, (str, int))):
        return _invalid_request("Invalid Request: 'id' must be a string, number, or null.")
    method = message.get("method")
    if not isinstance(method, str) or not method:
        return _invalid_request("Invalid Request: 'method' must be a non-empty string.")
    if msg_id is None:
        # Notification: acknowledge notifications/* silently, never execute,
        # and never respond (per JSON-RPC), whatever its params look like.
        return None

    raw_params = message.get("params")
    if raw_params is None:
        params: Mapping[str, Any] = {}
    elif isinstance(raw_params, Mapping):
        params = raw_params
    else:
        return _invalid_request("Invalid Request: 'params' must be an object.")

    try:
        if method == "initialize":
            result: Any = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOL_DEFINITIONS}
        elif method == "tools/call":
            tool_name = str(params.get("name") or "")
            raw_args = params.get("arguments")
            if raw_args is None:
                tool_args: Mapping[str, Any] = {}
            elif isinstance(raw_args, Mapping):
                tool_args = raw_args
            else:
                raise ValueError("tools/call 'arguments' must be an object.")
            payload = _call_tool(tool_name, tool_args, provider)
            result = {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps(payload, indent=2, ensure_ascii=False),
                    }
                ],
                "isError": False,
            }
        else:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
    except Exception as exc:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32000, "message": str(exc)},
        }

    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def serve_stdio(
    provider: ModelProvider,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run the newline-delimited JSON-RPC 2.0 MCP server loop over stdio."""
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    if provider.name == "mock":
        # stdout carries the protocol; the warning goes to stderr, loudly.
        print(f"WARNING: thinkshift MCP server starting with {MOCK_WARNING}", file=sys.stderr)

    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
            out_stream.write(json.dumps(err, ensure_ascii=False) + "\n")
            out_stream.flush()
            continue

        try:
            response = handle_jsonrpc_message(message, provider=provider)
        except Exception as exc:  # last-resort guard: one bad line must not kill the server
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32603, "message": f"Internal error: {exc}"},
            }
        if response is not None:
            out_stream.write(json.dumps(response, ensure_ascii=False) + "\n")
            out_stream.flush()
    return 0
