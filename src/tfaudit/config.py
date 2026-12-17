"""Konfiguracja z .env i cennik modeli."""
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
    effort: str = os.getenv("TFAUDIT_EFFORT", "medium")
    max_findings: int = int(os.getenv("TFAUDIT_MAX_FINDINGS", "6"))
    # terraform plan potrzebuje poświadczeń AWS. Bez nich weryfikacja to validate + ponowny skan.
    use_plan: bool = os.getenv(
        "TFAUDIT_PLAN", "1" if (os.getenv("AWS_PROFILE") or os.getenv("AWS_ACCESS_KEY_ID")) else "0"
    ) == "1"


# USD za 1 mln tokenów (wejście, wyjście). Źródło: cennik Anthropic, grudzień 2026.
MODEL_PRICES: dict[str, tuple[float, float]] = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    p_in, p_out = MODEL_PRICES.get(model, MODEL_PRICES["claude-opus-5-5"])
    return input_tokens / 1e6 * p_in + output_tokens / 1e6 * p_out


settings = Settings()
