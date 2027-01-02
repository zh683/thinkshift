"""Command-line interface for ThinkShift (`install`, `setup`, `demo`, `run`, `bench`, `mcp`, `list`)."""

from __future__ import annotations

import argparse
import asyncio
import errno
import hashlib
import json
import stat
import sys
import tempfile
from collections.abc import Sequence
from importlib import resources
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from thinkshift.auto import prepare_auto
from thinkshift.contracts import RunResult
from thinkshift.demos import DEMO_PRESETS
from thinkshift.effort import (
    ANTHROPIC_EFFORT,
    ANTHROPIC_THINKING_TYPE,
    OPENAI_REASONING_EFFORT,
    Effort,
    gemini_thinking_level,
)
from thinkshift.engine import EventCallback, Pipeline, PipelineEvent
from thinkshift.hosts import HOST_BY_KEY, HOST_KEYS, HOST_SPECS, HostSpec, detect_installed_hosts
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


def _effort_mapping(tier: Effort) -> dict[str, str]:
    gemini_model = DEFAULT_GEMINI_MODELS[tier]
    return {
        "gemini": f"{gemini_model} ({gemini_thinking_level(gemini_model, tier)})",
        "antigravity": DEFAULT_ANTIGRAVITY_MODELS[tier],
        "codex": CODEX_REASONING_EFFORT[tier],
        "openai": OPENAI_REASONING_EFFORT[tier],
        "anthropic": f"{ANTHROPIC_THINKING_TYPE[tier]}/{ANTHROPIC_EFFORT[tier]}",
    }


def _cmd_list(console: Console, *, as_json: bool = False) -> int:
    if as_json:
        print(json.dumps({
            "demos": [
                {"key": preset.key, "title": preset.title, "description": preset.description}
                for preset in DEMO_PRESETS.values()
            ],
            "effort_tiers": {tier.value: _effort_mapping(tier) for tier in Effort},
        }, indent=2))
        return 0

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
        tier_table.add_row(tier.value, *_effort_mapping(tier).values())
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


def _progress_text(event: PipelineEvent) -> Text:
    active = ", ".join(f"{stage} ({effort.short_label})" for stage, effort in event.active)
    title = (
        f"Wave {event.wave_index}/{event.wave_count}"
        if event.phase == "stage"
        else f"{event.phase.capitalize()} · round {event.round_index}"
    )
    return Text(f"{title}: {active}")


def _run_with_progress(
    pipeline: Pipeline,
    task: str,
    *,
    provider: ModelProvider,
    console: Console,
    async_mode: bool,
    json_out: str | None,
) -> RunResult:
    def execute(on_event: EventCallback | None = None) -> RunResult:
        if async_mode:
            return asyncio.run(
                pipeline.arun(task, provider=provider, parallel_patches=True, on_event=on_event)
            )
        return pipeline.run(task, provider=provider, on_event=on_event)

    # No live escape sequences in redirected output or JSON export runs.
    if not console.is_terminal or json_out:
        return execute()
    with console.status("Preparing pipeline…") as status:
        return execute(lambda event: status.update(_progress_text(event)))


def _cmd_demo(args: argparse.Namespace, console: Console) -> int:
    preset = DEMO_PRESETS[args.preset]
    provider = _make_provider(args.provider, model=args.model, base_url=args.base_url)
    pipeline = preset.build_pipeline()
    task = args.task or preset.default_task

    result = _run_with_progress(
        pipeline,
        task,
        provider=provider,
        console=console,
        async_mode=args.async_mode,
        json_out=args.json_out,
    )

    _export_outputs(
        args,
        result_stage_id=preset.stage_id,
        result_item_field=preset.item_field,
        result_obj=result,
        console=console,
    )
    return 0


