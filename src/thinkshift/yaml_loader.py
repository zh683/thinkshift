"""Declarative YAML pipeline loader supporting both registered Pydantic schemas and zero-Python inline schemas."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, create_model

from thinkshift.contracts import ChecklistRule, ReviewSpec, StageSpec
from thinkshift.effort import Effort
from thinkshift.engine import Pipeline

# Hard caps so a hostile or accidental YAML document (e.g. supplied through
# the MCP run_yaml_pipeline tool) cannot exhaust memory or provider budget:
# raw size, anchor/alias expansion, stage count, and per-field lengths.
MAX_YAML_BYTES = 256 * 1024
MAX_YAML_EXPANDED_NODES = 20_000
MAX_YAML_EXPANDED_CHARS = 1_000_000
MAX_YAML_DEPTH = 32
MAX_PIPELINE_STAGES = 64
MAX_STAGE_PROMPT_CHARS = 20_000
MAX_MODEL_CHARS = 200
MAX_CHECKLIST_RULES = 64
MAX_GLOBAL_INVARIANTS = 64

_SCALAR_TYPES: dict[str, Any] = {
    "str": str,
    "string": str,
    "int": int,
    "integer": int,
    "float": float,
    "number": float,
    "bool": bool,
    "boolean": bool,
    "list[str]": list[str],
    "list[int]": list[int],
    "list[float]": list[float],
    "dict": dict[str, Any],
}


def _to_camel(raw: str) -> str:
    return "".join(part.capitalize() for part in raw.replace("-", "_").split("_") if part) or "Model"


def build_inline_model(model_name: str, spec: Mapping[str, Any]) -> type[BaseModel]:
    """Build a strict Pydantic v2 BaseModel dynamically from a concise YAML field mapping.

    Supported field syntaxes:
      - Scalar shorthand: `title: str`, `duration_sec: float`, `tags: list[str]`
      - Nested list of objects (enables `item_field` surgical rework without writing Python!):
        ```yaml
        shots:
          type: list
          item:
            shot_number: int
            visual: str
        ```
      - Nested object:
        ```yaml
        meta:
          type: object
          fields:
            author: str
        ```
    """
    fields: dict[str, Any] = {}
    for field_name, field_def in spec.items():
        if isinstance(field_def, str):
            key = field_def.strip().lower()
            if key not in _SCALAR_TYPES:
                raise ValueError(
                    f"Unsupported inline schema type '{field_def}' for field '{field_name}'. "
                    f"Supported: {sorted(_SCALAR_TYPES.keys())}"
                )
            fields[field_name] = (_SCALAR_TYPES[key], ...)
        elif isinstance(field_def, Mapping):
            kind = str(field_def.get("type", "object")).strip().lower()
            if kind == "list":
                item_def = field_def.get("item")
                if isinstance(item_def, str):
                    item_type = _SCALAR_TYPES.get(item_def.strip().lower())
                    if item_type is None:
                        raise ValueError(f"Unsupported list item type '{item_def}' for '{field_name}'.")
                    fields[field_name] = (list[item_type], ...)  # type: ignore[valid-type]
                elif isinstance(item_def, Mapping):
                    sub_cls = build_inline_model(f"{model_name}{_to_camel(field_name)}Item", item_def)
                    fields[field_name] = (list[sub_cls], ...)  # type: ignore[valid-type]
                else:
                    raise ValueError(
                        f"Inline list field '{field_name}' must specify 'item' as a type name or field mapping."
                    )
            elif kind == "object":
                nested = field_def.get("fields") or {
                    k: v for k, v in field_def.items() if k != "type"
                }
                if not isinstance(nested, Mapping) or not nested:
                    raise ValueError(f"Inline object field '{field_name}' must define nested fields.")
                sub_cls = build_inline_model(f"{model_name}{_to_camel(field_name)}", nested)
                fields[field_name] = (sub_cls, ...)
            else:
                raise ValueError(f"Unsupported inline field kind '{kind}' for '{field_name}'.")
        else:
            raise ValueError(f"Invalid inline schema definition for field '{field_name}'.")

    return create_model(model_name, **fields)


def _check_expanded_budget(data: Any) -> None:
    """Reject YAML whose anchor/alias expansion blows past node/char/depth caps.

    ``yaml.safe_load`` resolves aliases to shared objects, so a small document
    can expand to an arbitrarily large structure when walked naively (billion
    laughs). This walk counts nodes with multiplicity but aborts as soon as a
    cap is exceeded, so the check itself stays bounded.
    """
    nodes = 0
    chars = 0
    stack: list[tuple[Any, int]] = [(data, 0)]
    while stack:
        node, depth = stack.pop()
        if depth > MAX_YAML_DEPTH:
            raise ValueError(f"Pipeline YAML nesting exceeds {MAX_YAML_DEPTH} levels.")
        nodes += 1
        if nodes > MAX_YAML_EXPANDED_NODES:
            raise ValueError(
                f"Pipeline YAML expands beyond {MAX_YAML_EXPANDED_NODES} nodes "
                "(anchor/alias expansion limit)."
            )
        if isinstance(node, str):
            chars += len(node)
            if chars > MAX_YAML_EXPANDED_CHARS:
                raise ValueError(
                    f"Pipeline YAML expands beyond {MAX_YAML_EXPANDED_CHARS} characters "
                    "(anchor/alias expansion limit)."
                )
        elif isinstance(node, Mapping):
            for key, value in node.items():
                stack.append((key, depth + 1))
                stack.append((value, depth + 1))
        elif isinstance(node, (list, tuple)):
            stack.extend((item, depth + 1) for item in node)


def _validated_model(raw: Any, *, where: str) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_MODEL_CHARS:
        raise ValueError(
            f"{where} 'model' must be a non-empty string of at most {MAX_MODEL_CHARS} characters."
        )
    return raw


def load_pipeline_yaml(
    source: str | Path,
    *,
    schemas: Mapping[str, type[BaseModel]] | None = None,
) -> Pipeline:
    """Load a ThinkShift Pipeline from a YAML file path or raw YAML string.

    Each stage's `output_schema` may be either:
    - a string name resolved against `schemas` (or top-level `schemas:` block in YAML), or
    - an inline YAML field mapping (zero Python boilerplate required).

    A ``Path`` (or a single-line string naming an existing file) is read from
    disk — that is for local library/CLI use where the caller already controls
    the filesystem. Untrusted callers such as the MCP server must pass inline
    YAML text and never forward a caller-supplied path here. Size, expansion,
    stage-count, and field-length caps apply to every source.
    """
    if isinstance(source, Path):
        if source.stat().st_size > MAX_YAML_BYTES:
            raise ValueError(f"Pipeline YAML file exceeds {MAX_YAML_BYTES} bytes.")
        raw_text = source.read_text(encoding="utf-8")
    elif "\n" not in source and Path(source).exists():
        path = Path(source)
        if path.stat().st_size > MAX_YAML_BYTES:
            raise ValueError(f"Pipeline YAML file exceeds {MAX_YAML_BYTES} bytes.")
        raw_text = path.read_text(encoding="utf-8")
    else:
        raw_text = source
    if len(raw_text.encode("utf-8")) > MAX_YAML_BYTES:
        raise ValueError(f"Pipeline YAML exceeds {MAX_YAML_BYTES} bytes.")
    data = yaml.safe_load(raw_text)
    if not isinstance(data, dict):
        raise ValueError("Pipeline YAML root must be a mapping.")
    _check_expanded_budget(data)

    name = str(data.get("name") or "untitled-pipeline")
    registry: dict[str, type[BaseModel]] = dict(schemas or {})

    # Optional top-level YAML `schemas:` definitions
    yaml_schemas = data.get("schemas")
    if isinstance(yaml_schemas, Mapping):
        for s_name, s_spec in yaml_schemas.items():
            if not isinstance(s_spec, Mapping):
                raise ValueError(f"Top-level schema '{s_name}' must be a field mapping.")
            registry[str(s_name)] = build_inline_model(str(s_name), s_spec)

    raw_stages: Any = data.get("stages") or []
    if not isinstance(raw_stages, list) or not raw_stages:
        raise ValueError("Pipeline YAML must define at least one entry under 'stages'.")
    if len(raw_stages) > MAX_PIPELINE_STAGES:
        raise ValueError(
            f"Pipeline YAML defines {len(raw_stages)} stages; limit is {MAX_PIPELINE_STAGES}."
        )

    stages: list[StageSpec] = []
    for item in raw_stages:
        if not isinstance(item, Mapping):
            raise ValueError("Each pipeline stage must be a mapping.")
        stage_id = str(item.get("id") or "")
        if not stage_id or len(stage_id) > 128:
            raise ValueError("Each pipeline stage needs an 'id' of at most 128 characters.")
        prompt = item.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"Stage '{stage_id}' needs a non-empty string 'prompt'.")
        if len(prompt) > MAX_STAGE_PROMPT_CHARS:
            raise ValueError(
                f"Stage '{stage_id}' prompt exceeds {MAX_STAGE_PROMPT_CHARS} characters."
            )
        depends_raw = item.get("depends_on") or []
        if not isinstance(depends_raw, list) or len(depends_raw) > MAX_PIPELINE_STAGES:
            raise ValueError(f"Stage '{stage_id}' has an invalid 'depends_on' list.")
        raw_schema = item.get("output_schema")
        if isinstance(raw_schema, Mapping):
            output_cls = build_inline_model(f"{_to_camel(stage_id)}Output", raw_schema)
        elif isinstance(raw_schema, str) and raw_schema in registry:
            output_cls = registry[raw_schema]
        else:
            raise ValueError(
                f"Stage '{stage_id}' references unknown output_schema '{raw_schema}'. "
                f"Define it inline in YAML or register it in schemas: {sorted(registry.keys())}"
            )

        escalate_raw = item.get("escalate_to")
        if escalate_raw is not None and (
            not isinstance(escalate_raw, list) or len(escalate_raw) > len(Effort)
        ):
            raise ValueError(f"Stage '{stage_id}' has an invalid 'escalate_to' list.")
        escalate_tiers = (
            [Effort(str(t).lower()) for t in escalate_raw]
            if escalate_raw is not None
            else [Effort.HIGH, Effort.MAX]
        )
        stages.append(
            StageSpec(
                id=stage_id,
                role=str(item.get("role") or stage_id),
                prompt=prompt,
                output_schema=output_cls,
                effort=Effort(str(item.get("effort", "medium")).lower()),
                mode=str(item.get("mode", "balanced")).lower(),  # type: ignore[arg-type]
                model=_validated_model(item.get("model"), where=f"Stage '{stage_id}'"),
                depends_on=[str(d) for d in depends_raw],
                item_field=item.get("item_field"),
                escalate_to=escalate_tiers,
                context_window=int(item.get("context_window", 1)),
            )
        )

    review_spec: ReviewSpec | None = None
    raw_review = data.get("review")
    if isinstance(raw_review, dict):
        raw_checklist = raw_review.get("checklist") or []
        if not isinstance(raw_checklist, list) or len(raw_checklist) > MAX_CHECKLIST_RULES:
            raise ValueError(
                f"Review checklist must be a list of at most {MAX_CHECKLIST_RULES} rules."
            )
        checklist = []
        for rule in raw_checklist:
            if not isinstance(rule, Mapping):
                raise ValueError("Each review checklist rule must be a mapping.")
            description = str(rule.get("description") or "")
            if len(description) > MAX_STAGE_PROMPT_CHARS:
                raise ValueError("Review checklist description is too long.")
            checklist.append(
                ChecklistRule(
                    id=str(rule.get("id") or ""),
                    description=description,
                    required=bool(rule.get("required", True)),
                )
            )
        extra_ctx = raw_review.get("extra_context_stages")
        if extra_ctx is not None and (
            not isinstance(extra_ctx, list) or len(extra_ctx) > MAX_PIPELINE_STAGES
        ):
            raise ValueError("Review 'extra_context_stages' must be a bounded list.")
        review_spec = ReviewSpec(
            id=str(raw_review.get("id") or "lead_review"),
            role=str(raw_review.get("role") or "Lead Reviewer"),
            target_stage=raw_review.get("target_stage"),
            effort=Effort(str(raw_review.get("effort", "high")).lower()),
            model=_validated_model(raw_review.get("model"), where="Review"),
            isolate_context=bool(raw_review.get("isolate_context", True)),
            checklist=checklist,
            max_reworks=int(raw_review.get("max_reworks", 2)),
            min_score=float(raw_review.get("min_score", 8.0)),
            extra_context_stages=[str(s) for s in extra_ctx] if extra_ctx is not None else None,
        )

    raw_invariants = data.get("global_invariants") or []
    if not isinstance(raw_invariants, list) or len(raw_invariants) > MAX_GLOBAL_INVARIANTS:
        raise ValueError(
            f"'global_invariants' must be a list of at most {MAX_GLOBAL_INVARIANTS} strings."
        )
    global_invariants = [str(inv) for inv in raw_invariants]

    return Pipeline(
        name=name,
        stages=stages,
        review=review_spec,
        global_invariants=global_invariants,
    )
