"""Google Gemini provider using the current google-genai Interactions API."""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any, TypeVar

from pydantic import BaseModel

from thinkshift.contracts import UsageStats
from thinkshift.effort import Effort, gemini_thinking_level
from thinkshift.providers.base import ModelProvider, ProviderRequest, ProviderResponse
from thinkshift.telemetry import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

DEFAULT_GEMINI_MODELS: dict[Effort, str] = {
    Effort.NONE: "gemini-3.5-flash-lite",
    Effort.LOW: "gemini-helium",
    Effort.MEDIUM: "gemini-helium",
    Effort.HIGH: "gemini-4-neon",
    Effort.MAX: "gemini-4-carbon",
}


class GeminiProvider(ModelProvider):
    """Adapter for Google Gemini via `google-genai >= 3.8.0` Interactions API.

    Maps ThinkShift `Effort` tiers onto `generation_config.thinking_level`
    (`minimal`, `low`, `medium`, `high`, `xhigh`), clamped to the levels
    the target model supports (MAX stays on frontier `gemini-4-carbon`,
    which caps at `high` and rejects `xhigh`), with `store=False` for
    strict stateless isolation on lead-reviewer gates.
    """

    name = "gemini"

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
        self._model_by_effort = dict(DEFAULT_GEMINI_MODELS)
        if model_by_effort:
            self._model_by_effort.update(model_by_effort)
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            from google import genai
        except ImportError as exc:
            raise ImportError(
                "GeminiProvider requires 'google-genai>=3.8.0'. "
                "Install it with: pip install 'thinkshift[gemini]'"
            ) from exc
        self._client = genai.Client(api_key=self._api_key) if self._api_key else genai.Client()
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
        thinking_level = gemini_thinking_level(model_id, request.effort)

        start = time.perf_counter()
        interaction = client.interactions.create(
            model=model_id,
            input=request.user_prompt,
            system_instruction=request.system_prompt,
            store=False,
            generation_config={"thinking_level": thinking_level},
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": output_schema.model_json_schema(),
            },
        )
        latency_ms = (time.perf_counter() - start) * 1000.0

        raw_text = interaction.output_text or ""
        parsed = output_schema.model_validate_json(raw_text)

        raw_usage = getattr(interaction, "usage", None)
        input_tokens = int(getattr(raw_usage, "total_input_tokens", 0) or 0)
        output_tokens = int(getattr(raw_usage, "total_output_tokens", 0) or 0)
        thought_tokens = int(getattr(raw_usage, "total_thought_tokens", 0) or 0)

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
