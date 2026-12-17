"""Kopia robocza repo z Terraformem. Agent pracuje WYŁĄCZNIE na kopii, oryginał zostaje nietknięty."""
from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

from .config import ROOT

WORKDIR = ROOT / "workdir"
_IGNORE = shutil.ignore_patterns(".git", ".terraform", "*.tfstate*", "*.tfplan", "tfplan")


class Workspace:
    def __init__(self, source: Path, base: Path = WORKDIR):
        self.source = source.resolve()
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
        self.path = (base / f"{self.source.name}-{stamp}").resolve()
        shutil.copytree(self.source, self.path, ignore=_IGNORE)
        self.state_dir = self.path / ".tfaudit"
        self.state_dir.mkdir()

    def resolve(self, rel: str) -> Path:
        """Zamienia ścieżkę od modelu na bezpieczną ścieżkę w kopii. Blokuje wyjście poza katalog."""
        p = (self.path / rel).resolve()
        if not p.is_relative_to(self.path) or p.is_relative_to(self.state_dir):
            raise ValueError(f"ścieżka poza katalogiem roboczym: {rel}")
        return p

    def tf_files(self) -> list[str]:
        return sorted(str(p.relative_to(self.path)) for p in self.path.rglob("*.tf")
                      if ".terraform" not in p.parts)

    def read(self, rel: str) -> str:
        p = self.resolve(rel)
        if p.suffix not in (".tf", ".tfvars"):
            raise ValueError("wolno czytać tylko pliki .tf i .tfvars")
        return p.read_text(encoding="utf-8")
