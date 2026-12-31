"""Regression tests for P1 review-gate / MCP safety fixes (batch 2, items 5-9).

5. MCP must not default to the mock provider or fabricate approvals.
6. Malformed MCP messages must not crash the server; notifications never execute tools.
7. run_yaml_pipeline must not read arbitrary local files and must enforce caps.
8. Reworking a non-terminal review target must re-run downstream stages;
   the default review context is upstream dependencies only.
9. DeepSeek/OpenRouter without their own key must not leak OPENAI_API_KEY.
"""

from __future__ import annotations

import asyncio
import io
import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel

from thinkshift import ChecklistRule, Pipeline, ReviewSpec, StageSpec, load_pipeline_yaml
from thinkshift.cli import build_parser
from thinkshift.mcp_server import YAML_ROOT_ENV, handle_jsonrpc_message, serve_stdio
from thinkshift.providers import (
    MockProvider,
    OpenAIProvider,
    ProviderRequest,
    make_deepseek_provider,
    make_ollama_provider,
    make_openrouter_provider,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
STANDALONE_YAML = REPO_ROOT / "examples" / "short_film_storyboard" / "standalone.yaml"


def _tools_call(name: str, arguments: dict[str, Any], msg_id: int = 1) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }


def _payload(resp: dict[str, Any] | None) -> dict[str, Any]:
    assert resp is not None and "result" in resp, resp
    return json.loads(resp["result"]["content"][0]["text"])


# ---------------------------------------------------------------------------
# 5. Mock provider must not silently approve
# ---------------------------------------------------------------------------

def test_mcp_cli_defaults_to_real_provider_not_mock() -> None:
    assert build_parser().parse_args(["mcp"]).provider == "gemini"
    # Demo/run/bench keep the zero-key mock default; they are not review gates.
    assert build_parser().parse_args(["demo"]).provider == "mock"


def test_mock_review_refuses_arbitrary_artifact_instead_of_fabricating_approval() -> None:
    resp = handle_jsonrpc_message(
        _tools_call(
            "isolated_lead_review",
            {
                "task": "anything",
                "artifact": {"totally": "unrelated", "garbage": 123},
                "checklist": [{"id": "q", "description": "be good"}],
            },
        ),
        provider=MockProvider(),
    )
    assert resp is not None and "error" in resp
    assert "refusing to fabricate a verdict" in resp["error"]["message"]


def test_mock_review_verdict_is_flagged_mock_with_warning() -> None:
    resp = handle_jsonrpc_message(
        _tools_call(
            "isolated_lead_review",
            {
                "task": "storyboard",
                "item_field": "shots",
                "artifact": {
                    "shots": [
                        {
                            "visual": "Mina in a drenched yellow raincoat at night",
                            "wardrobe_props": "Drenched yellow raincoat, brass lantern",
                            "camera_move": "Slow push-in",
                        }
                    ]
                },
                "checklist": [{"id": "continuity", "description": "night storm"}],
            },
        ),
        provider=MockProvider(),
    )
    payload = _payload(resp)
    assert payload["mock"] is True
    assert payload["verdict"]["mock"] is True
    assert "NOT a real model review" in payload["warning"]
    assert payload["verdict"]["summary"].startswith("[MOCK]")


