"""Konfiguracja z .env. Boilerplate: tu nie ma logiki agenta."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Katalog roboczy: tam, skąd uruchamiasz tfaudit (w Dockerze /app). Da się nadpisać zmienną.
ROOT = Path(os.getenv("TFAUDIT_HOME", Path.cwd())).resolve()
RUNS_DIR = ROOT / "runs"


@dataclass(frozen=True)
class Settings:
    model: str = os.getenv("TFAUDIT_MODEL", "claude-opus-5-5")
    aws_profile: str | None = os.getenv("AWS_PROFILE")
    aws_region: str = os.getenv("AWS_REGION", "eu-central-1")
    github_token: str | None = os.getenv("GITHUB_TOKEN")
    max_agent_steps: int = int(os.getenv("TFAUDIT_MAX_STEPS", "15"))
    max_fix_attempts: int = int(os.getenv("TFAUDIT_MAX_FIX_ATTEMPTS", "3"))
    command_timeout_s: int = int(os.getenv("TFAUDIT_TIMEOUT", "300"))


settings = Settings()
