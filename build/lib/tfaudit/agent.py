"""Pętla agenta z autokorektą. RDZEŃ, najważniejszy plik projektu.

Szkic przepływu (rozpisz go najpierw na kartce):
  1. scan -> lista problemów
  2. model grupuje i wybiera top N wg ryzyka i kosztu (Finding)
  3. dla każdego: model proponuje zmianę pliku -> validate -> plan -> scan(only_resources)
     -> jeśli błąd: wynik wraca do modelu jako tool_result z is_error=True -> nowa próba
     -> limit settings.max_fix_attempts, potem status "escalated"
  4. rules.needs_human na końcu, niezależnie od tego, co twierdzi model
  5. AuditReport -> runs/<timestamp>.json (ślad każdego kroku, jak w LogTriage)

Pytania, na które musisz sobie odpowiedzieć (padną na rozmowie):
- Jak model edytuje plik? Cały plik od nowa czy narzędzie "zamień fragment" (str_replace)?
- Jedna długa rozmowa na wszystkie problemy czy osobna na każdy? (koszt kontekstu vs spójność)
- Skąd wiesz, że pętla się skończy?
"""
from __future__ import annotations

from pathlib import Path


def run_audit(tf_dir: Path, model: str | None = None, demo: bool = False):
    """TODO."""
    raise NotImplementedError
