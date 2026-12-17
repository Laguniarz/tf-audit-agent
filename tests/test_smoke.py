"""Testy boilerplate'u. Testy rdzenia dopisujesz Ty w kolejnych etapach."""
from pathlib import Path

from tfaudit import cli
from tfaudit.shell import run


def test_cli_help_runs():
    assert cli.main([]) == 0


def test_shell_hides_secrets(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_test")
    res = run(["env"], cwd=tmp_path)
    assert "sk-ant-test" not in res.stdout
    assert "ghp_test" not in res.stdout


def test_shell_missing_program(tmp_path: Path):
    res = run(["nie-ma-takiego-programu"], cwd=tmp_path)
    assert not res.ok
