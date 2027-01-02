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


def test_uninstall_all_hosts_dry_run_and_parent_preservation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert main(["install", "--all"]) == 0
    capsys.readouterr()
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    parents = {spec.destination(tmp_path).parent for spec in HOST_SPECS}
    assert main(["install", "--uninstall", "--dry-run"]) == 0
    report = capsys.readouterr().out
    assert "Would remove" in report and "plugin.json" in report.replace("\n", "")
    assert {p: p.read_bytes() for p in before} == before
    assert main(["install", "--uninstall"]) == 0
    assert all(not spec.destination(tmp_path).exists() for spec in HOST_SPECS)
    assert all(parent.is_dir() for parent in parents)
    assert main(["install", "--uninstall"]) == 0


def test_uninstall_preflight_customization_force_and_unmanaged_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert main(["install", "--host", "codex,claude"]) == 0
    codex = HOST_BY_KEY["codex"].destination(tmp_path)
    claude = HOST_BY_KEY["claude"].destination(tmp_path)
    (claude / "SKILL.md").write_text("my modified skill", encoding="utf-8")
    (claude / "user-notes.txt").write_text("keep me", encoding="utf-8")
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    assert main(["install", "--host", "codex,claude", "--uninstall"]) == 1
    assert "Local file differs" in capsys.readouterr().out
    assert {p: p.read_bytes() for p in before} == before
    assert main(["install", "--host", "claude", "--uninstall", "--force"]) == 0
    assert not (claude / "SKILL.md").exists()
    assert (claude / "user-notes.txt").read_text() == "keep me"
    assert (codex / "SKILL.md").is_file()


def test_uninstall_refuses_linked_paths_even_with_force(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert main(["install", "--host", "claude"]) == 0
    dest = HOST_BY_KEY["claude"].destination(tmp_path)
    external = tmp_path / "outside"
    external.mkdir()
    target = external / "dispatch.py"
    target.write_text("not ours", encoding="utf-8")
    (dest / "scripts" / "dispatch.py").unlink()
    (dest / "scripts").rmdir()
    (dest / "scripts").symlink_to(external, target_is_directory=True)
    assert main(["install", "--host", "claude", "--uninstall", "--force"]) == 1
    assert target.read_text() == "not ours"
    assert (dest / "scripts").is_symlink()
    assert (dest / "SKILL.md").is_file()


def test_uninstall_workspace_fallback_and_antigravity_config_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.chdir(workspace)
    assert main(["install"]) == 0
    dest = workspace / ".agents" / "skills" / "thinkshift"
    assert main(["install", "--uninstall"]) == 0
    assert (dest / "SKILL.md").is_file()  # Never remove a checkout/workspace implicitly.
    assert main(["install", "--uninstall", "--host", "codex", "--target-dir", str(dest)]) == 0
    assert dest.is_dir()  # Explicit custom target root remains.
    assert not (dest / "SKILL.md").exists()
    assert main(["install", "--host", "antigravity"]) == 0
    dest = HOST_BY_KEY["antigravity"].destination(home)
    cfg = dest / "mcp_config.json"
    cfg.write_text('{"mcpServers":{"other":{}}}', encoding="utf-8")
    assert main(["install", "--host", "antigravity", "--uninstall"]) == 0
    assert cfg.read_text() == '{"mcpServers":{"other":{}}}'
    assert not (dest / "plugin.json").exists()
