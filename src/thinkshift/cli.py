"""Command-line interface for ThinkShift (`demo`, `run`, `bench`, `mcp`, `list`)."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path

from rich import box
from rich.console import Console
from rich.table import Table

from thinkshift.demos import DEMO_PRESETS
from thinkshift.effort import (
    ANTHROPIC_EFFORT,
    ANTHROPIC_THINKING_TYPE,
    OPENAI_REASONING_EFFORT,
    Effort,
    gemini_thinking_level,
)
from thinkshift.mcp_server import serve_stdio
from thinkshift.providers import (
    AnthropicProvider,
    AntigravityProvider,
    CodexCLIProvider,
    GeminiProvider,
    MockProvider,
    ModelProvider,
    OpenAIProvider,
    make_deepseek_provider,
    make_ollama_provider,
    make_openrouter_provider,
)
from thinkshift.providers.antigravity import DEFAULT_ANTIGRAVITY_MODELS
from thinkshift.providers.codex_cli import CODEX_REASONING_EFFORT
from thinkshift.providers.gemini import DEFAULT_GEMINI_MODELS
from thinkshift.telemetry import (
    export_benchmark_markdown,
    export_run_html,
    render_benchmark_table,
    render_patch_diff,
    render_run_waterfall,
)
from thinkshift.yaml_loader import load_pipeline_yaml

PROVIDER_CHOICES = [
    "mock",
    "gemini",
    "antigravity",
    "codex",
    "openai",
    "anthropic",
    "deepseek",
    "ollama",
    "openrouter",
]


def _make_provider(
    name: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
) -> ModelProvider:
    lowered = name.lower()
    if lowered == "mock":
        return MockProvider()
    if lowered == "gemini":
        return GeminiProvider(model=model)
    if lowered == "antigravity":
        return AntigravityProvider(model=model)
    if lowered == "codex":
        return CodexCLIProvider(model=model)
    if lowered == "openai":
        return OpenAIProvider(model=model, base_url=base_url)
    if lowered == "anthropic":
        return AnthropicProvider(model=model)
    if lowered == "deepseek":
        return make_deepseek_provider(model=model, base_url=base_url)
    if lowered == "ollama":
        return make_ollama_provider(model=model, base_url=base_url)
    if lowered == "openrouter":
        return make_openrouter_provider(model=model, base_url=base_url)
    raise ValueError(
        f"Unsupported provider '{name}'. Choose from: {', '.join(PROVIDER_CHOICES)}."
    )


def _cmd_list(console: Console) -> int:
    demo_table = Table(title="Built-in Demos", box=box.ROUNDED, header_style="bold")
    demo_table.add_column("Preset", style="bold cyan")
    demo_table.add_column("Title", style="bold")
    demo_table.add_column("Orchestration Flow")
    for preset in DEMO_PRESETS.values():
        demo_table.add_row(preset.key, preset.title, preset.description)
    console.print(demo_table)

    tier_table = Table(title="Unified Thinking Effort Mapping", box=box.ROUNDED, header_style="bold")
    tier_table.add_column("Effort", style="bold yellow")
    tier_table.add_column("Gemini")
    tier_table.add_column("Antigravity Agent")
    tier_table.add_column("Codex CLI")
    tier_table.add_column("OpenAI")
    tier_table.add_column("Anthropic")
    for tier in Effort:
        gemini_model = DEFAULT_GEMINI_MODELS[tier]
        tier_table.add_row(
            tier.value,
            f"{gemini_model} ({gemini_thinking_level(gemini_model, tier)})",
            DEFAULT_ANTIGRAVITY_MODELS[tier],
            CODEX_REASONING_EFFORT[tier],
            OPENAI_REASONING_EFFORT[tier],
            f"{ANTHROPIC_THINKING_TYPE[tier]}/{ANTHROPIC_EFFORT[tier]}",
        )
    console.print(tier_table)
    return 0


def _export_outputs(
    args: argparse.Namespace,
    *,
    result_stage_id: str | None,
    result_item_field: str | None,
    result_obj: object,
    console: Console,
) -> None:
    from thinkshift.contracts import RunResult

    assert isinstance(result_obj, RunResult)
    render_run_waterfall(result_obj, console=console)
    if args.diff and result_stage_id and result_item_field:
        render_patch_diff(
            result_obj,
            stage_id=result_stage_id,
            item_field=result_item_field,
            console=console,
        )
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(
            json.dumps(result_obj.to_trace_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        console.print(f"[dim]Trace JSON saved to {out_path}[/dim]")
    if args.html_out:
        html_path = export_run_html(result_obj, Path(args.html_out))
        console.print(f"[dim]HTML waterfall report saved to {html_path}[/dim]")


def _cmd_demo(args: argparse.Namespace, console: Console) -> int:
    preset = DEMO_PRESETS[args.preset]
    provider = _make_provider(args.provider, model=args.model, base_url=args.base_url)
    pipeline = preset.build_pipeline()
    task = args.task or preset.default_task

    if args.async_mode:
        result = asyncio.run(pipeline.arun(task, provider=provider, parallel_patches=True))
    else:
        result = pipeline.run(task, provider=provider)

    _export_outputs(
        args,
        result_stage_id=preset.stage_id,
        result_item_field=preset.item_field,
        result_obj=result,
        console=console,
    )
    return 0


BUILTIN_EXAMPLES = {"storyboard": "examples/storyboard.yaml"}


def _cmd_run(args: argparse.Namespace, console: Console) -> int:
    if args.example and args.pipeline_yaml:
        console.print("[bold red]Error:[/bold red] Pass either a pipeline YAML path or --example, not both.")
        return 1
    if args.example:
        yaml_text = (
            resources.files("thinkshift")
            .joinpath(BUILTIN_EXAMPLES[args.example])
            .read_text(encoding="utf-8")
        )
        pipeline = load_pipeline_yaml(yaml_text)
    elif args.pipeline_yaml:
        yaml_path = Path(args.pipeline_yaml)
        if not yaml_path.exists():
            console.print(f"[bold red]Error:[/bold red] Pipeline file not found: {yaml_path}")
            return 1
        pipeline = load_pipeline_yaml(yaml_path)
    else:
        console.print(
            "[bold red]Error:[/bold red] Pass a pipeline YAML path or --example storyboard."
        )
        return 1
    provider = _make_provider(args.provider, model=args.model, base_url=args.base_url)

    if args.async_mode:
        result = asyncio.run(pipeline.arun(args.task, provider=provider, parallel_patches=True))
    else:
        result = pipeline.run(args.task, provider=provider)

    target = pipeline.review_target_stage
    _export_outputs(
        args,
        result_stage_id=target.id if target else None,
        result_item_field=target.item_field if target else None,
        result_obj=result,
        console=console,
    )
    return 0


def _cmd_bench(args: argparse.Namespace, console: Console) -> int:
    preset = DEMO_PRESETS[args.preset]
    provider = _make_provider(args.provider, model=args.model, base_url=args.base_url)
    pipeline = preset.build_pipeline()
    task = args.task or preset.default_task

    report = pipeline.benchmark(task, provider=provider)
    render_benchmark_table(report, console=console)
    if args.md_out:
        md_path = Path(args.md_out)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(export_benchmark_markdown(report), encoding="utf-8")
        console.print(f"[dim]Markdown benchmark saved to {md_path}[/dim]")
    return 0


def _cmd_mcp(args: argparse.Namespace) -> int:
    provider = _make_provider(args.provider, model=args.model, base_url=args.base_url)
    return serve_stdio(provider)


def _cmd_setup(args: argparse.Namespace, console: Console) -> int:
    target = args.agent.lower()
    provider = args.provider
    extra = "gemini" if provider in ("gemini", "antigravity") else (
        "anthropic" if provider == "anthropic" else (
            "openai" if provider in ("openai", "deepseek", "ollama", "openrouter") else ""
        )
    )
    pkg_spec = (
        f"thinkshift[{extra}] @ git+https://github.com/zh683/thinkshift.git"
        if extra
        else "git+https://github.com/zh683/thinkshift"
    )

    if target == "codex":
        console.print("[bold]Codex CLI — Register ThinkShift MCP Review Gate[/bold]\n")
        console.print(
            f"  codex mcp add thinkshift -- uvx --from \"{pkg_spec}\" thinkshift mcp --provider {provider}\n"
        )
        console.print("[bold]Or add to ~/.codex/config.toml:[/bold]\n")
        console.print(
            "[mcp_servers.thinkshift]\n"
            'command = "uvx"\n'
            f'args = ["--from", "{pkg_spec}", "thinkshift", "mcp", "--provider", "{provider}"]\n'
        )
        console.print(
            "[bold]Install Skill:[/bold] copy `.agents/skills/thinkshift/SKILL.md` into `~/.codex/skills/thinkshift/SKILL.md`"
        )
        return 0

    if target == "antigravity":
        cfg = {
            "mcpServers": {
                "thinkshift": {
                    "command": "uvx",
                    "args": ["--from", pkg_spec, "thinkshift", "mcp", "--provider", provider],
                }
            }
        }
        console.print("[bold]Antigravity — Add to ~/.gemini/config/mcp_config.json:[/bold]\n")
        console.print(json.dumps(cfg, indent=2))
        console.print(
            "\n[bold]Skill Auto-Discovery:[/bold] Antigravity automatically discovers `.agents/skills/thinkshift/SKILL.md` "
            "in any workspace (or copy it into `~/.gemini/config/skills/thinkshift/SKILL.md` globally)."
        )
        return 0

    raise ValueError(f"Unsupported setup target '{target}'.")


def _add_provider_flags(parser: argparse.ArgumentParser, *, default_provider: str = "mock") -> None:
    parser.add_argument(
        "--provider",
        default=default_provider,
        choices=PROVIDER_CHOICES,
        help=f"Model provider (default: {default_provider}).",
    )
    parser.add_argument("--model", default=None, help="Optional single model ID override across tiers.")
    parser.add_argument("--base-url", default=None, help="Optional base URL for OpenAI-compatible endpoints.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="thinkshift",
        description="Shift thinking effort per agent stage — escalate only when the lead reviewer rejects.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("list", help="List built-in showcase demos and provider effort mappings.")

    demo_p = subparsers.add_parser(
        "demo",
        help="Run a built-in tiered-effort + lead-review showcase (zero API keys needed in mock mode).",
    )
    demo_p.add_argument(
        "preset",
        nargs="?",
        default="storyboard",
        choices=sorted(DEMO_PRESETS.keys()),
        help="Showcase preset to run (default: storyboard).",
    )
    demo_p.add_argument("--task", default=None, help="Custom task prompt overriding the preset default.")
    _add_provider_flags(demo_p, default_provider="mock")
    demo_p.add_argument(
        "--async",
        dest="async_mode",
        action="store_true",
        default=False,
        help="Execute DAG waves and item patches asynchronously in parallel.",
    )
    demo_p.add_argument(
        "--diff",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show before/after diff for surgically patched items (default: enabled).",
    )
    demo_p.add_argument("--json-out", default=None, help="Optional path to export full JSON trace.")
    demo_p.add_argument("--html-out", default=None, help="Optional path to export standalone HTML report.")

    run_p = subparsers.add_parser(
        "run",
        help="Execute any standalone declarative YAML pipeline (zero Python boilerplate required).",
    )
    run_p.add_argument(
        "pipeline_yaml",
        nargs="?",
        default=None,
        help="Path to a YAML pipeline with inline output schemas.",
    )
    run_p.add_argument(
        "--example",
        choices=sorted(BUILTIN_EXAMPLES),
        default=None,
        help="Run a built-in example pipeline shipped with the package (no clone needed).",
    )
    run_p.add_argument("--task", required=True, help="Task prompt to run through the pipeline.")
    _add_provider_flags(run_p, default_provider="mock")
    run_p.add_argument(
        "--async",
        dest="async_mode",
        action="store_true",
        default=False,
        help="Execute DAG waves and item patches asynchronously in parallel.",
    )
    run_p.add_argument(
        "--diff",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Show before/after diff for surgically patched items (default: enabled).",
    )
    run_p.add_argument("--json-out", default=None, help="Optional path to export full JSON trace.")
    run_p.add_argument("--html-out", default=None, help="Optional path to export standalone HTML report.")

    bench_p = subparsers.add_parser(
        "bench",
        help="Benchmark all-low vs all-high vs thinkshift on the same task & isolated judge.",
    )
    bench_p.add_argument(
        "preset",
        nargs="?",
        default="storyboard",
        choices=sorted(DEMO_PRESETS.keys()),
        help="Showcase preset to benchmark (default: storyboard).",
    )
    bench_p.add_argument("--task", default=None, help="Custom task prompt.")
    _add_provider_flags(bench_p, default_provider="mock")
    bench_p.add_argument("--md-out", default=None, help="Optional path to export Markdown benchmark table.")

    mcp_p = subparsers.add_parser(
        "mcp",
        help=(
            "Start a stdio MCP server exposing isolated_lead_review and run_yaml_pipeline "
            "tools. Defaults to a real provider (gemini): a review gate must never "
            "silently approve with scripted mock verdicts. Pass --provider mock only "
            "for local demos; mock verdicts are loudly flagged as such."
        ),
    )
    _add_provider_flags(mcp_p, default_provider="gemini")

    setup_p = subparsers.add_parser(
        "setup",
        help="Print copy-paste MCP + Skill installation snippets for Codex CLI or Antigravity.",
    )
    setup_p.add_argument("agent", choices=["codex", "antigravity"], help="Target host agent.")
    setup_p.add_argument(
        "--provider",
        default="gemini",
        choices=PROVIDER_CHOICES,
        help="Backing provider used by the ThinkShift MCP review gate (default: gemini).",
    )

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mcp":
        return _cmd_mcp(args)

    console = Console()
    if args.command == "list":
        return _cmd_list(console)
    if args.command == "demo":
        return _cmd_demo(args, console)
    if args.command == "run":
        return _cmd_run(args, console)
    if args.command == "bench":
        return _cmd_bench(args, console)
    if args.command == "setup":
        return _cmd_setup(args, console)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
