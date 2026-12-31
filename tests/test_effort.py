"""Unit tests for Effort ordering, escalation ladders, and provider mapping completeness."""

from thinkshift.effort import (
    ANTHROPIC_EFFORT,
    ANTHROPIC_MAX_TOKENS,
    ANTHROPIC_NON_STREAMING_MAX_TOKENS,
    ANTHROPIC_THINKING_TYPE,
    DEEPSEEK_REASONING_EFFORT,
    GEMINI_SUPPORTED_THINKING_LEVELS,
    GEMINI_THINKING_LEVEL,
    OPENAI_REASONING_EFFORT,
    Effort,
    EffortLadder,
    gemini_thinking_level,
)


def test_effort_ordering() -> None:
    ordered = [Effort.NONE, Effort.LOW, Effort.MEDIUM, Effort.HIGH, Effort.MAX]
    assert ordered == sorted(reversed(ordered))
    assert Effort.LOW < Effort.MEDIUM < Effort.HIGH < Effort.MAX


def test_ladder_escalates_monotonically_and_caps() -> None:
    ladder = EffortLadder.from_sequence(Effort.LOW, [Effort.MEDIUM, Effort.HIGH, Effort.MAX])
    assert ladder.effort_for_rework(0) == Effort.LOW
    assert ladder.effort_for_rework(1) == Effort.MEDIUM
    assert ladder.effort_for_rework(2) == Effort.HIGH
    assert ladder.effort_for_rework(3) == Effort.MAX
    assert ladder.effort_for_rework(10) == Effort.MAX


def test_ladder_never_downgrades() -> None:
    ladder = EffortLadder.from_sequence(Effort.HIGH, [Effort.LOW, Effort.MEDIUM])
    assert ladder.effort_for_rework(1) == Effort.HIGH


def test_all_effort_tiers_mapped_for_every_provider() -> None:
    for tier in Effort:
        assert tier in GEMINI_THINKING_LEVEL
        assert tier in OPENAI_REASONING_EFFORT
        assert tier in DEEPSEEK_REASONING_EFFORT
        assert tier in ANTHROPIC_EFFORT
        assert tier in ANTHROPIC_THINKING_TYPE
        assert tier in ANTHROPIC_MAX_TOKENS


def test_openai_effort_tiers_are_distinct_and_explicit() -> None:
    # NONE must be an explicit "none" (omitting defaults to "medium")
    # and HIGH/MAX must not collapse into the same request value.
    values = [OPENAI_REASONING_EFFORT[tier] for tier in Effort]
    assert values == ["none", "low", "medium", "high", "xhigh"]


def test_anthropic_max_tokens_within_non_streaming_ceiling() -> None:
    assert max(ANTHROPIC_MAX_TOKENS.values()) <= ANTHROPIC_NON_STREAMING_MAX_TOKENS


def test_gemini_thinking_level_clamps_to_supported_levels() -> None:
    for model, supported in GEMINI_SUPPORTED_THINKING_LEVELS.items():
        for tier in Effort:
            assert gemini_thinking_level(model, tier) in supported
    # The original P0 bug: carbon + xhigh is a guaranteed HTTP 400.
    assert gemini_thinking_level("gemini-4-carbon", Effort.MAX) == "high"
    # Unknown models keep the nominal level.
    assert gemini_thinking_level("some-future-model", Effort.MAX) == "xhigh"