BUILTIN_EXAMPLES = {
    "code-review": "examples/code-review.yaml",
    "release-notes": "examples/release-notes.yaml",
    "storyboard": "examples/storyboard.yaml",
}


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
            "[bold red]Error:[/bold red] Pass a pipeline YAML path or --example release-notes."
        )
        return 1
    provider = _make_provider(args.provider, model=args.model, base_url=args.base_url)

    result = _run_with_progress(
        pipeline,
        args.task,
        provider=provider,
        console=console,
        async_mode=args.async_mode,
        json_out=args.json_out,
    )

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


_PROVIDER_API_KEY_ENV: dict[str, str] = {
    "gemini": "GEMINI_API_KEY",
    "antigravity": "GEMINI_API_KEY",
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}


# All non-antigravity host keys that install the portable skill directory directly.
_SKILL_HOSTS: dict[str, HostSpec] = {
    spec.key: spec for spec in HOST_SPECS if spec.kind == "skill"
}


def _load_plugin_asset(filename: str) -> str:
    """Use bundled wheel assets or their sources in an editable checkout."""
    bundled = resources.files("thinkshift").joinpath("assets", filename)
    if bundled.is_file():
        return bundled.read_text(encoding="utf-8")

    agents = Path(__file__).resolve().parents[2] / ".agents"
    skill = agents / "skills" / "thinkshift"
    sources = {
        "plugin.json": agents / "plugins" / "thinkshift" / "plugin.json",
        "SKILL.md": skill / "SKILL.md",
        "openai.yaml": skill / "agents" / "openai.yaml",
        "dispatch.py": skill / "scripts" / "dispatch.py",
    }
    return sources[filename].read_text(encoding="utf-8")


# Upgrade only official previous files, normalized to LF.
_STOCK_FILES = {
    "SKILL.md": {
        "03c3c57a9aa9388ba2e67b21ec65a9ba986e75f23d62fccd9537339198bd6af1",
        "bd170a2291ccad463d6dcd1cf425c157790a21fc295d41e4bb73646ed99efcc9",
        "bad54aac091f05dd8c99d1ddf148d13c5749c632305fcf863a5a0012ee5ba389",
    },
    "openai.yaml": {
        "1270017507c32e6ce0827f6374c564eacce4775223ac87ec97b8df029526227f",
        "fe5464207efcbba9e661b235e490c74cdcc5ee6cec2643ae8dcc0a8287dcdaac",
    },
    "dispatch.py": {"1a1bc4807fc4d79d64285190937d69f48e03f4c39c3ec411f64f00b952d2643e"},
}


def _install_skill(target: str, dest: Path) -> None:
    """Preflight all files before writing. Preserve local customizations."""
    files = {
        dest / "scripts" / "dispatch.py": _load_plugin_asset("dispatch.py"),
        dest / "SKILL.md": _load_plugin_asset("SKILL.md"),
    }
    if target == "codex":
        files[dest / "agents" / "openai.yaml"] = _load_plugin_asset("openai.yaml")

    upgrades: set[Path] = set()
    for path, content in files.items():
        if path.is_symlink() or not path.resolve().is_relative_to(dest.resolve()):
            raise FileExistsError(f"Refusing linked skill file at {path}.")
        if not path.exists():
            continue
        previous = path.read_text(encoding="utf-8")
        if previous != content:
            if hashlib.sha256(previous.encode()).hexdigest() not in _STOCK_FILES[path.name]:
                raise FileExistsError(f"Local file differs at {path}. Back it up or use --target-dir.")
            upgrades.add(path)
    for path, content in files.items():
        if path in upgrades:
            with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
                staged = Path(tmp) / path.name
                staged.write_text(content, encoding="utf-8")
                staged.replace(path)
        elif not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8") as handle:
                handle.write(content)


