"""Offline comparison of exported pipeline telemetry; no artifacts or prompts are rendered."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator


class TraceUsage(BaseModel):
    """Require reported metrics rather than silently supplying zero for missing data."""

    cost_usd: float = Field(ge=0, allow_inf_nan=False)
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    thought_tokens: int = Field(ge=0)


class TraceFinding(BaseModel):
    severity: Literal["blocker", "warn"]


class TraceVerdict(BaseModel):
    score: float = Field(ge=0, le=10, allow_inf_nan=False)
    issues: list[TraceFinding]


class TraceStep(BaseModel):
    step_index: int = Field(ge=0)
    stage_id: str = Field(min_length=1)
    kind: Literal["stage", "patch", "review"]
    usage: TraceUsage
    verdict: TraceVerdict | None
    patched_targets: list[str]


class Trace(BaseModel):
    pipeline_name: str = Field(min_length=1)
    status: Literal["approved", "completed", "escalated_to_human"]
    # Older traces may not have this disclosure. Preserve uncertainty, never claim live.
    simulated: bool | None = None
    steps: list[TraceStep]

    @model_validator(mode="after")
    def unique_step_indices(self) -> Trace:
        if len({step.step_index for step in self.steps}) != len(self.steps):
            raise ValueError("duplicate step_index")
        return self


@dataclass(frozen=True)
class StageMetrics:
    calls: int
    cost_usd: float
    latency_ms: float
    thought_tokens: int
    score: float | None
    blockers: int | None
    patched_items: int


def read_trace(path: Path) -> Trace:
    try:
        return Trace.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        # Validation errors can contain original prompt or artifact data. Do not echo it.
        raise ValueError(f"Invalid trace: {exc.error_count()} validation error(s)") from None


def summarize(trace: Trace) -> dict[str, StageMetrics]:
    grouped: dict[str, list[TraceStep]] = defaultdict(list)
    for step in sorted(trace.steps, key=lambda step: step.step_index):
        grouped[step.stage_id].append(step)
    result: dict[str, StageMetrics] = {}
    for stage_id, steps in grouped.items():
        latest = next((step.verdict for step in reversed(steps) if step.verdict is not None), None)
        result[stage_id] = StageMetrics(
            calls=len(steps),
            cost_usd=sum(step.usage.cost_usd for step in steps),
            latency_ms=sum(step.usage.latency_ms for step in steps),
            thought_tokens=sum(step.usage.thought_tokens for step in steps),
            score=latest.score if latest is not None else None,
            blockers=sum(issue.severity == "blocker" for issue in latest.issues)
            if latest is not None
            else None,
            patched_items=len({target for step in steps for target in step.patched_targets}),
        )
    return result


def _cell(value: str) -> str:
    # Do not let a stage identifier break a table row or introduce raw HTML/Markdown.
    safe = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    safe = safe.replace("\\", "&#92;").replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
    return (
        safe.replace("`", "&#96;")
        .replace("[", "&#91;")
        .replace("]", "&#93;")
        .replace("*", "&#42;")
        .replace("_", "&#95;")
        .replace("@", "&#64;")
    )


def _pair(a: float | int | None, b: float | int | None, decimals: int = 0) -> str:
    def fmt(n: float | int | None) -> str:
        return "—" if n is None else f"{n:,.{decimals}f}"

    delta = "" if a is None or b is None else f" ({b - a:+,.{decimals}f})"
    return f"{fmt(a)} → {fmt(b)}{delta}"


def _mode(trace: Trace) -> str:
    if trace.simulated is True:
        return "simulated"
    if trace.simulated is False:
        return "reported non-mock"
    return "unknown"


def diff_markdown(before: Trace, after: Trace) -> str:
    """A deterministic stage-ID comparison; cost estimates and summed latency are labelled."""

    a, b = summarize(before), summarize(after)
    lines = [
        "# ThinkShift trace comparison",
        "",
        f"Pipeline: {_cell(before.pipeline_name)} → {_cell(after.pipeline_name)}",
        f"Status: {before.status} → {after.status}",
        f"Evidence: {_mode(before)} → {_mode(after)}.",
        "Cost is reported estimated USD; latency is the sum of step times, not wall-clock runtime.",
        "Scores/blockers are from the last verdict for a stage; patched items are unique targets.",
        "A missing stage or verdict is shown as —, not as zero. Deltas are after minus before.",
        "",
        "| Stage | Calls | Cost (USD) | Latency (ms) | Thought tokens | Last score | Blockers | Patched items |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    if before.pipeline_name != after.pipeline_name:
        lines.insert(
            5, "Warning: pipeline names differ; matched IDs do not guarantee equivalent work."
        )
    if before.simulated != after.simulated or before.simulated is None:
        lines.insert(
            5, "Warning: evidence modes differ or are unknown; treat comparisons accordingly."
        )
    for stage_id in sorted(a.keys() | b.keys()):
        left, right = a.get(stage_id), b.get(stage_id)

        def metric(
            name: str,
            decimals: int = 0,
            earlier: StageMetrics | None = left,
            later: StageMetrics | None = right,
        ) -> str:
            return _pair(getattr(earlier, name, None), getattr(later, name, None), decimals)

        label = _cell(stage_id)
        if left is None:
            label += " (added)"
        if right is None:
            label += " (removed)"
        lines.append(
            f"| {label} | {metric('calls')} | {metric('cost_usd', 6)} | "
            f"{metric('latency_ms', 1)} | {metric('thought_tokens')} | {metric('score', 1)} | "
            f"{metric('blockers')} | {metric('patched_items')} |"
        )
    return "\n".join(lines) + "\n"
