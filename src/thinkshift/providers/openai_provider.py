"""OpenAI and OpenAI-compatible provider with unified reasoning_effort routing."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Mapping
from typing import Any, TypeVar
from urllib.parse import urlparse

from pydantic import BaseModel

from thinkshift.contracts import UsageStats
from thinkshift.effort import OPENAI_REASONING_EFFORT, Effort
from thinkshift.providers.base import ModelProvider, ProviderRequest, ProviderResponse
from thinkshift.telemetry import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

# gpt-5 / gpt-5-mini shut down 2026-12-11; OpenAI's replacements are
# gpt-6.1-terra (accepts reasoning_effort="none") for the low tiers and
# gpt-6.2-sol (rejects "none"/"minimal", supports "xhigh") for HIGH/MAX.
DEFAULT_OPENAI_MODELS: dict[Effort, str] = {
    Effort.NONE: "gpt-6.1-terra",
    Effort.LOW: "gpt-6.1-terra",
    Effort.MEDIUM: "gpt-6.1-terra",
    Effort.HIGH: "gpt-6.2-sol",
    Effort.MAX: "gpt-6.2-sol",
}


_OFFICIAL_OPENAI_HOST = "api.openai.com"


def _is_official_openai_base_url(base_url: str) -> bool:
    return (urlparse(base_url).hostname or "").lower() == _OFFICIAL_OPENAI_HOST


def _require_explicit_key_for_third_party(base_url: str | None, api_key: str | None) -> None:
    """Refuse to let the OpenAI SDK fall back to OPENAI_API_KEY for other vendors.

    Without an explicit ``api_key`` the SDK reads ``OPENAI_API_KEY`` from the
    environment and sends it as a Bearer token to whatever ``base_url`` is
    configured — leaking the OpenAI key to DeepSeek/OpenRouter/etc. A
    non-official endpoint therefore requires an explicit key (a dummy value
    such as ``"ollama"`` for keyless local servers).
    """
    if base_url and not api_key and not _is_official_openai_base_url(base_url):
        raise ValueError(
            f"Refusing to use non-OpenAI base_url '{base_url}' without an explicit "
            "api_key: the OpenAI SDK would otherwise send your OPENAI_API_KEY to "
            "that endpoint. Pass the endpoint's own key explicitly (or a dummy "
            "value for a keyless local server)."
        )


class OpenAIProvider(ModelProvider):
    """Adapter for OpenAI and OpenAI-compatible endpoints (OpenRouter, DeepSeek, vLLM, etc.)."""

    name = "openai"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        model_by_effort: Mapping[Effort, str] | None = None,
        reasoning_effort_by_effort: Mapping[Effort, str | None] | None = None,
        extra_body_by_effort: Mapping[Effort, Mapping[str, Any]] | None = None,
        client: Any | None = None,
    ) -> None:
        # Fail at construction, before any request can leak OPENAI_API_KEY.
        if client is None:
            _require_explicit_key_for_third_party(base_url, api_key)
        self._api_key = api_key
        self._base_url = base_url
        self._default_model = model
        self._model_by_effort = dict(DEFAULT_OPENAI_MODELS)
        if model_by_effort:
            self._model_by_effort.update(model_by_effort)
        # Per-endpoint effort wire format: OpenAI-compatible presets
        # (DeepSeek, Ollama) override these; a None effort omits the
        # reasoning_effort parameter entirely.
        self._reasoning_effort_by_effort: dict[Effort, str | None] = dict(
            OPENAI_REASONING_EFFORT
        )
        if reasoning_effort_by_effort:
            self._reasoning_effort_by_effort.update(reasoning_effort_by_effort)
        self._extra_body_by_effort: dict[Effort, dict[str, Any]] = {}
        if extra_body_by_effort:
            self._extra_body_by_effort.update(
                {tier: dict(body) for tier, body in extra_body_by_effort.items()}
            )
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        # The SDK also honors OPENAI_BASE_URL from the environment; apply the
        # same guard to that effective endpoint before constructing it.
        effective_base_url = self._base_url or os.environ.get("OPENAI_BASE_URL")
        _require_explicit_key_for_third_party(effective_base_url, self._api_key)
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "OpenAIProvider requires 'openai>=1.60.0'. "
                "Install it with: pip install 'thinkshift[openai]'"
            ) from exc
        kwargs: dict[str, Any] = {}
        if self._api_key:
            kwargs["api_key"] = self._api_key
        if self._base_url:
            kwargs["base_url"] = self._base_url
        self._client = OpenAI(**kwargs)
        return self._client

    @property
    def base_url(self) -> str | None:
        return self._base_url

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
        reasoning_effort = self._reasoning_effort_by_effort[request.effort]

        schema_json = json.dumps(output_schema.model_json_schema(), ensure_ascii=False)
        sys_prompt = (
            f"{request.system_prompt}\n\n"
            f"Respond ONLY with valid JSON conforming to this schema:\n{schema_json}"
        )

        kwargs: dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": request.user_prompt},
            ],
            "response_format": {"type": "json_object"},
        }
        if reasoning_effort is not None:
            kwargs["reasoning_effort"] = reasoning_effort
        extra_body = self._extra_body_by_effort.get(request.effort)
        if extra_body:
            kwargs["extra_body"] = dict(extra_body)

        start = time.perf_counter()
        completion = client.chat.completions.create(**kwargs)
        latency_ms = (time.perf_counter() - start) * 1000.0

        raw_text = (completion.choices[0].message.content or "").strip()
        parsed = output_schema.model_validate_json(raw_text)

        raw_usage = getattr(completion, "usage", None)
        input_tokens = int(getattr(raw_usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(raw_usage, "completion_tokens", 0) or 0)
        details = getattr(raw_usage, "completion_tokens_details", None)
        thought_tokens = int(getattr(details, "reasoning_tokens", 0) or 0)
        output_tokens = max(0, completion_tokens - thought_tokens)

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
