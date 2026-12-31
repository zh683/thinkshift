"""Anthropic Claude provider mapping Effort tiers onto adaptive thinking + effort."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Mapping
from typing import Any, TypeVar

from pydantic import BaseModel

from thinkshift.contracts import UsageStats
from thinkshift.effort import (
    ANTHROPIC_EFFORT,
    ANTHROPIC_MAX_TOKENS,
    ANTHROPIC_THINKING_TYPE,
    Effort,
)
from thinkshift.providers.base import ModelProvider, ProviderRequest, ProviderResponse
from thinkshift.telemetry import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

# claude-sonnet-4-5 retired 2026-11-30 and claude-opus-4-5 retires
# 2027-01-22. Current lineup: Haiku 5.5 (thinking can be disabled),
# Sonnet 5.6 and Opus 5.6 (adaptive thinking always on).
DEFAULT_ANTHROPIC_MODELS: dict[Effort, str] = {
    Effort.NONE: "claude-haiku-5-5",
    Effort.LOW: "claude-haiku-5-5",
    Effort.MEDIUM: "claude-sonnet-5-6",
    Effort.HIGH: "claude-sonnet-5-6",
    Effort.MAX: "claude-opus-5-6",
}

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class AnthropicProvider(ModelProvider):
    """Adapter for Anthropic Messages API with adaptive thinking + output_config.effort."""

    name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        model_by_effort: Mapping[Effort, str] | None = None,
        client: Any | None = None,
    ) -> None:
        self._api_key = api_key
        self._default_model = model
        self._model_by_effort = dict(DEFAULT_ANTHROPIC_MODELS)
        if model_by_effort:
            self._model_by_effort.update(model_by_effort)
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import anthropic
        except ImportError as exc:
            raise ImportError(
                "AnthropicProvider requires 'anthropic>=2.10.0' "
                "(output_config.effort / adaptive thinking). "
                "Install it with: pip install 'thinkshift[anthropic]'"
            ) from exc
        self._client = anthropic.Anthropic(api_key=self._api_key) if self._api_key else anthropic.Anthropic()
        return self._client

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
        client = self._get_client()
        model_id = self.resolve_model(request.effort, request.model)
        effort = ANTHROPIC_EFFORT[request.effort]

        schema_json = json.dumps(output_schema.model_json_schema(), ensure_ascii=False)
        sys_prompt = (
            f"{request.system_prompt}\n\n"
            f"Return ONLY raw JSON (no markdown fences) matching this JSON Schema:\n{schema_json}"
        )

        # Current models reject thinking.budget_tokens (HTTP 400); depth
        # is steered by output_config.effort under adaptive thinking.
        # max_tokens stays within the SDK non-streaming ceiling (21,333)
        # so this synchronous call is never refused before sending.
        kwargs: dict[str, Any] = {
            "model": model_id,
            "max_tokens": ANTHROPIC_MAX_TOKENS[request.effort],
            "system": sys_prompt,
            "messages": [{"role": "user", "content": request.user_prompt}],
            "thinking": {"type": ANTHROPIC_THINKING_TYPE[request.effort]},
            "output_config": {"effort": effort},
        }

        start = time.perf_counter()
        message = client.messages.create(**kwargs)
        latency_ms = (time.perf_counter() - start) * 1000.0

        text_parts = [
            block.text
            for block in getattr(message, "content", [])
            if getattr(block, "type", None) == "text"
        ]
        raw_text = _FENCE_RE.sub("", "\n".join(text_parts).strip()).strip()
        parsed = output_schema.model_validate_json(raw_text)

        raw_usage = getattr(message, "usage", None)
        input_tokens = int(getattr(raw_usage, "input_tokens", 0) or 0)
        total_output_tokens = int(getattr(raw_usage, "output_tokens", 0) or 0)
        # Thinking tokens are included in output_tokens and reported in
        # usage.output_tokens_details.thinking_tokens; split them out so
        # cost estimation does not double-count.
        details = getattr(raw_usage, "output_tokens_details", None)
        thought_tokens = int(
            getattr(details, "thinking_tokens", 0)
            or getattr(raw_usage, "thinking_tokens", 0)
            or 0
        )
        output_tokens = max(0, total_output_tokens - thought_tokens)

        usage = UsageStats(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thought_tokens=thought_tokens,
            latency_ms=latency_ms,
            cost_usd=estimate_cost_usd(
                model_id,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                thought_tokens=thought_tokens,
            ),
        )
        return ProviderResponse(data=parsed, model=model_id, usage=usage, raw_text=raw_text)
