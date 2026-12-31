"""Unified reasoning / thinking effort tiers and escalation ladders across LLM providers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

_EFFORT_ORDER: tuple[str, ...] = ("none", "low", "medium", "high", "max")


class Effort(StrEnum):
    """Cross-provider thinking / reasoning intensity tier."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    MAX = "max"

    @property
    def rank(self) -> int:
        return _EFFORT_ORDER.index(self.value)

    @property
    def short_label(self) -> str:
        return {
            Effort.NONE: "NONE",
            Effort.LOW: "LOW",
            Effort.MEDIUM: "MED",
            Effort.HIGH: "HIGH",
            Effort.MAX: "MAX",
        }[self]

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, Effort):
            return NotImplemented
        return self.rank < other.rank

    def __le__(self, other: object) -> bool:
        if not isinstance(other, Effort):
            return NotImplemented
        return self.rank <= other.rank

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, Effort):
            return NotImplemented
        return self.rank > other.rank

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, Effort):
            return NotImplemented
        return self.rank >= other.rank


# Official cross-provider parameter mappings (verified 2026-12-31; see PR notes).
#
# Gemini: nominal level per tier. Not every model accepts every level
# (e.g. gemini-4-carbon caps at "high" and rejects "xhigh" with HTTP 400),
# so requests must go through gemini_thinking_level() for the target model.
GEMINI_THINKING_LEVEL: dict[Effort, str] = {
    Effort.NONE: "minimal",
    Effort.LOW: "low",
    Effort.MEDIUM: "medium",
    Effort.HIGH: "high",
    Effort.MAX: "xhigh",
}

_GEMINI_LEVEL_ORDER: tuple[str, ...] = ("minimal", "low", "medium", "high", "xhigh")

# Supported thinking_level values per Gemini model (Google thinking docs).
GEMINI_SUPPORTED_THINKING_LEVELS: dict[str, tuple[str, ...]] = {
    "gemini-3.5-flash-lite": ("minimal", "low", "medium", "high"),
    "gemini-helium": ("minimal", "low", "medium", "high", "xhigh"),
    "gemini-4-hydrogen": ("low", "medium", "high", "xhigh"),
    "gemini-4-neon": ("low", "medium", "high", "xhigh"),
    "gemini-4-carbon": ("low", "medium", "high"),
    "gemini-4-argon": ("low", "medium", "high"),
}


def gemini_thinking_level(model: str, effort: Effort) -> str:
    """Return the thinking_level to send for ``model`` at ``effort``.

    Clamps the nominal level to the nearest level the model supports
    (preferring the highest supported level below the nominal one, so
    MAX on gemini-4-carbon sends "high" instead of a 400-causing "xhigh",
    and NONE on a model without "minimal" sends "low"). Unknown models
    get the nominal level unchanged.
    """
    nominal = GEMINI_THINKING_LEVEL[effort]
    supported = GEMINI_SUPPORTED_THINKING_LEVELS.get(model)
    if supported is None or nominal in supported:
        return nominal
    nominal_rank = _GEMINI_LEVEL_ORDER.index(nominal)
    below = [lvl for lvl in supported if _GEMINI_LEVEL_ORDER.index(lvl) < nominal_rank]
    if below:
        return max(below, key=_GEMINI_LEVEL_ORDER.index)
    return min(supported, key=_GEMINI_LEVEL_ORDER.index)


# OpenAI Chat Completions reasoning_effort. NONE is sent explicitly as
# "none": omitting the parameter defaults to "medium" on current models.
# "none" is only accepted by the default NONE/LOW/MEDIUM model
# (gpt-6.1-terra); gpt-6.2-sol (HIGH/MAX) rejects "none"/"minimal".
# MAX uses "xhigh" rather than "max", which Chat Completions may reject
# on some models even when the Responses API accepts it.
OPENAI_REASONING_EFFORT: dict[Effort, str] = {
    Effort.NONE: "none",
    Effort.LOW: "low",
    Effort.MEDIUM: "medium",
    Effort.HIGH: "high",
    Effort.MAX: "xhigh",
}

# DeepSeek thinking mode has only three real effort settings
# (low/high/max; the API normalizes medium/xhigh to high). NONE sends no
# reasoning_effort and disables thinking via extra_body instead
# (see providers/presets.py). MEDIUM maps to "high" explicitly so it
# stays distinct from LOW; HIGH differs from MEDIUM by model (v4-pro).
DEEPSEEK_REASONING_EFFORT: dict[Effort, str | None] = {
    Effort.NONE: None,
    Effort.LOW: "low",
    Effort.MEDIUM: "high",
    Effort.HIGH: "high",
    Effort.MAX: "max",
}

# Anthropic current models (Claude 5.x) use adaptive thinking steered by
# output_config.effort; the legacy thinking.budget_tokens form is
# rejected with HTTP 400. Thinking can only be disabled on the NONE/LOW
# default model (claude-haiku-5-5, at effort <= high); Sonnet/Opus 5.6
# always think adaptively.
ANTHROPIC_EFFORT: dict[Effort, str] = {
    Effort.NONE: "low",
    Effort.LOW: "low",
    Effort.MEDIUM: "medium",
    Effort.HIGH: "high",
    Effort.MAX: "max",
}

ANTHROPIC_THINKING_TYPE: dict[Effort, str] = {
    Effort.NONE: "disabled",
    Effort.LOW: "adaptive",
    Effort.MEDIUM: "adaptive",
    Effort.HIGH: "adaptive",
    Effort.MAX: "adaptive",
}

# Hard output cap per tier (thinking + visible text). Kept at or below
# the Anthropic SDK non-streaming ceiling: above 21,333 the SDK refuses
# non-streaming requests before sending. Capping instead of streaming
# keeps the synchronous provider contract; effort is the soft control,
# max_tokens only bounds runaway output.
ANTHROPIC_NON_STREAMING_MAX_TOKENS = 21_333

ANTHROPIC_MAX_TOKENS: dict[Effort, int] = {
    Effort.NONE: 4_096,
    Effort.LOW: 8_192,
    Effort.MEDIUM: 12_288,
    Effort.HIGH: 16_384,
    Effort.MAX: ANTHROPIC_NON_STREAMING_MAX_TOKENS,
}

# Relative thought-token & latency multipliers used for transparent all-high baseline estimates
EFFORT_THOUGHT_MULTIPLIER: dict[Effort, float] = {
    Effort.NONE: 0.0,
    Effort.LOW: 0.25,
    Effort.MEDIUM: 0.55,
    Effort.HIGH: 1.0,
    Effort.MAX: 1.65,
}


@dataclass(frozen=True)
class EffortLadder:
    """Deterministic escalation schedule for a stage undergoing rework."""

    base: Effort
    escalate_to: tuple[Effort, ...] = (Effort.HIGH, Effort.MAX)

    def effort_for_rework(self, rework_round: int) -> Effort:
        """Return the effort tier for a 1-indexed rework round without ever downgrading."""
        if rework_round <= 0:
            return self.base
        higher_steps = [tier for tier in self.escalate_to if tier > self.base]
        if not higher_steps:
            return self.base
        idx = min(rework_round - 1, len(higher_steps) - 1)
        return higher_steps[idx]

    @classmethod
    def from_sequence(
        cls,
        base: Effort,
        escalate_to: Sequence[Effort] | None = None,
    ) -> EffortLadder:
        steps = tuple(escalate_to) if escalate_to is not None else (Effort.HIGH, Effort.MAX)
        return cls(base=base, escalate_to=steps)
