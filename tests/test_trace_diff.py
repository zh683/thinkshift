from __future__ import annotations

import json
from pathlib import Path

import pytest

from thinkshift.cli import main
from thinkshift.trace_diff import diff_markdown, read_trace, summarize


def test_real_cli_trace_compare(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = tmp_path / "before.json"
    after = tmp_path / "after.json"
    report = tmp_path / "report.md"
    for path in (before, after):
        assert (
            main(
                [
                    "run",
                    "--example",
                    "code-review",
                    "--task",
                    "Fictional fixture",
                    "--no-diff",
                    "--json-out",
                    str(path),
                ]
            )
            == 0
        )
    capsys.readouterr()
    trace = json.loads(after.read_text())
    trace["steps"][0]["usage"]["thought_tokens"] += 12
    trace["steps"][0]["usage"]["cost_usd"] += 0.01
    trace["steps"][-1]["verdict"]["score"] = 7
    trace["steps"][-1]["verdict"]["issues"] = [{"severity": "blocker"}]
    after.write_text(json.dumps(trace))
    assert main(["diff", str(before), str(after), "--md-out", str(report)]) == 0
    markdown = report.read_text()
    assert "simulated → simulated" in markdown
    assert "+0.010000" in markdown and "+12" in markdown
    assert "9.0 → 7.0 (-2.0)" in markdown
    assert "0 → 1 (+1)" in markdown
    assert "Synthetic fixture" not in markdown  # no artifact text or prompt excerpts
    assert summarize(read_trace(before))["patch_plan"].patched_items == 1
    original = before.read_bytes()
    assert main(["diff", str(before), str(after), "--md-out", str(before)]) == 1
    assert before.read_bytes() == original
    assert main(["diff", str(before), str(before)]) == 0
    assert "ThinkShift trace comparison" in capsys.readouterr().out


def test_missing_steps_and_validation(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    step = {
        "step_index": 1,
        "stage_id": "<bad>|name",
        "kind": "stage",
        "usage": {"cost_usd": 0, "latency_ms": 1, "thought_tokens": 0},
        "verdict": None,
        "patched_targets": [],
    }
    trace = {"pipeline_name": "one", "status": "completed", "steps": [step]}
    a.write_text(json.dumps(trace))
    b.write_text(json.dumps({**trace, "pipeline_name": "two", "simulated": False, "steps": []}))
    markdown = diff_markdown(read_trace(a), read_trace(b))
    assert "Warning: pipeline names differ" in markdown and "evidence modes differ" in markdown
    assert "&lt;bad&gt;&#124;name (removed)" in markdown
    assert "1 → —" in markdown
    trace["steps"] = [step, step]
    b.write_text(json.dumps(trace))
    assert main(["diff", str(a), str(b)]) == 1
    assert "validation error" in capsys.readouterr().err
    del step["usage"]
    b.write_text(json.dumps({**trace, "steps": [step]}))
    assert main(["diff", str(a), str(b)]) == 1
    assert "validation error" in capsys.readouterr().err