def test_serve_stdio_warns_loudly_on_stderr_when_mock(capsys: pytest.CaptureFixture[str]) -> None:
    stdin = io.StringIO(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n")
    assert serve_stdio(MockProvider(), stdin=stdin, stdout=io.StringIO()) == 0
    assert "WARNING" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# 6. Malformed MCP messages / notifications
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("line", ["[1,2,3]", '"hello"', "42", "null", "true"])
def test_malformed_non_object_message_gets_32600_and_server_survives(line: str) -> None:
    stdin = io.StringIO(
        line + "\n" + json.dumps({"jsonrpc": "2.0", "id": 9, "method": "ping"}) + "\n"
    )
    stdout = io.StringIO()
    assert serve_stdio(MockProvider(), stdin=stdin, stdout=stdout) == 0
    out = [json.loads(text) for text in stdout.getvalue().splitlines()]
    assert out[0]["error"]["code"] == -32600
    assert out[0]["id"] is None
    assert out[1] == {"jsonrpc": "2.0", "id": 9, "result": {}}


@pytest.mark.parametrize(
    "message",
    [
        {"jsonrpc": "2.0", "id": 1},  # missing method
        {"jsonrpc": "2.0", "id": 1, "method": 42},  # non-string method
        {"jsonrpc": "2.0", "id": 1, "method": "ping", "params": [1, 2]},  # params not object
        {"jsonrpc": "2.0", "id": [1], "method": "ping"},  # invalid id type
        {"jsonrpc": "2.0", "id": True, "method": "ping"},  # bool id
    ],
)
def test_invalid_request_shapes_get_32600(message: dict[str, Any]) -> None:
    resp = handle_jsonrpc_message(message, provider=MockProvider())
    assert resp is not None and resp["error"]["code"] == -32600


def test_notification_tools_call_never_executes() -> None:
    provider = MockProvider()
    resp = handle_jsonrpc_message(
        {
            "jsonrpc": "2.0",
            "method": "tools/call",  # no id -> notification
            "params": {
                "name": "isolated_lead_review",
                "arguments": {
                    "task": "t",
                    "artifact": {"shots": [{"visual": "x", "wardrobe_props": "y", "camera_move": "z"}]},
                    "checklist": [{"id": "q", "description": "d"}],
                },
            },
        },
        provider=provider,
    )
    assert resp is None
    assert provider.requests == []  # no tool ran, no provider budget spent


def test_notifications_are_acknowledged_silently() -> None:
    assert (
        handle_jsonrpc_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, provider=MockProvider()
        )
        is None
    )
    assert (
        handle_jsonrpc_message(
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}},
            provider=MockProvider(),
        )
        is None
    )


# ---------------------------------------------------------------------------
# 7. run_yaml_pipeline file access + caps
# ---------------------------------------------------------------------------

def test_run_yaml_pipeline_rejects_local_path_by_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(YAML_ROOT_ENV, raising=False)
    resp = handle_jsonrpc_message(
        _tools_call(
            "run_yaml_pipeline",
            {"yaml_source": str(STANDALONE_YAML), "task": "t"},
        ),
        provider=MockProvider(),
    )
    assert resp is not None and "error" in resp
    assert "inline YAML text only" in resp["error"]["message"]


def test_run_yaml_pipeline_accepts_inline_yaml_and_flags_mock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(YAML_ROOT_ENV, raising=False)
    resp = handle_jsonrpc_message(
        _tools_call(
            "run_yaml_pipeline",
            {
                "yaml_source": STANDALONE_YAML.read_text(encoding="utf-8"),
                "task": "A lighthouse keeper guides a ferry home.",
            },
        ),
        provider=MockProvider(),
    )
    payload = _payload(resp)
    assert payload["status"] == "approved"
    assert payload["mock"] is True
    assert "warning" in payload