def _mcp_server_entry(
    provider: str,
    *,
    local: bool = False,
    model: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any]:
    extra = (
        "gemini"
        if provider in ("gemini", "antigravity")
        else (
            "anthropic"
            if provider == "anthropic"
            else ("openai" if provider in ("openai", "deepseek", "ollama", "openrouter") else "")
        )
    )
    pkg_spec = (
        f"thinkshift[{extra}] @ git+https://github.com/zh683/thinkshift.git"
        if extra
        else "git+https://github.com/zh683/thinkshift"
    )
    tail: list[str] = ["mcp", "--provider", provider]
    if model:
        tail.extend(["--model", model])
    if base_url:
        tail.extend(["--base-url", base_url])

    if local:
        return {
            "command": sys.executable,
            "args": ["-m", "thinkshift", *tail],
        }
    return {
        "command": "uvx",
        "args": ["--from", pkg_spec, "thinkshift", *tail],
    }


def _install_antigravity_plugin(
    target_dir: Path,
    mcp_entry: dict[str, Any] | None,
) -> Path:
    """Install a self-contained Antigravity plugin bundle (plugin.json + SKILL.md + optional mcp_config.json)."""
    skill_dir = target_dir / "skills" / "thinkshift"
    _install_skill("antigravity", skill_dir)
    (target_dir / "plugin.json").write_text(_load_plugin_asset("plugin.json"), encoding="utf-8")
    mcp_path = target_dir / "mcp_config.json"
    if mcp_entry is not None:
        mcp_path.write_text(
            json.dumps({"mcpServers": {"thinkshift": mcp_entry}}, indent=2) + "\n",
            encoding="utf-8",
        )
    elif mcp_path.exists():
        mcp_path.unlink()
    return target_dir


