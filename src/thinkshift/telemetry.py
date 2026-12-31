"""Cost estimation, Rich terminal waterfall rendering, and Markdown/HTML report export."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

from rich import box
from rich.console import Console, Group
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from thinkshift.contracts import BenchmarkReport, RunResult, StepRecord
from thinkshift.effort import Effort

# Transparent reference pricing ($ per 1M tokens: input, output_or_thought)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    # Gemini & Antigravity current family (standard rates, 2026-12)
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-helium": (1.50, 7.50),
    "gemini-4-hydrogen": (1.50, 7.50),
    "gemini-4-neon": (3.00, 15.00),
    "gemini-4-carbon": (4.00, 20.00),
    # OpenAI current family (short-context standard rates)
    "gpt-6.1-terra": (1.00, 5.00),
    "gpt-6.2-sol": (2.00, 10.00),
    "openai/gpt-6.1-terra": (1.00, 5.00),
    "openai/gpt-6.2-sol": (2.00, 10.00),
    # Anthropic Claude current family (Haiku 5.5: prompts <=100k tokens)
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-6": (2.00, 10.00),
    "claude-opus-5-6": (4.00, 20.00),
    # DeepSeek (peak rates; off-peak is half) & local Ollama presets
    "deepseek-flash": (0.30, 1.20),
    "deepseek-v4-pro": (1.32, 3.96),
    "qwen3:8b": (0.0, 0.0),
    "deepseek-r1:14b": (0.0, 0.0),
    # Built-in deterministic mock provider
    "mock/fast-tier": (0.25, 1.20),
    "mock/balanced-tier": (0.80, 3.60),
    "mock/lead-reviewer": (2.20, 10.50),
    "mock/max-escalator": (3.00, 14.00),
}


def estimate_cost_usd(
    model: str,
    *,
    input_tokens: int,
    output_tokens: int,
    thought_tokens: int = 0,
) -> float:
    """Compute estimated USD cost for a single call."""
    in_rate, out_rate = MODEL_PRICING_PER_1M.get(model, (1.00, 5.00))
    return (input_tokens * in_rate + (output_tokens + thought_tokens) * out_rate) / 1_000_000.0


def _effort_badge(step: StepRecord) -> Text:
    styles = {
        Effort.NONE: "dim",
        Effort.LOW: "cyan",
        Effort.MEDIUM: "yellow",
        Effort.HIGH: "bold magenta",
        Effort.MAX: "bold red",
    }
    if step.escalated_from is not None:
        return Text(
            f"{step.escalated_from.short_label}→{step.effort.short_label}",
            style="bold bright_yellow",
        )
    suffix = "·iso" if step.context_isolated else ""
    return Text(f"{step.effort.short_label}{suffix}", style=styles[step.effort])


def _status_badge(step: StepRecord) -> Text:
    if step.status == "approved":
        return Text(f"✓ {step.detail}", style="bold green")
    if step.status == "rejected":
        return Text(f"✗ {step.detail}", style="bold red")
    if step.status == "patched":
        return Text(f"↻ {step.detail}", style="bold cyan")
    return Text(f"✓ {step.detail}", style="green")


def _fmt_tok(count: int) -> str:
    if count >= 1000:
        return f"{count / 1000:.1f}k"
    return str(count)


def render_run_waterfall(result: RunResult, console: Console | None = None) -> None:
    """Print the ThinkShift execution waterfall, reviewer findings, and savings summary."""
    out = console or Console()

    table = Table(
        box=box.SIMPLE_HEAVY,
        show_header=True,
        header_style="bold",
        expand=True,
        pad_edge=False,
        padding=(0, 1),
    )
    table.add_column("Step", style="bold", no_wrap=True)
    table.add_column("Effort", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    table.add_column("Tok", justify="right", no_wrap=True, min_width=4)
    table.add_column("Time", justify="right", no_wrap=True, min_width=4)
    table.add_column("Cost", justify="right", no_wrap=True, min_width=7)

    finding_lines: list[Text] = []
    for step in result.steps:
        prefix = f"{step.step_index}. {step.stage_id}"
        if step.kind == "patch":
            prefix = f"{step.step_index}. {step.stage_id}·r{step.round_index}"
        elif step.kind == "review" and step.round_index > 0:
            prefix = f"{step.step_index}. {step.stage_id}·r{step.round_index + 1}"

        table.add_row(
            prefix,
            _effort_badge(step),
            _status_badge(step),
            _fmt_tok(step.usage.total_tokens),
            f"{step.usage.latency_ms / 1000:.1f}s",
            f"${step.usage.cost_usd:.4f}",
        )

        if step.verdict and step.status == "rejected":
            finding_lines.append(
                Text.from_markup(
                    f"[bold red]Lead Reviewer Findings[/bold red] [dim](step {step.step_index}, isolated context):[/dim]"
                )
            )
            for idx, issue in enumerate(step.verdict.blockers):
                branch = "└─" if idx == len(step.verdict.blockers) - 1 else "├─"
                finding_lines.append(
                    Text.from_markup(
                        f"  [red]{branch} {issue.target}[/red] [bold]\\[{issue.rule}][/bold] {issue.reason}"
                    )
                )

    status_color = "green" if result.status in ("approved", "completed") else "yellow"
    cost_delta = -result.cost_savings_pct
    time_delta = -result.latency_savings_pct
    summary_line = Text.from_markup(
        f"[bold]Total:[/bold] ${result.total_usage.cost_usd:.4f} · "
        f"{result.total_usage.latency_ms / 1000:.1f}s · "
        f"{result.total_usage.total_tokens:,} tok ({result.total_usage.thought_tokens:,} thought)\n"
        f"[bold]vs All-High est:[/bold] ${result.baseline_all_high_cost_usd:.4f} "
        f"([bold green]{cost_delta:+.1f}% cost[/bold green], "
        f"[bold green]{time_delta:+.1f}% time[/bold green])"
    )

    body_parts: list[Any] = [table]
    if finding_lines:
        body_parts.extend(finding_lines)
    body_parts.extend([Rule(style="dim"), summary_line])

    out.print(
        Panel(
            Group(*body_parts),
            title=f"[bold]ThinkShift[/bold] · {result.pipeline_name} (run #{result.run_id})",
            border_style=status_color,
            box=box.ROUNDED,
        )
    )


def render_patch_diff(
    result: RunResult,
    *,
    stage_id: str,
    item_field: str,
    console: Console | None = None,
) -> None:
    """Display a concise before/after comparison for surgically patched items."""
    out = console or Console()
    before_obj = result.initial_artifacts.get(stage_id)
    after_obj = result.artifacts.get(stage_id)
    if before_obj is None or after_obj is None:
        return

    before_items: list[Any] = before_obj.model_dump().get(item_field, [])
    after_items: list[Any] = after_obj.model_dump().get(item_field, [])
    changed_indices = [
        i for i in range(min(len(before_items), len(after_items))) if before_items[i] != after_items[i]
    ]
    if not changed_indices:
        return

    diff_table = Table(box=box.SIMPLE, expand=True, show_header=True, header_style="bold")
    diff_table.add_column("Target", style="bold cyan", no_wrap=True)
    diff_table.add_column("Before (Draft)", style="red")
    diff_table.add_column("After (Escalated Patch)", style="green")

    for idx in changed_indices:
        b_item = before_items[idx]
        a_item = after_items[idx]
        changed_keys = [k for k in a_item if b_item.get(k) != a_item.get(k)]
        before_summary = "\n".join(f"{k}: {b_item.get(k)}" for k in changed_keys)
        after_summary = "\n".join(f"{k}: {a_item.get(k)}" for k in changed_keys)
        diff_table.add_row(f"{item_field}[{idx}]", before_summary, after_summary)

    out.print(
        Panel(
            diff_table,
            title=f"[bold]Surgical Patch Diff[/bold] · {stage_id}.{item_field} ({len(changed_indices)}/{len(after_items)} touched)",
            border_style="cyan",
            box=box.ROUNDED,
        )
    )


def render_benchmark_table(report: BenchmarkReport, console: Console | None = None) -> None:
    """Render side-by-side benchmark table comparing all-low, all-high, and thinkshift."""
    out = console or Console()
    table = Table(
        box=box.SIMPLE_HEAVY,
        expand=True,
        header_style="bold",
        pad_edge=False,
        padding=(0, 1),
    )
    table.add_column("Strategy", style="bold", no_wrap=True)
    table.add_column("QA Result", no_wrap=True)
    table.add_column("Tokens", justify="right", no_wrap=True)
    table.add_column("Thought", justify="right", no_wrap=True)
    table.add_column("Time", justify="right", no_wrap=True)
    table.add_column("Cost", justify="right", no_wrap=True)
    table.add_column("vs High", justify="right", no_wrap=True)

    all_high = report.row_for("all-high")
    ref_cost = all_high.cost_usd if all_high and all_high.cost_usd > 0 else 0.0

    for row in report.rows:
        if row.status == "PASS":
            res_txt = Text(f"✓ {row.eval_score:.1f}", style="bold green")
        else:
            res_txt = Text(
                f"✗ {row.eval_score:.1f} ({row.blockers_remaining} blk)",
                style="bold red",
            )
        delta = (
            f"{((row.cost_usd - ref_cost) / ref_cost) * 100:+.0f}%"
            if ref_cost > 0 and row.strategy != "all-high"
            else "base"
        )
        name_style = "bold bright_yellow" if row.strategy == "thinkshift" else "bold"
        table.add_row(
            Text(row.strategy, style=name_style),
            res_txt,
            _fmt_tok(row.total_tokens),
            _fmt_tok(row.thought_tokens),
            f"{row.latency_ms / 1000:.1f}s",
            f"${row.cost_usd:.4f}",
            delta,
        )

    out.print(
        Panel(
            Group(table, Text(f"Task: {report.task_preview}", style="dim")),
            title=f"[bold]ThinkShift Benchmark[/bold] · {report.pipeline_name}",
            border_style="bright_white",
            box=box.ROUNDED,
        )
    )


def export_benchmark_markdown(report: BenchmarkReport) -> str:
    """Export a clean GitHub-flavored Markdown benchmark table ready for README / Show HN."""
    all_high = report.row_for("all-high")
    ref_cost = all_high.cost_usd if all_high and all_high.cost_usd > 0 else 0.0
    lines = [
        f"## ThinkShift Benchmark — `{report.pipeline_name}`",
        "",
        f"> Task: {report.task_preview}",
        "",
        "| Strategy | QA Gate | Score | Blockers | Reworks | Tokens (Thought) | Latency | Cost | vs All-High |",
        "| --- | :---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in report.rows:
        delta = (
            f"{((row.cost_usd - ref_cost) / ref_cost) * 100:+.0f}%"
            if ref_cost > 0 and row.strategy != "all-high"
            else "baseline"
        )
        label = f"**{row.strategy}**" if row.strategy == "thinkshift" else row.strategy
        gate = "PASS" if row.status == "PASS" else "FAIL"
        lines.append(
            f"| {label} | {gate} | {row.eval_score:.1f}/10 | {row.blockers_remaining} | "
            f"{row.rework_rounds} | {row.total_tokens:,} ({row.thought_tokens:,}) | "
            f"{row.latency_ms / 1000:.1f}s | ${row.cost_usd:.4f} | {delta} |"
        )
    lines.append("")
    return "\n".join(lines)


def export_run_html(result: RunResult, output_path: Path) -> Path:
    """Export a self-contained monochrome editorial HTML waterfall report for sharing."""
    rows_html: list[str] = []
    for step in result.steps:
        effort_label = (
            f"⚡ {step.escalated_from.short_label} → {step.effort.short_label}"
            if step.escalated_from
            else f"{step.effort.short_label}{' (isolated)' if step.context_isolated else ''}"
        )
        badge_cls = {
            "approved": "ok",
            "ok": "ok",
            "patched": "patch",
            "rejected": "reject",
        }[step.status]
        rows_html.append(
            "<tr>"
            f"<td><strong>{step.step_index}. {escape(step.stage_id)}</strong><div class='sub'>{escape(step.role)} · {escape(step.model)}</div></td>"
            f"<td><span class='pill'>{escape(effort_label)}</span></td>"
            f"<td><span class='badge {badge_cls}'>{escape(step.detail)}</span></td>"
            f"<td class='num'>{step.usage.total_tokens:,}<div class='sub'>{step.usage.thought_tokens:,} thought</div></td>"
            f"<td class='num'>{step.usage.latency_ms / 1000:.1f}s</td>"
            f"<td class='num'>${step.usage.cost_usd:.4f}</td>"
            "</tr>"
        )
        if step.verdict and step.status == "rejected":
            for issue in step.verdict.blockers:
                rows_html.append(
                    "<tr class='issue-row'>"
                    f"<td colspan='6'>↳ <code>{escape(issue.target)}</code> "
                    f"<strong>[{escape(issue.rule)}]</strong> {escape(issue.reason)} "
                    f"— <em>Fix: {escape(issue.fix_hint)}</em></td>"
                    "</tr>"
                )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>ThinkShift Trace — {escape(result.pipeline_name)} (#{escape(result.run_id)})</title>
<style>
  :root {{ --bg:#fafafa; --card:#ffffff; --fg:#18181b; --muted:#71717a; --border:#18181b; --soft:#f4f4f5; }}
  body {{ margin:0; padding:32px 20px; background:var(--bg); color:var(--fg); font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
  .wrap {{ max-width:960px; margin:0 auto; }}
  .card {{ background:var(--card); border:1.6px solid var(--border); border-radius:14px; box-shadow:5px 5px 0 #18181b; padding:24px; }}
  h1 {{ margin:0 0 6px; font-size:22px; letter-spacing:-0.02em; }}
  .meta {{ color:var(--muted); font-family:ui-monospace,Consolas,monospace; font-size:12px; margin-bottom:20px; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:20px; }}
  .kpi {{ background:var(--soft); border:1px solid #d4d4d8; border-radius:10px; padding:12px; }}
  .kpi .label {{ font-size:11px; color:var(--muted); text-transform:uppercase; font-family:ui-monospace,Consolas,monospace; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  table {{ width:100%; border-collapse:collapse; }}
  th, td {{ text-align:left; padding:10px 8px; border-bottom:1px solid #e4e4e7; vertical-align:top; }}
  th {{ font-family:ui-monospace,Consolas,monospace; font-size:11px; text-transform:uppercase; color:var(--muted); }}
  .num {{ text-align:right; font-family:ui-monospace,Consolas,monospace; }}
  .sub {{ font-size:11px; color:var(--muted); font-family:ui-monospace,Consolas,monospace; }}
  .pill {{ display:inline-block; padding:2px 8px; border-radius:999px; border:1px solid #18181b; font:600 11px ui-monospace,Consolas,monospace; background:#f4f4f5; }}
  .badge {{ display:inline-block; padding:2px 8px; border-radius:6px; font:600 11px ui-monospace,Consolas,monospace; }}
  .badge.ok {{ background:#18181b; color:#fff; }}
  .badge.patch {{ background:#e4e4e7; color:#18181b; }}
  .badge.reject {{ background:#fee2e2; color:#991b1b; }}
  .issue-row td {{ background:#fff7f7; font-size:12px; padding-left:24px; color:#52525b; }}
</style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>ThinkShift · {escape(result.pipeline_name)}</h1>
      <div class="meta">run #{escape(result.run_id)} · status: {escape(result.status)} · rework rounds: {result.rework_rounds}</div>
      <div class="kpis">
        <div class="kpi"><div class="label">Total Cost</div><div class="val">${result.total_usage.cost_usd:.4f}</div></div>
        <div class="kpi"><div class="label">vs All-High Cost</div><div class="val">{-result.cost_savings_pct:+.1f}%</div></div>
        <div class="kpi"><div class="label">Total Latency</div><div class="val">{result.total_usage.latency_ms / 1000:.1f}s</div></div>
        <div class="kpi"><div class="label">Thought Tokens</div><div class="val">{result.total_usage.thought_tokens:,}</div></div>
      </div>
      <table>
        <thead><tr><th>Step</th><th>Effort</th><th>Status</th><th class="num">Tokens</th><th class="num">Latency</th><th class="num">Cost</th></tr></thead>
        <tbody>{"".join(rows_html)}</tbody>
      </table>
    </div>
  </div>
</body>
</html>
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    return output_path
