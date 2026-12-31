"""Deterministic zero-API-key MockProvider for instant demos, benchmarks, and unit tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel

from thinkshift.contracts import ReviewIssue, ReviewSeverity, ReviewVerdict, UsageStats
from thinkshift.effort import Effort
from thinkshift.providers.base import ModelProvider, ProviderRequest, ProviderResponse
from thinkshift.telemetry import estimate_cost_usd

T = TypeVar("T", bound=BaseModel)

MockHandler = Callable[[ProviderRequest, type[BaseModel]], dict[str, Any] | BaseModel]

_MOCK_MODELS: dict[Effort, str] = {
    Effort.NONE: "mock/fast-tier",
    Effort.LOW: "mock/fast-tier",
    Effort.MEDIUM: "mock/balanced-tier",
    Effort.HIGH: "mock/lead-reviewer",
    Effort.MAX: "mock/max-escalator",
}

# Realistic per-tier token & latency profiles so waterfall & benchmark numbers reflect real LLM dynamics
_TIER_PROFILES: dict[Effort, tuple[int, int, int, float]] = {
    # (input_tok, output_tok, thought_tok, latency_ms)
    Effort.NONE: (750, 320, 0, 950.0),
    Effort.LOW: (1100, 560, 260, 1550.0),
    Effort.MEDIUM: (2150, 1180, 1050, 4400.0),
    Effort.HIGH: (3200, 1380, 4600, 9800.0),
    Effort.MAX: (3600, 1520, 8200, 15400.0),
}


class MockProvider(ModelProvider):
    """Deterministic zero-key provider with realistic storyboard & API-spec demo scenarios.

    - Records every `ProviderRequest` in `.requests` so tests can strictly assert
      zero-leak context isolation and exact effort escalation sequences.
    - Supports custom `handler` override for arbitrary unit-test scenarios.
    """

    name = "mock"

    def __init__(self, *, handler: MockHandler | None = None) -> None:
        self._handler = handler
        self.requests: list[ProviderRequest] = []

    def resolve_model(self, effort: Effort, override: str | None = None) -> str:
        return override or _MOCK_MODELS[effort]

    def _simulate_usage(self, request: ProviderRequest, model_id: str) -> UsageStats:
        in_tok, out_tok, th_tok, lat_ms = _TIER_PROFILES[request.effort]
        if request.kind == "patch" and request.target_indices:
            # Surgical item patch processes a compact window rather than regenerating the full artifact
            scale = min(0.75, 0.22 + 0.16 * len(request.target_indices))
            in_tok = int(in_tok * 0.65)
            out_tok = int(out_tok * scale)
            th_tok = int(th_tok * scale)
            lat_ms = lat_ms * max(0.42, scale)
        elif request.kind == "review":
            # Round 2+ re-verifies patched items + continuity anchors rather than full cold analysis
            recheck_scale = 0.55 if request.round_index > 0 else 1.0
            in_tok = int(in_tok * (0.85 if request.round_index > 0 else 1.05))
            out_tok = int(out_tok * 0.42 * recheck_scale)
            th_tok = int(th_tok * 0.58 * recheck_scale)
            lat_ms = lat_ms * 0.55 * recheck_scale

        return UsageStats(
            input_tokens=in_tok,
            output_tokens=out_tok,
            thought_tokens=th_tok,
            latency_ms=lat_ms,
            cost_usd=estimate_cost_usd(
                model_id,
                input_tokens=in_tok,
                output_tokens=out_tok,
                thought_tokens=th_tok,
            ),
        )

    def generate_structured(
        self,
        request: ProviderRequest,
        output_schema: type[T],
    ) -> ProviderResponse[T]:
        self.requests.append(request)
        model_id = self.resolve_model(request.effort, request.model)
        usage = self._simulate_usage(request, model_id)

        if self._handler is not None:
            raw = self._handler(request, output_schema)
            parsed = (
                raw
                if isinstance(raw, output_schema)
                else output_schema.model_validate(raw)
            )
            return ProviderResponse(
                data=parsed,
                model=model_id,
                usage=usage,
                raw_text=parsed.model_dump_json(),
            )

        payload = self._built_in_scenario(request)
        parsed = output_schema.model_validate(payload)
        return ProviderResponse(
            data=parsed,
            model=model_id,
            usage=usage,
            raw_text=parsed.model_dump_json(),
        )

    def _built_in_scenario(self, request: ProviderRequest) -> dict[str, Any]:
        pipeline = str(request.metadata.get("pipeline", ""))
        if "api-spec" in pipeline or request.stage_id in ("requirements", "api_spec", "architect_gate"):
            return self._api_spec_scenario(request)
        return self._storyboard_scenario(request)

    # ------------------------------------------------------------------
    # Showcase #1: Short-Film Script -> Storyboard -> Lead Director QA
    # ------------------------------------------------------------------
    def _storyboard_scenario(self, request: ProviderRequest) -> dict[str, Any]:
        if request.stage_id == "beat_sheet":
            return {
                "title": "The Last Lantern",
                "logline": (
                    "In a rain-soaked harbor town on blackout night, a retiring lighthouse keeper "
                    "relays one final Morse signal to guide a stranded ferry home."
                ),
                "beats": [
                    {
                        "beat_number": 1,
                        "name": "Blackout Alarm",
                        "summary": "Storm kills harbor grid; Mina grabs her soaked yellow raincoat and brass lantern.",
                    },
                    {
                        "beat_number": 2,
                        "name": "The Spiral Climb",
                        "summary": "Mina climbs the leaking lighthouse stairs as distant ferry foghorns echo.",
                    },
                    {
                        "beat_number": 3,
                        "name": "Broken Shutter",
                        "summary": "The main Fresnel shutter jams; Mina risks manually pulsing the backup brass lantern.",
                    },
                    {
                        "beat_number": 4,
                        "name": "Harbor Response",
                        "summary": "The ferry answers with three horn blasts and turns safely into the channel.",
                    },
                ],
            }

        if request.stage_id == "script":
            return {
                "title": "The Last Lantern",
                "scenes": [
                    {
                        "scene_number": 1,
                        "heading": "EXT. HARBOR PIER - NIGHT (HEAVY RAIN)",
                        "action": "Harbor floodlights snap dark. MINA (62), in a drenched yellow raincoat, ignites a dented brass lantern.",
                        "dialogue": "MINA: Grid's gone. Forty passengers still outside the breakwater.",
                    },
                    {
                        "scene_number": 2,
                        "heading": "INT. LIGHTHOUSE LANTERN ROOM - NIGHT",
                        "action": "Rain lashes the curved glass. Mina pulls the rusted shutter lever—it snaps clean off. She lifts the brass lantern to the window.",
                        "dialogue": "MINA: Old steel quits. Steady hands don't.",
                    },
                    {
                        "scene_number": 3,
                        "heading": "EXT. BREAKWATER CHANNEL - NIGHT",
                        "action": "Through sheets of rain, rhythmic warm flashes cut across the black water. The ferry's searchlight swings in reply.",
                        "dialogue": "FERRY CAPTAIN (V.O. RADIO): Copy your bearing, Keeper. Coming home.",
                    },
                ],
            }

        if request.stage_id == "storyboard" and request.kind == "stage":
            # Low effort produces 3 subtle continuity/grammar errors; medium produces 2; high produces 0.
            low_mode = request.effort == Effort.LOW
            high_mode = request.effort >= Effort.HIGH
            shots = [
                {
                    "shot_number": 1,
                    "framing": "Wide establishing shot",
                    "camera_move": "Slow crane down through heavy rain",
                    "visual": "Blackout sweeps across the harbor pier; Mina stands by the jetty in a drenched yellow raincoat lighting a dented brass lantern.",
                    "wardrobe_props": "Drenched yellow raincoat, lit brass lantern",
                    "audio_cue": "Transformer pop, pouring rain, distant ferry foghorn",
                    "duration_sec": 5.0,
                },
                {
                    "shot_number": 2,
                    "framing": "Medium tracking shot",
                    "camera_move": "Handheld follow up spiral iron stairs",
                    "visual": "Mina climbs breathlessly; water drips off her yellow raincoat hem while warm lantern light strobes across wet stone walls.",
                    "wardrobe_props": "Drenched yellow raincoat, lit brass lantern",
                    "audio_cue": "Clanging boots, whistling gale, second urgent foghorn",
                    "duration_sec": 4.5,
                },
                {
                    "shot_number": 3,
                    "framing": "Close-up" if high_mode else "Medium shot",
                    "camera_move": "Tight push-in on hands" if high_mode else "Static shot",
                    "visual": (
                        "Inside the glass lantern room, water streams off Mina's drenched yellow raincoat sleeves as she yanks the rusted Fresnel shutter lever—it snaps with a metallic crack."
                        if high_mode
                        else "Inside a dry sunlit gallery, Mina in a crisp dry trench coat casually flips a modern digital switch."
                    ),
                    "wardrobe_props": (
                        "Drenched yellow raincoat, broken iron lever, lit brass lantern"
                        if high_mode
                        else "Dry beige trench coat, digital console"
                    ),
                    "audio_cue": "Rusted bolt shearing, rain hammering glass",
                    "duration_sec": 4.0,
                },
                {
                    "shot_number": 4,
                    "framing": "Extreme close-up",
                    "camera_move": "Locked-off lens with rain droplets on glass",
                    "visual": "Mina raises the dented brass lantern against the rain-streaked pane and shutters the flame with her palm in crisp Morse cadence.",
                    "wardrobe_props": "Drenched yellow raincoat cuff, dented brass lantern",
                    "audio_cue": "Rhythmic click of lantern shutter, steady breathing",
                    "duration_sec": 4.5,
                },
                {
                    "shot_number": 5,
                    "framing": "Extreme wide maritime shot" if high_mode else "Unmotivated drone spin",
                    "camera_move": "Steady telephoto hold across black waves" if high_mode else "Fast 360-degree whip spin",
                    "visual": (
                        "From the ferry bridge perspective, Mina's warm brass pulses pierce the storm; the ferry's bow searchlight sweeps back and turns cleanly into the channel."
                        if high_mode
                        else "The ferry is already docked in calm morning fog while Mina smiles from the parking lot."
                    ),
                    "wardrobe_props": (
                        "Ferry bridge searchlight, rhythmic warm lighthouse pulses"
                        if high_mode
                        else "Calm daylight dock, parked cars"
                    ),
                    "audio_cue": "Radio crackle: 'Copy your bearing, Keeper. Coming home.' + three horn blasts",
                    "duration_sec": 5.5,
                },
                {
                    "shot_number": 6,
                    "framing": "Medium close-up" if not low_mode else "Unclear shot",
                    "camera_move": "Gentle pull-back from lantern room window" if not low_mode else "Random zoom",
                    "visual": (
                        "Exhausted Mina lowers the warm brass lantern in her wet yellow raincoat, watching the ferry lights glide safely past the breakwater."
                        if not low_mode
                        else "Fade to generic city skyline montage."
                    ),
                    "wardrobe_props": (
                        "Drenched yellow raincoat, warm brass lantern"
                        if not low_mode
                        else "None"
                    ),
                    "audio_cue": "Softening rain, warm low cello sustain",
                    "duration_sec": 5.0,
                },
            ]
            return {"title": "The Last Lantern", "total_duration_sec": 28.5, "shots": shots}

        if request.stage_id == "storyboard" and request.kind == "patch":
            patches = []
            for idx in request.target_indices:
                if idx == 2:
                    patches.append(
                        {
                            "index": 2,
                            "rationale": "Restored night-storm lighting, drenched yellow raincoat continuity, and mechanical shutter failure from Beat #3.",
                            "item": {
                                "shot_number": 3,
                                "framing": "Close-up",
                                "camera_move": "Tight push-in on hands",
                                "visual": "Inside the storm-lashed lantern room, rain streams off Mina's drenched yellow raincoat sleeves as she yanks the rusted Fresnel shutter lever—it snaps clean off.",
                                "wardrobe_props": "Drenched yellow raincoat, snapped iron lever, lit brass lantern",
                                "audio_cue": "Rusted bolt shearing, rain hammering curved glass",
                                "duration_sec": 4.0,
                            },
                        }
                    )
                elif idx == 4:
                    patches.append(
                        {
                            "index": 4,
                            "rationale": "Fixed night/storm continuity, removed unmotivated 360 whip spin, and restored ferry radio payoff from Scene 3.",
                            "item": {
                                "shot_number": 5,
                                "framing": "Extreme wide maritime shot",
                                "camera_move": "Steady telephoto hold across black waves",
                                "visual": "Across black storm-tossed waves, Mina's warm brass pulses pierce the rain; the ferry's searchlight swings in reply and turns safely into the channel.",
                                "wardrobe_props": "Ferry bridge searchlight, rhythmic warm lighthouse pulses",
                                "audio_cue": "Radio crackle: 'Copy your bearing, Keeper. Coming home.' + three horn blasts",
                                "duration_sec": 5.5,
                            },
                        }
                    )
                elif idx == 5:
                    patches.append(
                        {
                            "index": 5,
                            "rationale": "Replaced generic skyline ending with grounded harbor resolution matching Mina's raincoat and brass lantern.",
                            "item": {
                                "shot_number": 6,
                                "framing": "Medium close-up",
                                "camera_move": "Gentle pull-back from lantern room window",
                                "visual": "Exhausted Mina lowers the warm brass lantern in her wet yellow raincoat, watching the ferry lights glide safely past the breakwater.",
                                "wardrobe_props": "Drenched yellow raincoat, warm brass lantern",
                                "audio_cue": "Softening rain, warm low cello sustain",
                                "duration_sec": 5.0,
                            },
                        }
                    )
            return {"patches": patches}

        if request.kind == "review":
            artifact: dict[str, Any] = request.metadata.get("artifact") or {}
            review_shots: list[dict[str, Any]] = artifact.get("shots") or []
            # Refuse to fabricate a verdict for artifacts that do not match the
            # built-in storyboard fixture shape. A mock "approve" on arbitrary
            # input would silently pass a review gate that never reviewed.
            if not review_shots or not all(
                isinstance(shot, dict)
                and isinstance(shot.get("visual"), str)
                and isinstance(shot.get("wardrobe_props"), str)
                and isinstance(shot.get("camera_move"), str)
                for shot in review_shots
            ):
                raise ValueError(
                    "MockProvider has no built-in review fixture for this artifact "
                    "(expected a storyboard artifact with a non-empty 'shots' list); "
                    "refusing to fabricate a verdict. Use a real provider, or pass "
                    "MockProvider(handler=...) with an explicit test handler."
                )
            issues: list[ReviewIssue] = []

            for idx, shot in enumerate(review_shots):
                visual = str(shot.get("visual", "")).lower()
                props = str(shot.get("wardrobe_props", "")).lower()
                move = str(shot.get("camera_move", "")).lower()
                if "trench coat" in props or "sunlit" in visual or "digital" in visual:
                    issues.append(
                        ReviewIssue(
                            target=f"shots[{idx}]",
                            rule="continuity",
                            severity=ReviewSeverity.BLOCKER,
                            reason="Wardrobe & time-of-day break: dry trench coat / sunlit gallery contradicts drenched yellow raincoat night storm.",
                            fix_hint="Keep Mina in the drenched yellow raincoat inside the storm-lashed lantern room with the rusted manual lever snapping.",
                        )
                    )
                if "morning fog" in visual or "parking lot" in visual or "360-degree whip" in move:
                    issues.append(
                        ReviewIssue(
                            target=f"shots[{idx}]",
                            rule="emotional_arc",
                            severity=ReviewSeverity.BLOCKER,
                            reason="Skips Beat #4 climax with sudden daylight dock and unmotivated 360 whip spin.",
                            fix_hint="Show the ferry answering Mina's Morse pulses across the dark stormy channel with a steady telephoto maritime shot.",
                        )
                    )
                if "city skyline" in visual or "random zoom" in move:
                    issues.append(
                        ReviewIssue(
                            target=f"shots[{idx}]",
                            rule="camera_grammar",
                            severity=ReviewSeverity.BLOCKER,
                            reason="Ending shot breaks location continuity with an unmotivated city skyline.",
                            fix_hint="Close on Mina lowering the warm brass lantern in the lighthouse window as the ferry passes the breakwater.",
                        )
                    )

            if issues:
                score = max(4.5, 9.2 - len(issues) * 1.4)
                return ReviewVerdict(
                    decision="reject",
                    score=round(score, 1),
                    summary=(
                        f"[MOCK] Rejected with {len(issues)} continuity/narrative "
                        "blocker(s); targeted rework required."
                    ),
                    issues=issues,
                ).model_dump()

            score = 9.4 if request.round_index > 0 else 9.0
            return ReviewVerdict(
                decision="approve",
                score=score,
                summary=(
                    f"[MOCK] All {len(review_shots)} shots maintain strict night-storm "
                    "continuity, coherent camera grammar, and clear emotional payoff. "
                    "Scripted mock verdict — not a real model review."
                ),
                issues=[],
            ).model_dump()

        raise ValueError(f"MockProvider has no built-in fixture for stage '{request.stage_id}'.")

    # ------------------------------------------------------------------
    # Showcase #2: Requirements -> API Spec -> Isolated Architect Gate
    # ------------------------------------------------------------------
    def _api_spec_scenario(self, request: ProviderRequest) -> dict[str, Any]:
        if request.stage_id == "requirements":
            return {
                "service_name": "billing-ledger-api",
                "core_entities": ["Account", "Charge", "Refund", "LedgerEntry"],
                "non_functional_rules": [
                    "All write endpoints that move money must require Idempotency-Key header.",
                    "All list endpoints must enforce cursor pagination with bounded limit.",
                ],
            }

        if request.stage_id == "api_spec" and request.kind == "stage":
            low_mode = request.effort == Effort.LOW
            high_mode = request.effort >= Effort.HIGH
            endpoints = [
                {
                    "method": "GET",
                    "path": "/v1/accounts/{account_id}",
                    "summary": "Fetch account balance and status",
                    "idempotency_required": False,
                    "pagination": "none",
                    "auth_scope": "billing:read",
                },
                {
                    "method": "POST",
                    "path": "/v1/charges",
                    "summary": "Create a customer charge",
                    "idempotency_required": high_mode,
                    "pagination": "none",
                    "auth_scope": "billing:write",
                },
                {
                    "method": "POST",
                    "path": "/v1/refunds",
                    "summary": "Issue a partial or full refund",
                    "idempotency_required": not low_mode,
                    "pagination": "none",
                    "auth_scope": "billing:write",
                },
                {
                    "method": "GET",
                    "path": "/v1/ledger/entries",
                    "summary": "List immutable ledger entries",
                    "idempotency_required": False,
                    "pagination": "cursor (max 100)" if high_mode else "unbounded",
                    "auth_scope": "billing:read",
                },
            ]
            return {"service_name": "billing-ledger-api", "version": "v1", "endpoints": endpoints}

        if request.stage_id == "api_spec" and request.kind == "patch":
            patches = []
            for idx in request.target_indices:
                if idx == 1:
                    patches.append(
                        {
                            "index": 1,
                            "rationale": "Enforced mandatory Idempotency-Key header on POST /v1/charges to prevent double billing.",
                            "item": {
                                "method": "POST",
                                "path": "/v1/charges",
                                "summary": "Create a customer charge (requires Idempotency-Key header)",
                                "idempotency_required": True,
                                "pagination": "none",
                                "auth_scope": "billing:write",
                            },
                        }
                    )
                elif idx == 2:
                    patches.append(
                        {
                            "index": 2,
                            "rationale": "Enforced mandatory Idempotency-Key header on POST /v1/refunds.",
                            "item": {
                                "method": "POST",
                                "path": "/v1/refunds",
                                "summary": "Issue a partial or full refund (requires Idempotency-Key header)",
                                "idempotency_required": True,
                                "pagination": "none",
                                "auth_scope": "billing:write",
                            },
                        }
                    )
                elif idx == 3:
                    patches.append(
                        {
                            "index": 3,
                            "rationale": "Replaced unbounded list response with cursor pagination capped at 100 items.",
                            "item": {
                                "method": "GET",
                                "path": "/v1/ledger/entries",
                                "summary": "List immutable ledger entries with cursor pagination",
                                "idempotency_required": False,
                                "pagination": "cursor (max 100)",
                                "auth_scope": "billing:read",
                            },
                        }
                    )
            return {"patches": patches}

        if request.kind == "review":
            artifact_api: dict[str, Any] = request.metadata.get("artifact") or {}
            review_endpoints: list[dict[str, Any]] = artifact_api.get("endpoints") or []
            if not review_endpoints or not all(
                isinstance(ep, dict)
                and isinstance(ep.get("method"), str)
                and isinstance(ep.get("path"), str)
                and "idempotency_required" in ep
                and "pagination" in ep
                for ep in review_endpoints
            ):
                raise ValueError(
                    "MockProvider has no built-in review fixture for this artifact "
                    "(expected an API-spec artifact with a non-empty 'endpoints' list); "
                    "refusing to fabricate a verdict. Use a real provider, or pass "
                    "MockProvider(handler=...) with an explicit test handler."
                )
            api_issues: list[ReviewIssue] = []
            for idx, ep in enumerate(review_endpoints):
                if ep.get("method") == "POST" and not ep.get("idempotency_required"):
                    api_issues.append(
                        ReviewIssue(
                            target=f"endpoints[{idx}]",
                            rule="idempotency",
                            severity=ReviewSeverity.BLOCKER,
                            reason=f"Money-moving endpoint {ep.get('path')} omits mandatory Idempotency-Key protection.",
                            fix_hint="Set idempotency_required=True and document Idempotency-Key header in summary.",
                        )
                    )
                if ep.get("method") == "GET" and ep.get("pagination") == "unbounded":
                    api_issues.append(
                        ReviewIssue(
                            target=f"endpoints[{idx}]",
                            rule="pagination",
                            severity=ReviewSeverity.BLOCKER,
                            reason=f"List endpoint {ep.get('path')} returns unbounded rows, risking OOM under large ledgers.",
                            fix_hint="Switch pagination to 'cursor (max 100)'.",
                        )
                    )
            if api_issues:
                return ReviewVerdict(
                    decision="reject",
                    score=round(max(4.5, 9.2 - len(api_issues) * 1.5), 1),
                    summary=f"[MOCK] Rejected with {len(api_issues)} API safety blocker(s).",
                    issues=api_issues,
                ).model_dump()
            return ReviewVerdict(
                decision="approve",
                score=9.3 if request.round_index > 0 else 8.9,
                summary=(
                    "[MOCK] All money-moving endpoints enforce idempotency and list "
                    "endpoints use bounded cursor pagination. Scripted mock verdict — "
                    "not a real model review."
                ),
                issues=[],
            ).model_dump()

        raise ValueError(f"MockProvider has no API-spec fixture for stage '{request.stage_id}'.")