def _cmd_setup(args: argparse.Namespace, console: Console) -> int:
    target = args.agent.lower()
    provider = args.provider
    local = bool(getattr(args, "local", False))
    install = bool(getattr(args, "install", False))
    skill_only = bool(getattr(args, "skill_only", False))
    model = getattr(args, "model", None)
    base_url = getattr(args, "base_url", None)

    if args.auto_mode:
        if target != "codex" or args.target_dir or (install and args.auto_mode != "enable"):
            console.print("Auto mode is for the default Codex install. Use status or disable alone.")
            return 1
        dest = Path.home() / ".agents" / "skills" / "thinkshift"
        try:
            mode = {"enable": True, "disable": False, "status": None}[args.auto_mode]
            instructions, shadowed = prepare_auto(mode)
            if mode is True:
                if install:
                    _install_skill(target, dest)
                elif not (dest / "SKILL.md").is_file() or (dest / "SKILL.md").read_text(
                    encoding="utf-8"
                ) != _load_plugin_asset("SKILL.md"):
                    console.print("Run thinkshift setup codex --install --auto first.")
                    return 1
            shadowed.save()
            instructions.save()
        except (OSError, ValueError) as exc:
            console.print(f"Auto setup failed: {exc}", markup=False)
            return 1
        status = "enabled" if instructions.enabled else "disabled"
        console.print(f"Automatic routing {status} in {instructions.path}", markup=False)
        if shadowed.enabled:
            console.print(f"Inactive block at {shadowed.path}. Use --no-auto to remove both.", markup=False)
        if instructions.enabled and not (dest / "SKILL.md").is_file():
            console.print("Skill missing. Run thinkshift setup codex --install --auto.")
            return 1
        if mode is not None:
            console.print("Start a new Codex chat to load the updated instructions.")
        return 0

    if target in _SKILL_HOSTS:
        dest = (
            Path(args.target_dir).expanduser()
            if args.target_dir
            else _SKILL_HOSTS[target].destination()
        )
        if install:
            try:
                _install_skill(target, dest)
            except (OSError, UnicodeError) as exc:
                console.print(f"Skill installation failed: {exc}", markup=False)
                return 1
            console.print(f"Installed ThinkShift skill in {dest}", markup=False)
            console.print("Start a new chat and ask ThinkShift to check a draft. No MCP configuration changed.")
            return 0
        console.print(f"Native skill (no API key or MCP): thinkshift setup {target} --install")
        console.print(f"Destination: {dest}", markup=False)
        if target != "codex" or skill_only:
            return 0

    entry = _mcp_server_entry(provider, local=local, model=model, base_url=base_url)
    env_var = _PROVIDER_API_KEY_ENV.get(provider)

    if target == "codex":
        cmd_str = " ".join(
            f'"{part}"' if " " in part else part for part in [entry["command"], *entry["args"]]
        )
        console.print("[bold]Codex CLI — Register ThinkShift MCP Review Gate[/bold]\n")
        console.print(f"  codex mcp add thinkshift -- {cmd_str}\n")
        console.print("[bold]Or add to ~/.codex/config.toml:[/bold]\n")
        args_toml = ", ".join(json.dumps(a) for a in entry["args"])
        console.print(
            "[mcp_servers.thinkshift]\n"
            f'command = {json.dumps(entry["command"])}\n'
            f"args = [{args_toml}]\n"
        )
        return 0

    if target == "antigravity":
        if install:
            raw_target = getattr(args, "target_dir", None)
            dest = (
                Path(raw_target).expanduser()
                if raw_target
                else Path.home() / ".gemini" / "config" / "plugins" / "thinkshift"
            )
            try:
                _install_antigravity_plugin(dest, None if skill_only else entry)
            except (OSError, UnicodeError) as exc:
                console.print(f"Plugin installation failed: {exc}", markup=False)
                return 1
            console.print(f"[bold green]Installed Antigravity plugin to:[/bold green] {dest}\n")
            console.print("  • plugin.json")
            if not skill_only:
                console.print("  • mcp_config.json")
            console.print("  • skills/thinkshift/SKILL.md\n")
            if skill_only:
                console.print(
                    "[bold]Zero-Key Mode:[/bold] No API key or MCP server required — "
                    "ThinkShift runs directly in your agent."
                )
            elif env_var:
                console.print(
                    f"[bold]API Key (optional for MCP):[/bold] set `{env_var}` in your environment "
                    f'(or add `"env": {{"{env_var}": "..."}}` inside `{dest / "mcp_config.json"}`). '
                    "The native skill works without a key or MCP."
                )
            console.print(
                "[dim]Antigravity discovers plugins automatically; if MCP tools don't "
                "appear immediately, reload in Additional Options (...) → MCP Servers.[/dim]"
            )
            return 0

        cfg = {"mcpServers": {"thinkshift": entry}}
        console.print(
            "[bold]Antigravity — Workspace Auto-Discovery or Global Plugin Install[/bold]\n"
        )
        console.print(
            "Opening this repository in Antigravity auto-discovers `.agents/plugins/thinkshift/` "
            "(works zero-key via native subagents, plus optional MCP review gate).\n"
            "To install globally across all workspaces:\n"
            "  thinkshift setup antigravity --install --skill-only             # zero-key native subagents\n"
            f"  thinkshift setup antigravity --provider {provider} --local --install  # skill + local MCP server\n"
        )
        console.print("[bold]Or merge into ~/.gemini/config/mcp_config.json:[/bold]\n")
        console.print(json.dumps(cfg, indent=2))
        if env_var:
            console.print(
                f'\n[dim]Tip: if GUI Antigravity does not inherit your shell env, add '
                f'`"env": {{"{env_var}": "..."}}` to the `thinkshift` server entry '
                f"(or use `--provider ollama` / `--skill-only` for zero API keys).[/dim]"
            )
        return 0

    raise ValueError(f"Unsupported setup target '{target}'.")


def _uninstall_files(spec: HostSpec, dest: Path) -> list[Path]:
    skill_dir = dest / "skills" / "thinkshift" if spec.kind == "antigravity_plugin" else dest
    files = [skill_dir / "SKILL.md", skill_dir / "scripts" / "dispatch.py"]
    if spec.includes_openai_yaml:
        files.append(skill_dir / "agents" / "openai.yaml")
    if spec.kind == "antigravity_plugin":
        files.append(dest / "plugin.json")
    return files


