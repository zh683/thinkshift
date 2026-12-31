"""First-class OpenAI-compatible provider presets for DeepSeek, local Ollama, and OpenRouter."""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from thinkshift.effort import DEEPSEEK_REASONING_EFFORT, Effort
from thinkshift.providers.openai_provider import OpenAIProvider

# deepseek-chat / deepseek-reasoner retired 2026-07-24. Current IDs are
# deepseek-flash (V4.1-Flash) and deepseek-v4-pro; reasoning is thinking
# mode inside both models, not a separate model.
DEEPSEEK_MODELS: dict[Effort, str] = {
    Effort.NONE: "deepseek-flash",
    Effort.LOW: "deepseek-flash",
    Effort.MEDIUM: "deepseek-flash",
    Effort.HIGH: "deepseek-v4-pro",
    Effort.MAX: "deepseek-v4-pro",
}

# Thinking is on by default at effort "high", so every tier sets the
# toggle explicitly via extra_body; NONE disables it outright.
DEEPSEEK_THINKING_BODY: dict[Effort, dict[str, Any]] = {
    Effort.NONE: {"thinking": {"type": "disabled"}},
    Effort.LOW: {"thinking": {"type": "enabled"}},
    Effort.MEDIUM: {"thinking": {"type": "enabled"}},
    Effort.HIGH: {"thinking": {"type": "enabled"}},
    Effort.MAX: {"thinking": {"type": "enabled"}},
}

# Ollama's OpenAI-compatible endpoint has no verified "none"/"xhigh"
# reasoning_effort support for the default local models, so the preset
# pins the previous wire values instead of inheriting the OpenAI map.
OLLAMA_REASONING_EFFORT: dict[Effort, str | None] = {
    Effort.NONE: None,
    Effort.LOW: "low",
    Effort.MEDIUM: "medium",
    Effort.HIGH: "high",
    Effort.MAX: "high",
}

OLLAMA_MODELS: dict[Effort, str] = {
    Effort.NONE: "qwen3:8b",
    Effort.LOW: "qwen3:8b",
    Effort.MEDIUM: "qwen3:8b",
    Effort.HIGH: "deepseek-r1:14b",
    Effort.MAX: "deepseek-r1:14b",
}

OPENROUTER_MODELS: dict[Effort, str] = {
    Effort.NONE: "openai/gpt-6.1-terra",
    Effort.LOW: "openai/gpt-6.1-terra",
    Effort.MEDIUM: "openai/gpt-6.1-terra",
    Effort.HIGH: "openai/gpt-6.2-sol",
    Effort.MAX: "openai/gpt-6.2-sol",
}


def make_deepseek_provider(
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    model_by_effort: Mapping[Effort, str] | None = None,
) -> OpenAIProvider:
    """Create a DeepSeek provider: NONE/LOW/MED on deepseek-flash, HIGH/MAX on deepseek-v4-pro."""
    mapping = dict(DEEPSEEK_MODELS)
    if model_by_effort:
        mapping.update(model_by_effort)
    resolved_key = api_key or os.environ.get("DEEPSEEK_API_KEY")
    if not resolved_key:
        raise ValueError(
            "DeepSeek provider requires DEEPSEEK_API_KEY (or api_key=...); refusing "
            "to fall back to OPENAI_API_KEY, which must never be sent to DeepSeek."
        )
    provider = OpenAIProvider(
        api_key=resolved_key,
        base_url=base_url or os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=model,
        model_by_effort=mapping,
        reasoning_effort_by_effort=DEEPSEEK_REASONING_EFFORT,
        extra_body_by_effort=DEEPSEEK_THINKING_BODY,
    )
    provider.name = "deepseek"
    return provider


def make_ollama_provider(
    *,
    base_url: str | None = None,
    model: str | None = None,
    model_by_effort: Mapping[Effort, str] | None = None,
) -> OpenAIProvider:
    """Create a local Ollama provider via its OpenAI-compatible /v1 endpoint (zero API cost)."""
    mapping = dict(OLLAMA_MODELS)
    if model_by_effort:
        mapping.update(model_by_effort)
    provider = OpenAIProvider(
        api_key=os.environ.get("OLLAMA_API_KEY", "ollama"),
        base_url=base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        model=model,
        model_by_effort=mapping,
        reasoning_effort_by_effort=OLLAMA_REASONING_EFFORT,
    )
    provider.name = "ollama"
    return provider


def make_openrouter_provider(
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    model_by_effort: Mapping[Effort, str] | None = None,
) -> OpenAIProvider:
    """Create an OpenRouter provider supporting multi-vendor effort routing behind one key."""
    mapping = dict(OPENROUTER_MODELS)
    if model_by_effort:
        mapping.update(model_by_effort)
    resolved_key = api_key or os.environ.get("OPENROUTER_API_KEY")
    if not resolved_key:
        raise ValueError(
            "OpenRouter provider requires OPENROUTER_API_KEY (or api_key=...); "
            "refusing to fall back to OPENAI_API_KEY, which must never be sent "
            "to OpenRouter."
        )
    provider = OpenAIProvider(
        api_key=resolved_key,
        base_url=base_url or os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        model=model,
        model_by_effort=mapping,
    )
    provider.name = "openrouter"
    return provider
