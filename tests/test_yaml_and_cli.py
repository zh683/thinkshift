"""Tests for declarative YAML loading, CLI commands, and HTML/Markdown/JSON exporters."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from thinkshift import load_pipeline_yaml
from thinkshift.cli import main as cli_main
from thinkshift.demos import (
    API_SPEC_SCHEMAS,
    DEFAULT_API_SPEC_TASK,
    DEFAULT_STORYBOARD_TASK,
    DEMO_PRESETS,
    STORYBOARD_SCHEMAS,
)
from thinkshift.providers import MockProvider

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_load_and_run_storyboard_yaml() -> None:
    yaml_path = REPO_ROOT / "examples" / "short_film_storyboard" / "pipeline.yaml"
    pipeline = load_pipeline_yaml(yaml_path, schemas=STORYBOARD_SCHEMAS)
    result = pipeline.run(DEFAULT_STORYBOARD_TASK, provider=MockProvider())
    assert result.status == "approved"
    assert result.rework_rounds == 1


def test_load_and_run_api_spec_yaml() -> None:
    yaml_path = REPO_ROOT / "examples" / "api_spec_review" / "pipeline.yaml"
    pipeline = load_pipeline_yaml(yaml_path, schemas=API_SPEC_SCHEMAS)
    result = pipeline.run(DEFAULT_API_SPEC_TASK, provider=MockProvider())
    assert result.status == "approved"


def test_cli_list_demo_and_bench_exports(tmp_path: Path) -> None:
    assert cli_main(["list"]) == 0

    json_out = tmp_path / "trace.json"
    html_out = tmp_path / "report.html"
    md_out = tmp_path / "bench.md"

    assert (
        cli_main(
            [
                "demo",
                "storyboard",
                "--json-out",
                str(json_out),
                "--html-out",
                str(html_out),
            ]
        )
        == 0
    )
    trace = json.loads(json_out.read_text(encoding="utf-8"))
    assert trace["status"] == "approved"
    assert trace["cost_savings_pct"] > 0
    assert "ThinkShift" in html_out.read_text(encoding="utf-8")

    assert cli_main(["bench", "storyboard", "--md-out", str(md_out)]) == 0
    md_text = md_out.read_text(encoding="utf-8")
    assert "| **thinkshift** | PASS |" in md_text


def test_cli_run_builtin_example(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Built-in example must work from any cwd (uvx users have no examples/ dir).
    monkeypatch.chdir(tmp_path)
    json_out = tmp_path / "example-trace.json"
    assert (
        cli_main(
            [
                "run",
                "--example",
                "storyboard",
                "--task",
                "Harbor blackout rescue",
                "--async",
                "--json-out",
                str(json_out),
            ]
        )
        == 0
    )
    trace = json.loads(json_out.read_text(encoding="utf-8"))
    assert trace["status"] == "approved"


def test_cli_list_json(capsys: pytest.CaptureFixture[str]) -> None:
    from thinkshift.effort import (
        ANTHROPIC_EFFORT,
        ANTHROPIC_THINKING_TYPE,
        OPENAI_REASONING_EFFORT,
        Effort,
        gemini_thinking_level,
    )
    from thinkshift.providers.antigravity import DEFAULT_ANTIGRAVITY_MODELS
    from thinkshift.providers.codex_cli import CODEX_REASONING_EFFORT
    from thinkshift.providers.gemini import DEFAULT_GEMINI_MODELS

    assert cli_main(["list", "--json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "\x1b" not in captured.out
    report = json.loads(captured.out)
    assert report["demos"] == [
        {"key": p.key, "title": p.title, "description": p.description}
        for p in DEMO_PRESETS.values()
    ]
    assert set(report) == {"demos", "effort_tiers"}
    assert report["effort_tiers"] == {
        tier.value: {
            "gemini": f"{DEFAULT_GEMINI_MODELS[tier]} ({gemini_thinking_level(DEFAULT_GEMINI_MODELS[tier], tier)})",
            "antigravity": DEFAULT_ANTIGRAVITY_MODELS[tier],
            "codex": CODEX_REASONING_EFFORT[tier],
            "openai": OPENAI_REASONING_EFFORT[tier],
            "anthropic": f"{ANTHROPIC_THINKING_TYPE[tier]}/{ANTHROPIC_EFFORT[tier]}",
        }
        for tier in Effort
    }
    assert cli_main(["list"]) == 0
    legacy = capsys.readouterr()
    assert "Built-in Demos" in legacy.out
    assert "Unified Thinking Effort Mapping" in legacy.out
    assert legacy.err == ""
