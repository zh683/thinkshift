"""Tests for v0.2 features: async parallel execution, global invariants, inline YAML, presets, and MCP server."""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from thinkshift import Effort, Pipeline, StageSpec, build_inline_model, load_pipeline_yaml
from thinkshift.cli import main as cli_main
from thinkshift.demos import DEFAULT_STORYBOARD_TASK, Storyboard, build_storyboard_pipeline
from thinkshift.mcp_server import handle_jsonrpc_message, serve_stdio
from thinkshift.providers import (
    MockProvider,
    ProviderRequest,
    make_deepseek_provider,
    make_ollama_provider,
    make_openrouter_provider,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_global_invariants_propagate_to_stages_review_and_patches() -> None:
    provider = MockProvider()
    pipeline = build_storyboard_pipeline()
    result = pipeline.run(DEFAULT_STORYBOARD_TASK, provider=provider)

    assert result.status == "approved"
    assert len(pipeline.global_invariants) == 3
    for req in provider.requests:
        assert "Global Invariants" in req.user_prompt
        assert "drenched yellow raincoat" in req.user_prompt
    # Verify divergent cognitive framing on beat_sheet ideation stage
    beat_req = next(r for r in provider.requests if r.stage_id == "beat_sheet")
    assert "Cognitive mode: DIVERGENT" in beat_req.system_prompt


def test_async_parallel_dag_waves_and_parallel_item_patches() -> None:
    class BranchOut(BaseModel):
        value: str

    def handler(req: ProviderRequest, _schema: type[BaseModel]) -> dict[str, Any]:
        return {"value": f"done-{req.stage_id}"}

    provider = MockProvider(handler=handler)
    dag = Pipeline(
        name="parallel-dag",
        stages=[
            StageSpec(id="branch_a", role="A", prompt="A", effort=Effort.LOW, output_schema=BranchOut),
            StageSpec(id="branch_b", role="B", prompt="B", effort=Effort.LOW, output_schema=BranchOut),
            StageSpec(
                id="merge",
                role="Merger",
                prompt="Merge",
                effort=Effort.MEDIUM,
                depends_on=["branch_a", "branch_b"],
                output_schema=BranchOut,
            ),
        ],
    )
    dag_res = asyncio.run(dag.arun("Combine A and B", provider=provider))
    assert dag_res.status == "completed"
    # Wave 1 ran branch_a and branch_b concurrently -> wall latency = max(a, b) + merge (< sum of all 3)
    sum_step_latency = sum(s.usage.latency_ms for s in dag_res.steps)
    assert dag_res.total_usage.latency_ms < sum_step_latency

    # Now verify parallel item patching on flagship storyboard showcase
    sb_provider = MockProvider()
    sb_pipeline = build_storyboard_pipeline()
    sb_res = asyncio.run(sb_pipeline.arun(DEFAULT_STORYBOARD_TASK, provider=sb_provider, parallel_patches=True))
    assert sb_res.status == "approved"
    assert sb_res.rework_rounds == 1

    patch_reqs = [r for r in sb_provider.requests if r.kind == "patch"]
    assert len(patch_reqs) == 2
    assert sorted(r.target_indices for r in patch_reqs) == [(2,), (4,)]

    before = sb_res.initial_artifacts["storyboard"]
    after = sb_res.artifacts["storyboard"]
    assert isinstance(before, Storyboard) and isinstance(after, Storyboard)
    for untouched in (0, 1, 3, 5):
        assert before.shots[untouched] == after.shots[untouched]
    assert before.shots[2] != after.shots[2]
    assert before.shots[4] != after.shots[4]


def test_standalone_zero_python_yaml_and_cli_run() -> None:
    standalone_yaml = REPO_ROOT / "examples" / "short_film_storyboard" / "standalone.yaml"
    pipeline = load_pipeline_yaml(standalone_yaml)
    result = pipeline.run(DEFAULT_STORYBOARD_TASK, provider=MockProvider())
    assert result.status == "approved"
    assert result.rework_rounds == 1

    # Inline model builder supports nested objects & lists
    model_cls = build_inline_model(
        "CustomSpec",
        {
            "title": "str",
            "tags": "list[str]",
            "meta": {"type": "object", "fields": {"owner": "str"}},
        },
    )
    inst = model_cls.model_validate({"title": "Demo", "tags": ["a"], "meta": {"owner": "zeno"}})
    assert inst.model_dump()["meta"]["owner"] == "zeno"

    assert (
        cli_main(
            [
                "run",
                str(standalone_yaml),
                "--task",
                DEFAULT_STORYBOARD_TASK,
                "--async",
                "--no-diff",
            ]
        )
        == 0
    )


def test_provider_presets_routing() -> None:
    ds = make_deepseek_provider(api_key="test-key")
    assert ds.name == "deepseek"
    assert ds.resolve_model(Effort.LOW) == "deepseek-flash"
    assert ds.resolve_model(Effort.HIGH) == "deepseek-v4-pro"

    ol = make_ollama_provider()
    assert ol.name == "ollama"
    assert ol.resolve_model(Effort.MEDIUM) == "qwen3:8b"
    assert ol.resolve_model(Effort.HIGH) == "deepseek-r1:14b"

    or_prov = make_openrouter_provider(api_key="test-key")
    assert or_prov.name == "openrouter"
    assert or_prov.resolve_model(Effort.LOW) == "openai/gpt-6.1-terra"
    assert or_prov.resolve_model(Effort.HIGH) == "openai/gpt-6.2-sol"


def test_mcp_stdio_server_tools_and_protocol() -> None:
    provider = MockProvider()

    init_resp = handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        provider=provider,
    )
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "thinkshift-mcp"

    assert (
        handle_jsonrpc_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            provider=provider,
        )
        is None
    )

    tools_resp = handle_jsonrpc_message(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        provider=provider,
    )
    assert tools_resp is not None
    names = [t["name"] for t in tools_resp["result"]["tools"]]
    assert set(names) == {"isolated_lead_review", "run_yaml_pipeline", "list_effort_tiers"}

    # Call isolated_lead_review with a deliberately defective storyboard shot
    review_resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "isolated_lead_review",
                "arguments": {
                    "task": DEFAULT_STORYBOARD_TASK,
                    "item_field": "shots",
                    "checklist": [{"id": "continuity", "description": "Keep night storm & raincoat"}],
                    "global_invariants": ["Stay in night storm"],
                    "artifact": {
                        "shots": [
                            {
                                "shot_number": 1,
                                "visual": "Inside a dry sunlit gallery in a dry trench coat",
                                "wardrobe_props": "Dry beige trench coat",
                                "camera_move": "Static",
                            }
                        ]
                    },
                },
            },
        },
        provider=provider,
    )
    assert review_resp is not None
    payload = json.loads(review_resp["result"]["content"][0]["text"])
    assert payload["context_isolated"] is True
    assert payload["verdict"]["decision"] == "reject"
    assert payload["verdict"]["issues"][0]["target"] == "shots[0]"

    # Verify stdio framing loop end-to-end. run_yaml_pipeline takes inline
    # YAML text; local file paths are rejected by default (see
    # test_p1_mcp_review_gate.py), so send the file's contents, not its path.
    standalone_yaml = REPO_ROOT / "examples" / "short_film_storyboard" / "standalone.yaml"
    standalone_yaml_text = standalone_yaml.read_text(encoding="utf-8")
    stdin = io.StringIO(
        json.dumps({"jsonrpc": "2.0", "id": 10, "method": "tools/call", "params": {"name": "list_effort_tiers", "arguments": {}}})
        + "\n"
        + json.dumps(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "run_yaml_pipeline",
                    "arguments": {
                        "yaml_source": standalone_yaml_text,
                        "task": DEFAULT_STORYBOARD_TASK,
                    },
                },
            }
        )
        + "\n"
    )
    stdout = io.StringIO()
    assert serve_stdio(MockProvider(), stdin=stdin, stdout=stdout) == 0
    out_lines = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
    assert len(out_lines) == 2
    run_payload = json.loads(out_lines[1]["result"]["content"][0]["text"])
    assert run_payload["status"] == "approved"
