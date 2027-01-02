"""Tests for zero-arg auto-detecting `thinkshift install` and 12-host registry."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from thinkshift.cli import main
from thinkshift.hosts import HOST_BY_KEY, HOST_KEYS, HOST_SPECS, detect_installed_hosts


def test_host_registry_covers_twelve_agents() -> None:
    assert len(HOST_SPECS) >= 12
    assert len(set(HOST_KEYS)) == len(HOST_SPECS)
    for expected in (
        "codex",
        "claude",
        "cursor",
        "antigravity",
        "gemini-cli",
        "opencode",
        "copilot",
        "windsurf",
        "kiro",
        "trae",
        "qwen-code",
        "kimi-code",
    ):
        assert expected in HOST_BY_KEY


def test_install_auto_detects_present_hosts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    (tmp_path / ".codex").mkdir()
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".config" / "opencode").mkdir(parents=True)
    (tmp_path / ".gemini" / "antigravity").mkdir(parents=True)

    detected_keys = {spec.key for spec in detect_installed_hosts(tmp_path)}
    assert {"codex", "claude", "opencode", "antigravity", "gemini-cli"} <= detected_keys

    # Dry-run writes nothing
    assert main(["install", "--dry-run"]) == 0
    assert not (tmp_path / ".agents" / "skills" / "thinkshift" / "SKILL.md").exists()

    # Auto-install populates every detected host cleanly and idempotently
    assert main(["install"]) == 0
    assert main(["install"]) == 0
    assert (tmp_path / ".agents" / "skills" / "thinkshift" / "SKILL.md").is_file()
    assert (tmp_path / ".agents" / "skills" / "thinkshift" / "agents" / "openai.yaml").is_file()
    assert (tmp_path / ".claude" / "skills" / "thinkshift" / "SKILL.md").is_file()
    assert (tmp_path / ".config" / "opencode" / "skills" / "thinkshift" / "SKILL.md").is_file()
    assert (tmp_path / ".gemini" / "config" / "plugins" / "thinkshift" / "plugin.json").is_file()
    assert not (
        tmp_path / ".gemini" / "config" / "plugins" / "thinkshift" / "mcp_config.json"
    ).exists()
    # Uninstalled host stays untouched
    assert not (tmp_path / ".cursor").exists()


def test_install_falls_back_to_workspace_when_no_host_detected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty_home = tmp_path / "home"
    empty_home.mkdir()
    workspace = tmp_path / "project"
    workspace.mkdir()
    monkeypatch.setattr(Path, "home", lambda: empty_home)
    monkeypatch.chdir(workspace)

    assert main(["install"]) == 0
    assert (workspace / ".agents" / "skills" / "thinkshift" / "SKILL.md").is_file()


def test_install_explicit_hosts_and_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert main(["install", "--list"]) == 0
    assert main(["install", "--host", "windsurf,kiro", "--host", "trae"]) == 0
    assert (tmp_path / ".codeium" / "windsurf" / "skills" / "thinkshift" / "SKILL.md").is_file()
    assert (tmp_path / ".kiro" / "skills" / "thinkshift" / "SKILL.md").is_file()
    assert (tmp_path / ".trae" / "skills" / "thinkshift" / "SKILL.md").is_file()

    # Unknown host exits non-zero
    assert main(["install", "--host", "not-a-real-host"]) == 1


@pytest.mark.parametrize("agent", ["gemini-cli", "opencode", "copilot", "windsurf", "qwen-code", "kimi-code"])
def test_setup_supports_expanded_hosts(
    agent: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert main(["setup", agent, "--install"]) == 0
    dest = HOST_BY_KEY[agent].destination(tmp_path)
    assert (dest / "SKILL.md").is_file()


def test_install_list_json_is_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    home = tmp_path / "home ü [brackets]"
    home.mkdir()
    (home / ".codex").mkdir()
    (home / ".gemini" / "antigravity").mkdir(parents=True)
    monkeypatch.setattr(Path, "home", lambda: home)
    before = sorted(home.rglob("*"))

    assert main(["install", "--list", "--json"]) == 0
    captured = capsys.readouterr()
    assert captured.err == ""
    assert "\x1b" not in captured.out
    hosts = json.loads(captured.out)
    detected = {"codex", "antigravity", "gemini-cli"}
    assert hosts == [
        {
            "key": spec.key,
            "display_name": spec.display_name,
            "detected": spec.key in detected,
            "destination": str(home.joinpath(*spec.skill_relpath)),
            "kind": spec.kind,
            "invoke_hint": spec.invoke_hint,
        }
        for spec in HOST_SPECS
    ]
    assert sorted(home.rglob("*")) == before

    assert main(["install", "--list"]) == 0
    legacy = capsys.readouterr()
    assert "Supported Host Agents" in legacy.out
    assert legacy.err == ""


def test_install_json_requires_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    with pytest.raises(SystemExit) as exc:
        main(["install", "--host", "codex", "--json"])
    assert exc.value.code == 2
    assert "install --json requires --list" in capsys.readouterr().err
    assert not list(tmp_path.iterdir())