def _check_uninstall_path(path: Path) -> None:
    # Do not follow links, even with --force. A linked ancestor can redirect
    # deletion outside the selected installation.
    absolute = path.absolute()
    if ".." in absolute.parts:
        raise FileExistsError(f"Refusing ambiguous uninstall path at {path}.")
    for part in (absolute, *absolute.parents):
        try:
            entry = part.lstat()
        except FileNotFoundError:
            continue
        # Windows junctions/reparse points are also outside the trusted tree.
        if stat.S_ISLNK(entry.st_mode) or (
            getattr(entry, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise FileExistsError(f"Refusing linked uninstall path at {part}.")


def _check_uninstall_file(path: Path, *, force: bool) -> None:
    _check_uninstall_path(path)
    if not path.is_file():
        raise FileExistsError(f"Not a regular managed file: {path}.")
    if force:
        return
    stock = _load_plugin_asset(path.name)
    try:
        content = path.read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise FileExistsError(f"Local file differs at {path}. Use --force to remove it.") from exc
    known = hashlib.sha256(content.encode()).hexdigest() in _STOCK_FILES.get(path.name, set())
    if content != stock and not known:
        raise FileExistsError(f"Local file differs at {path}. Use --force to remove it.")


def _cmd_uninstall(
    args: argparse.Namespace, console: Console, targets: list[HostSpec], home: Path,
) -> int:
    destinations = [
        (spec, Path(args.target_dir).expanduser() if args.target_dir else spec.destination(home))
        for spec in targets
    ]

    plan: list[tuple[Path, list[Path]]] = []
    try:
        # Preflight every selected installation before making any changes.
        for spec, dest in destinations:
            _check_uninstall_path(dest)
            if not dest.exists():
                continue
            if not dest.is_dir():
                raise FileExistsError(f"Not an installation directory: {dest}.")
            files: list[Path] = []
            for path in _uninstall_files(spec, dest):
                _check_uninstall_path(path)
                if not path.exists():
                    continue
                _check_uninstall_file(path, force=args.force)
                files.append(path)
            if files:
                plan.append((dest, files))

        for dest, files in plan:
            for path in files:
                if args.dry_run:
                    console.print(f"Would remove {path}", markup=False)
                else:
                    _check_uninstall_file(path, force=args.force)
                    path.unlink()
                    console.print(f"Removed {path}", markup=False)
            if not args.dry_run:
                # Remove only empty directories within this installation. User
                # additions and optional MCP configuration are never removed.
                dirs = {
                    parent for path in files for parent in path.parents if parent.is_relative_to(dest)
                }
                for folder in sorted(dirs, key=lambda p: len(p.parts), reverse=True):
                    if folder == dest and args.target_dir:
                        continue
                    _check_uninstall_path(folder)
                    try:
                        folder.rmdir()
                    except OSError as exc:
                        if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT):
                            raise
                if dest.exists():
                    console.print(f"Preserved remaining files or custom directory at {dest}", markup=False)
    except (OSError, UnicodeError) as exc:
        console.print(f"Skill removal refused: {exc}", markup=False)
        return 1
    if not plan:
        console.print("No managed ThinkShift skill files found.")
    return 0


def _cmd_install(args: argparse.Namespace, console: Console) -> int:
    """Zero-arg auto-detecting installer across all 12 supported coding agent hosts."""
    home = Path.home()
    if args.list_hosts:
        if args.json:
            print(json.dumps([
                {
                    "key": spec.key,
                    "display_name": spec.display_name,
                    "detected": spec.is_detected(home),
                    "destination": str(spec.destination(home)),
                    "kind": spec.kind,
                    "invoke_hint": spec.invoke_hint,
                }
                for spec in HOST_SPECS
            ], indent=2))
            return 0
        table = Table(
            title=f"Supported Host Agents ({len(HOST_SPECS)})",
            box=box.ROUNDED,
            header_style="bold",
        )
        table.add_column("Host", style="bold cyan")
        table.add_column("Name", style="bold")
        table.add_column("Detected")
        table.add_column("Destination")
        for spec in HOST_SPECS:
            detected = "[green]yes[/green]" if spec.is_detected(home) else "[dim]no[/dim]"
            table.add_row(spec.key, spec.display_name, detected, str(spec.destination(home)))
        console.print(table)
        return 0

    if args.all_hosts:
        targets: list[HostSpec] = list(HOST_SPECS)
    elif args.hosts:
        raw_keys: list[str] = []
        for entry in args.hosts:
            raw_keys.extend(part.strip().lower() for part in entry.split(",") if part.strip())
        unknown = [k for k in raw_keys if k not in HOST_BY_KEY]
        if unknown:
            console.print(
                f"Unknown host(s): {', '.join(unknown)}. Choose from: {', '.join(HOST_KEYS)}.",
                markup=False,
            )
            return 1
        seen: set[str] = set()
        targets = []
        for key in raw_keys:
            if key not in seen:
                seen.add(key)
                targets.append(HOST_BY_KEY[key])
    elif args.uninstall:
        targets = [
            spec for spec in HOST_SPECS
            if spec.destination(home).exists() or spec.destination(home).is_symlink()
        ]
    else:
        targets = detect_installed_hosts(home)

    if args.target_dir and len(targets) != 1:
        console.print("--target-dir requires selecting exactly one host via --host <agent>.")
        return 1

    if args.uninstall:
        return _cmd_uninstall(args, console, targets, home)

    if not targets:
        fallback = Path.cwd() / ".agents" / "skills" / "thinkshift"
        if args.dry_run:
            console.print(
                f"No installed host config directories detected under {home}. "
                f"Would install portable workspace skill to {fallback}",
                markup=False,
            )
            return 0
        try:
            _install_skill("codex", fallback)
        except (OSError, UnicodeError) as exc:
            console.print(f"Skill installation failed: {exc}", markup=False)
            return 1
        console.print(f"Installed ThinkShift skill in {fallback}", markup=False)
        console.print(
            "No global host config folder was detected; installed portable workspace skill instead. "
            f"Pass --host <agent> ({', '.join(HOST_KEYS)}) or --list to target a specific host.",
            markup=False,
        )
        return 0

    if args.dry_run:
        console.print(f"Would install ThinkShift into {len(targets)} host(s):")
        for spec in targets:
            dest = Path(args.target_dir).expanduser() if args.target_dir else spec.destination(home)
            console.print(f"  • {spec.display_name} ({spec.key}) → {dest}", markup=False)
        return 0

    installed: list[tuple[HostSpec, Path]] = []
    for spec in targets:
        dest = Path(args.target_dir).expanduser() if args.target_dir else spec.destination(home)
        try:
            if spec.kind == "antigravity_plugin":
                _install_antigravity_plugin(dest, None)
            else:
                _install_skill(spec.key, dest)
        except (OSError, UnicodeError) as exc:
            console.print(
                f"Skill installation failed for {spec.key} ({dest}): {exc}",
                markup=False,
            )
            return 1
        installed.append((spec, dest))

    for spec, dest in installed:
        console.print(f"Installed ThinkShift skill in {dest} ({spec.display_name})", markup=False)
    console.print(
        f"Ready across {len(installed)} host(s). Start a new chat and try "
        "`diverge`, `review`, `patch`, or `auto` — no extra API key or global instruction edits."
    )
    return 0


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

    list_p = subparsers.add_parser(
        "list", help="List built-in showcase demos and provider effort mappings."
    )
    list_p.add_argument("--json", action="store_true", help="Print the listing as JSON.")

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

    install_p = subparsers.add_parser(
        "install",
        help="Auto-detect installed coding agents (12 hosts supported) and install the ThinkShift skill.",
    )
    install_p.add_argument(
        "--host",
        dest="hosts",
        action="append",
        default=None,
        help=f"Specific host(s) to install (repeatable or comma-separated): {', '.join(HOST_KEYS)}.",
    )
    install_p.add_argument(
        "--all",
        dest="all_hosts",
        action="store_true",
        default=False,
        help=f"Install into all {len(HOST_SPECS)} supported host directories.",
    )
    install_p.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Preview detected hosts and destination paths without writing any files.",
    )
    install_p.add_argument(
        "--uninstall", action="store_true", help="Remove managed ThinkShift skill files.",
    )
    install_p.add_argument(
        "--force", action="store_true", help="With --uninstall, also remove modified managed files.",
    )
    install_p.add_argument(
        "--list",
        dest="list_hosts",
        action="store_true",
        default=False,
        help="List all supported coding agents and whether they are detected on this machine.",
    )
    install_p.add_argument(
        "--json",
        action="store_true",
        help="Print the host listing as JSON (requires --list).",
    )
    install_p.add_argument(
        "--target-dir",
        default=None,
        help="Custom destination directory (requires a single --host).",
    )

    setup_p = subparsers.add_parser(
        "setup",
        help="Install a native Agent Skill or print optional MCP configuration.",
    )
    setup_p.add_argument("agent", choices=list(HOST_KEYS), help="Target host agent.")
    auto = setup_p.add_mutually_exclusive_group()
    auto.add_argument("--auto", dest="auto_mode", action="store_const", const="enable",
                      help="Enable automatic native delegation in user-wide Codex instructions.")
    auto.add_argument("--no-auto", dest="auto_mode", action="store_const", const="disable",
                      help="Remove just the ThinkShift routing block, keeping the skill.")
    auto.add_argument("--auto-status", dest="auto_mode", action="store_const", const="status",
                      help="Check Codex auto routing without writing files.")
    setup_p.add_argument(
        "--provider",
        default="gemini",
        choices=PROVIDER_CHOICES,
        help="Backing provider used by the ThinkShift MCP review gate (default: gemini).",
    )
    setup_p.add_argument(
        "--local",
        action="store_true",
        default=False,
        help="Use the current Python executable (`python -m thinkshift mcp ...`) instead of `uvx`.",
    )
    setup_p.add_argument(
        "--install",
        action="store_true",
        default=False,
        help="Install the native skill or Antigravity plugin in your user directory.",
    )
    setup_p.add_argument(
        "--skill-only",
        action="store_true",
        default=False,
        help="Skip MCP for Antigravity. Other hosts always install the skill alone.",
    )
    setup_p.add_argument(
        "--target-dir",
        default=None,
        help="Custom destination directory for `--install` (exact skill or plugin folder).",
    )
    setup_p.add_argument("--model", default=None, help="Optional single model ID override for the MCP server.")
    setup_p.add_argument("--base-url", default=None, help="Optional base URL for OpenAI-compatible endpoints.")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "install":
        if args.json and not args.list_hosts:
            parser.error("install --json requires --list")
        if args.force and not args.uninstall:
            parser.error("install --force requires --uninstall")
        if args.uninstall and args.list_hosts:
            parser.error("install --uninstall cannot be combined with --list")

    if args.command == "mcp":
        return _cmd_mcp(args)

    console = Console()
    if args.command in {"demo", "run", "bench"} and args.provider == "mock":
        console.print("[yellow]Mock demo · scripted output and simulated usage.[/yellow]")
    if args.command == "list":
        return _cmd_list(console, as_json=args.json)
    if args.command == "demo":
        return _cmd_demo(args, console)
    if args.command == "run":
        return _cmd_run(args, console)
    if args.command == "bench":
        return _cmd_bench(args, console)
    if args.command == "install":
        return _cmd_install(args, console)
    if args.command == "setup":
        return _cmd_setup(args, console)
    parser.error(f"Unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
