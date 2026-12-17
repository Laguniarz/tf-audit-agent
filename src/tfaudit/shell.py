"""Uruchamianie poleceń (terraform, checkov) w podprocesie. Boilerplate wspólny dla narzędzi."""
from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import settings

# Zmienne, których podproces NIE dostaje. Terraform i checkov nie potrzebują klucza do Claude
# ani tokenu GitHub, więc nie ma powodu, żeby je widziały.
_SECRET_ENV = {"ANTHROPIC_API_KEY", "GITHUB_TOKEN"}


@dataclass
class CmdResult:
    cmd: list[str]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def run(cmd: list[str], cwd: Path, timeout: int | None = None) -> CmdResult:
    env = {k: v for k, v in os.environ.items() if k not in _SECRET_ENV}
    env.setdefault("CHECKPOINT_DISABLE", "1")
    # wspólny cache providerów: każda kopia robocza robi terraform init, a provider AWS ma ~700 MB
    cache = Path(env.get("TF_PLUGIN_CACHE_DIR") or Path.home() / ".terraform.d" / "plugin-cache")
    cache.mkdir(parents=True, exist_ok=True)
    env["TF_PLUGIN_CACHE_DIR"] = str(cache)
    env["TF_IN_AUTOMATION"] = "1"
    try:
        p = subprocess.run(
            cmd, check=False, cwd=cwd, env=env, capture_output=True, text=True,
            timeout=timeout or settings.command_timeout_s,
        )
        return CmdResult(cmd, p.returncode, p.stdout, p.stderr)
    except subprocess.TimeoutExpired:
        return CmdResult(cmd, -1, "", f"timeout po {timeout or settings.command_timeout_s}s")
    except FileNotFoundError:
        return CmdResult(cmd, -1, "", f"nie znaleziono programu: {cmd[0]}")
