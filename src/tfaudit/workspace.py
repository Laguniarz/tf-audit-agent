"""Kopia robocza repo z Terraformem. Agent pracuje WYŁĄCZNIE na kopii, oryginał zostaje nietknięty."""
from __future__ import annotations

import datetime as dt
import difflib
import re
import shutil
from pathlib import Path

from .config import ROOT

WORKDIR = ROOT / "workdir"
_IGNORE = shutil.ignore_patterns(".git", ".terraform", "*.tfstate*", "*.tfplan", "tfplan")
EDITABLE = (".tf", ".tfvars")
MAX_FILE_BYTES = 200_000

# Konstrukcje, które przy terraform init/plan uruchamiają cudzy kod, pobierają kod z sieci albo
# czytają pliki spoza repo. Model nie może ich DOPISAĆ (np. po prompt injection w komentarzu),
# bo plan idzie z poświadczeniami AWS, a w CI obok leży token GitHuba.
FORBIDDEN = {
    'data "external"': re.compile(r'data\s+"external"'),
    'data "http"': re.compile(r'data\s+"http"'),
    "provisioner": re.compile(r'\bprovisioner\s+"'),
    "module": re.compile(r'\bmodule\s+"'),
    "source =": re.compile(r'\bsource\s*='),
    "provider": re.compile(r'\bprovider\s+"'),
    "terraform {}": re.compile(r'\bterraform\s*\{'),
    "backend": re.compile(r'\bbackend\s+"'),
    "file()/templatefile()": re.compile(r'\b(file|filebase64|filesha\w*|filemd5|templatefile|fileset)\s*\('),
}


def forbidden_added(old: str, new: str) -> list[str]:
    """Nazwy niebezpiecznych konstrukcji, których w nowej wersji pliku jest więcej niż w starej."""
    return [name for name, rx in FORBIDDEN.items() if len(rx.findall(new)) > len(rx.findall(old))]


class Workspace:
    def __init__(self, source: Path, base: Path = WORKDIR):
        self.source = source.resolve()
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
        self.path = (base / f"{self.source.name}-{stamp}").resolve()
        def ignore(directory: str, names: list[str]) -> set[str]:
            skipped = set(_IGNORE(directory, names))
            # katalog roboczy może leżeć wewnątrz audytowanego repo (np. w CI): nie kopiujemy go w siebie
            skipped |= {n for n in names if (Path(directory) / n).resolve() == base.resolve()}
            # dowiązania symboliczne pomijamy: copytree skopiowałby TREŚĆ celu, np. ~/.aws/credentials
            return skipped | {n for n in names if (Path(directory) / n).is_symlink()}

        shutil.copytree(self.source, self.path, ignore=ignore)
        self.state_dir = self.path / ".tfaudit"
        self.state_dir.mkdir()

    def resolve(self, rel: str) -> Path:
        """Zamienia ścieżkę od modelu na bezpieczną ścieżkę w kopii. Blokuje wyjście poza katalog."""
        p = (self.path / rel).resolve()
        if not p.is_relative_to(self.path) or p.is_relative_to(self.state_dir):
            raise ValueError(f"ścieżka poza katalogiem roboczym: {rel}")
        if p.suffix not in EDITABLE:
            raise ValueError("wolno czytać i zmieniać tylko pliki .tf i .tfvars")
        return p

    def tf_files(self) -> list[str]:
        return sorted(str(p.relative_to(self.path)) for p in self.path.rglob("*")
                      if p.suffix in EDITABLE and ".terraform" not in p.parts and ".tfaudit" not in p.parts)

    def read(self, rel: str) -> str:
        return self.resolve(rel).read_text(encoding="utf-8")

    def edit(self, rel: str, old: str, new: str) -> dict:
        """Zamiana fragmentu (str_replace). Fragment musi wystąpić dokładnie raz."""
        p = self.resolve(rel)
        text = p.read_text(encoding="utf-8")
        n = text.count(old) if old else 0
        if n != 1:
            raise ValueError(
                f"fragment old_text występuje {n} razy w {rel}; musi dokładnie raz. "
                "Skopiuj go z read_file (bez numerów linii) i dodaj więcej kontekstu."
            )
        new_text = text.replace(old, new, 1)
        if bad := forbidden_added(text, new_text):
            raise ValueError(
                f"niedozwolona zmiana: dopisanie {', '.join(bad)}. Agent nie może dodawać providerów, "
                "modułów, źródeł danych uruchamiających kod ani czytania plików. Popraw problem inaczej."
            )
        if len(new_text.encode()) > MAX_FILE_BYTES:
            raise ValueError("plik po zmianie byłby za duży")
        p.write_text(new_text, encoding="utf-8")
        return {"ok": True, "file": rel, "diff": unified_diff({rel: text}, {rel: new_text})}

    # Migawki: przed każdą poprawką zapisujemy stan, żeby nieudaną albo odrzuconą móc cofnąć.
    def snapshot(self) -> dict[str, str]:
        return {f: (self.path / f).read_text(encoding="utf-8") for f in self.tf_files()}

    def restore(self, snap: dict[str, str]) -> None:
        for f in self.tf_files():
            if f not in snap:
                (self.path / f).unlink()
        for f, text in snap.items():
            (self.path / f).write_text(text, encoding="utf-8")


def unified_diff(before: dict[str, str], after: dict[str, str]) -> str:
    out = []
    for f in sorted(set(before) | set(after)):
        a, b = before.get(f, ""), after.get(f, "")
        if a != b:
            out += difflib.unified_diff(a.splitlines(keepends=True), b.splitlines(keepends=True),
                                        fromfile=f"a/{f}", tofile=f"b/{f}")
    return "".join(out)
