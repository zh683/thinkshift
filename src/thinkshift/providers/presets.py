"""First-class OpenAI-compatible provider presets for DeepSeek, local Ollama, and OpenRouter."""

from __future__ import annotations

import os
from collections.abc import Mapping

from thinkshift.effort import Effort
from thinkshift.providers.openai_provider import OpenAIProvider

DEEPSEEK_MODELS: dict[Effort, str] = {
    Effort.NONE: "deepseek-chat",
    Effort.LOW: "deepseek-chat",
    Effort.MEDIUM: "deepseek-chat",
    Effort.HIGH: "deepseek-reasoner",
    Effort.MAX: "deepseek-reasoner",
}

OLLAMA_MODELS: dict[Effort, str] = {
    Effort.NONE: "qwen3:8b",
    Effort.LOW: "qwen3:8b",
    Effort.MEDIUM: "qwen3:8b",
    Effort.HIGH: "deepseek-r1:14b",
    Effort.MAX: "deepseek-r1:14b",
}

OPENROUTER_MODELS: dict[Effort, str] = {
    Effort.NONE: "openai/gpt-5-mini",
    Effort.LOW: "openai/gpt-5-mini",
    Effort.MEDIUM: "openai/gpt-5-mini",
    Effort.HIGH: "openai/gpt-5",
    Effort.MAX: "openai/gpt-5",
}


def make_deepseek_provider(
    *,
    api_key: str | None = None,
    base_url: str | None = None,
    model: str | None = None,
    model_by_effort: Mapping[Effort, str] | None = None,
) -> OpenAIProvider:
    """Create a DeepSeek provider routing LOW/MED to deepseek-chat and HIGH/MAX to deepseek-reasoner."""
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
        base_url=base_url or os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        model=model,
        model_by_effort=mapping,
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