def test_run_yaml_pipeline_allowlist_root_permits_paths_inside_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    inside = tmp_path / "pipeline.yaml"
    inside.write_text(STANDALONE_YAML.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setenv(YAML_ROOT_ENV, str(tmp_path))
    for source in (str(inside), "pipeline.yaml"):  # absolute and root-relative
        resp = handle_jsonrpc_message(
            _tools_call(
                "run_yaml_pipeline",
                {"yaml_source": source, "task": "A lighthouse keeper guides a ferry home."},
            ),
            provider=MockProvider(),
        )
        assert _payload(resp)["status"] == "approved"


def test_run_yaml_pipeline_allowlist_rejects_paths_outside_root(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(YAML_ROOT_ENV, str(tmp_path))
    resp = handle_jsonrpc_message(
        _tools_call(
            "run_yaml_pipeline",
            {"yaml_source": str(STANDALONE_YAML), "task": "t"},
        ),
        provider=MockProvider(),
    )
    assert resp is not None and "error" in resp
    assert "allowlist" in resp["error"]["message"]


def _yaml_with_stages(count: int, *, prompt: str = "p", model: str | None = None) -> str:
    lines = ["name: x", "stages:"]
    for i in range(count):
        lines.append(f"  - id: s{i}")
        lines.append("    role: R")
        lines.append(f"    prompt: {prompt}")
        if model is not None:
            lines.append(f"    model: {model}")
        lines.append("    output_schema: {title: str}")
    return "\n".join(lines) + "\n"


def test_yaml_loader_caps_stage_count_prompt_and_model() -> None:
    with pytest.raises(ValueError, match="stages; limit is"):
        load_pipeline_yaml(_yaml_with_stages(65))
    with pytest.raises(ValueError, match="prompt exceeds"):
        load_pipeline_yaml(_yaml_with_stages(1, prompt="p" * 20_001))
    with pytest.raises(ValueError, match="'model' must be"):
        load_pipeline_yaml(_yaml_with_stages(1, model="m" * 201))
    # A pipeline at the caps still loads.
    assert len(load_pipeline_yaml(_yaml_with_stages(64)).stages) == 64


def test_yaml_loader_caps_raw_size_and_anchor_expansion() -> None:
    with pytest.raises(ValueError, match=r"exceeds .* bytes"):
        load_pipeline_yaml(_yaml_with_stages(1, prompt="p" * 300_000))
    lol = 'a: &a ["lol","lol","lol","lol","lol","lol","lol","lol","lol"]\n'
    for i in range(1, 8):
        lol += f"{chr(97 + i)}: &{chr(97 + i)} [" + ",".join(f"*{chr(96 + i)}" for _ in range(9)) + "]\n"
    lol += "name: x\nstages:\n  - id: s\n    role: R\n    prompt: p\n    output_schema: {title: str}\n"
    with pytest.raises(ValueError, match="anchor/alias expansion"):
        load_pipeline_yaml(lol)


# ---------------------------------------------------------------------------
# 8. Non-terminal review target: downstream re-run + upstream-only context
# ---------------------------------------------------------------------------

class _Out(BaseModel):
    value: str


def _chain_pipeline(**review_kwargs: Any) -> Pipeline:
    return Pipeline(
        name="chain",
        stages=[
            StageSpec(id="first", role="R", prompt="p", output_schema=_Out),
            StageSpec(id="mid", role="R", prompt="p", depends_on=["first"], output_schema=_Out),
            StageSpec(id="last", role="R", prompt="p", depends_on=["mid"], output_schema=_Out),
        ],
        review=ReviewSpec(
            target_stage="mid",
            checklist=[ChecklistRule(id="q", description="d")],
            **review_kwargs,
        ),
    )


def _chain_handler(review_prompts: list[str]) -> Any:
    def handler(req: ProviderRequest, _schema: type[BaseModel]) -> dict[str, Any]:
        if req.kind == "review":
            review_prompts.append(req.user_prompt)
            if req.round_index == 0:
                return {
                    "decision": "reject",
                    "score": 5.0,
                    "summary": "bad",
                    "issues": [
                        {
                            "target": "stage",
                            "rule": "q",
                            "severity": "blocker",
                            "reason": "r",
                            "fix_hint": "f",
                        }
                    ],
                }
            return {"decision": "approve", "score": 9.0, "summary": "ok", "issues": []}
        if req.stage_id == "mid":
            return {"value": "V2" if req.round_index else "V1"}
        if req.stage_id == "last":
            return {"value": "last-based-on-V2" if '"V2"' in req.user_prompt else "last-based-on-V1"}
        return {"value": f"{req.stage_id}-artifact"}

    return handler


def test_rework_of_non_terminal_target_reruns_downstream_before_approval() -> None:
    review_prompts: list[str] = []
    provider = MockProvider(handler=_chain_handler(review_prompts))
    result = _chain_pipeline().run("t", provider=provider)
    assert result.status == "approved"
    assert result.artifacts["mid"].value == "V2"  # type: ignore[attr-defined]
    # The downstream artifact must derive from the reworked mid, not stale V1.
    assert result.artifacts["last"].value == "last-based-on-V2"  # type: ignore[attr-defined]
    last_calls = [r for r in provider.requests if r.stage_id == "last"]
    assert len(last_calls) == 2
    assert last_calls[1].metadata.get("downstream_rerun") is True
    # Default review context: upstream (first) yes, downstream (last) never.
    for prompt in review_prompts:
        assert "first-artifact" in prompt
        assert "last-based-on" not in prompt


def test_rework_of_non_terminal_target_reruns_downstream_async() -> None:
    review_prompts: list[str] = []
    provider = MockProvider(handler=_chain_handler(review_prompts))
    result = asyncio.run(_chain_pipeline().arun("t", provider=provider))
    assert result.status == "approved"
    assert result.artifacts["last"].value == "last-based-on-V2"  # type: ignore[attr-defined]


def test_terminal_target_rework_does_not_rerun_anything_extra() -> None:
    review_prompts: list[str] = []
    provider = MockProvider(handler=_chain_handler(review_prompts))
    pipeline = Pipeline(
        name="chain",
        stages=[
            StageSpec(id="first", role="R", prompt="p", output_schema=_Out),
            StageSpec(id="mid", role="R", prompt="p", depends_on=["first"], output_schema=_Out),
        ],
        review=ReviewSpec(
            target_stage="mid", checklist=[ChecklistRule(id="q", description="d")]
        ),
    )
    result = pipeline.run("t", provider=provider)
    assert result.status == "approved"
    assert [r.stage_id for r in provider.requests] == [
        "first",
        "mid",
        "lead_review",
        "mid",
        "lead_review",
    ]


def test_explicit_extra_context_stages_still_honored() -> None:
    review_prompts: list[str] = []
    provider = MockProvider(handler=_chain_handler(review_prompts))
    result = _chain_pipeline(extra_context_stages=["last"]).run("t", provider=provider)
    assert result.status == "approved"
    assert "last-based-on" in review_prompts[0]


# ---------------------------------------------------------------------------
# 9. Cross-vendor API key leakage
# ---------------------------------------------------------------------------

def test_deepseek_and_openrouter_require_their_own_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-must-not-leak")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        make_deepseek_provider()
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        make_openrouter_provider()
    # With their own keys they construct fine.
    assert make_deepseek_provider(api_key="ds-key").name == "deepseek"
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert make_openrouter_provider().name == "openrouter"


def test_openai_provider_refuses_third_party_base_url_without_explicit_key() -> None:
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIProvider(base_url="https://api.deepseek.com/v1")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIProvider(base_url="http://localhost:11434/v1")  # keyless local needs a dummy
    # Explicit key (incl. dummy for local), official endpoint, and default are fine.
    OpenAIProvider(base_url="https://api.deepseek.com/v1", api_key="ds-key")
    OpenAIProvider(base_url="http://localhost:11434/v1", api_key="ollama")
    OpenAIProvider(base_url="https://api.openai.com/v1")
    OpenAIProvider()


def test_openai_provider_env_base_url_cannot_smuggle_openai_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai-must-not-leak")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://openrouter.ai/api/v1")
    provider = OpenAIProvider()  # no explicit base_url/key
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        provider._get_client()


def test_ollama_preset_still_constructs_with_dummy_key() -> None:
    assert make_ollama_provider().name == "ollama"
