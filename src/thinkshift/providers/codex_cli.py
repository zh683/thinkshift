"""OpenAI Codex CLI execution backend (`codex exec`) with effort routing and schema enforcement."""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

from thinkshift.contracts import UsageStats
from thinkshift.effort import Effort
from thinkshift.providers.base import ModelProvider, ProviderRequest, ProviderResponse
from thinkshift.telemetry import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

SubprocessRunner = Callable[[Sequence[str], str, Path | None], subprocess.CompletedProcess[str]]

# Mirrors the OpenAI API mapping: "minimal" is rejected by both default
# models, gpt-6.1-terra accepts "none", gpt-6.2-sol supports "xhigh".
CODEX_REASONING_EFFORT: dict[Effort, str] = {
    Effort.NONE: "none",
    Effort.LOW: "low",
    Effort.MEDIUM: "medium",
    Effort.HIGH: "high",
    Effort.MAX: "xhigh",
}

DEFAULT_CODEX_MODELS: dict[Effort, str] = {
    Effort.NONE: "gpt-6.1-terra",
    Effort.LOW: "gpt-6.1-terra",
    Effort.MEDIUM: "gpt-6.1-terra",
    Effort.HIGH: "gpt-6.2-sol",
    Effort.MAX: "gpt-6.2-sol",
}

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _default_runner(
    cmd: Sequence[str],
    prompt: str,
    cwd: Path | None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(cmd),
        input=prompt,
        text=True,
        capture_output=True,
        cwd=str(cwd) if cwd else None,
        check=False,
    )


def _extract_codex_usage(stdout: str, prompt_text: str, output_text: str) -> tuple[int, int, int]:
    """Parse JSONL usage events from `codex exec --json` when present; otherwise approximate tokens."""
    in_tok = 0
    out_tok = 0
    thought_tok = 0
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        usage = event.get("usage") if isinstance(event, dict) else None
        if isinstance(usage, dict):
            in_tok += int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
            out_tok += int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
            thought_tok += int(usage.get("reasoning_tokens") or usage.get("thought_tokens") or 0)
    if in_tok == 0 and out_tok == 0:
        in_tok = max(1, len(prompt_text) // 4)
        out_tok = max(1, len(output_text) // 4)
    return in_tok, out_tok, thought_tok


class CodexCLIProvider(ModelProvider):
    """Execute ThinkShift stages and isolated reviews via non-interactive OpenAI `codex exec`.

    - Maps ThinkShift `Effort` tiers to `-c model_reasoning_effort=<level>`.
    - Passes each stage's Pydantic JSON Schema via `--output-schema <tmp.json>` and
      captures clean structured JSON via `-o <out.json>`.
    - Enforces `--sandbox read-only` automatically on lead-reviewer gates so skeptical
      reviewers cannot mutate workspace files.
    """

    name = "codex"

    def __init__(
        self,
        *,
        executable: str = "codex",
        model: str | None = None,
        model_by_effort: Mapping[Effort, str] | None = None,
        cwd: str | Path | None = None,
        stage_sandbox: str = "read-only",
        extra_args: Sequence[str] = (),
        runner: SubprocessRunner | None = None,
    ) -> None:
        self._executable = executable
        self._default_model = model
        self._model_by_effort = dict(DEFAULT_CODEX_MODELS)
        if model_by_effort:
            self._model_by_effort.update(model_by_effort)
        self._cwd = Path(cwd) if cwd else None
        self._stage_sandbox = stage_sandbox
        self._extra_args = tuple(extra_args)
        self._runner = runner or _default_runner

    def resolve_model(self, effort: Effort, override: str | None = None) -> str:
        if override:
            return override
        if self._default_model:
            return self._default_model
        return self._model_by_effort[effort]

    def generate_structured(
        self,
        request: ProviderRequest,
        output_schema: type[T],
    ) -> ProviderResponse[T]:
        model_id = self.resolve_model(request.effort, request.model)
        reasoning_effort = CODEX_REASONING_EFFORT[request.effort]
        # Lead-reviewer gates always run read-only for strict isolation
        sandbox = "read-only" if request.kind == "review" else self._stage_sandbox

        combined_prompt = (
            f"{request.system_prompt}\n\n"
            f"{request.user_prompt}\n\n"
            "Return ONLY valid JSON matching the provided --output-schema."
        )

        with tempfile.TemporaryDirectory(prefix="thinkshift_codex_") as tmp:
            tmp_dir = Path(tmp)
            schema_path = tmp_dir / "schema.json"
            out_path = tmp_dir / "output.json"
            schema_path.write_text(
                json.dumps(output_schema.model_json_schema(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

            cmd: list[str] = [
                self._executable,
                "exec",
                "--json",
                "--sandbox",
                sandbox,
                "-m",
                model_id,
                "-c",
                f"model_reasoning_effort={reasoning_effort}",
                "--output-schema",
                str(schema_path),
                "-o",
                str(out_path),
                *self._extra_args,
                "-",
            ]

            start = time.perf_counter()
            proc = self._runner(cmd, combined_prompt, self._cwd)
            latency_ms = (time.perf_counter() - start) * 1000.0

            if proc.returncode != 0:
                err_msg = (proc.stderr or proc.stdout or "").strip()
                raise RuntimeError(
                    f"Codex CLI exited with code {proc.returncode} on stage '{request.stage_id}': {err_msg}"
                )

            raw_text = (
                out_path.read_text(encoding="utf-8").strip()
                if out_path.exists()
                else (proc.stdout or "").strip()
            )

        clean_json = _FENCE_RE.sub("", raw_text).strip()
        parsed = output_schema.model_validate_json(clean_json)

        in_tok, out_tok, thought_tok = _extract_codex_usage(
            proc.stdout or "", combined_prompt, clean_json
        )
        usage = UsageStats(
            input_tokens=in_tok,
            output_tokens=out_tok,
            thought_tokens=thought_tok,
            latency_ms=latency_ms,
            cost_usd=estimate_cost_usd(
                model_id,
                input_tokens=in_tok,
                output_tokens=out_tok,
                thought_tokens=thought_tok,
            ),
        )
        return ProviderResponse(
            data=parsed,
            model=f"codex:{model_id}",
            usage=usage,
            raw_text=clean_json,
        )
