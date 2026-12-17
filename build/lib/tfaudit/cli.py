"""CLI. Boilerplate: parsowanie argumentów, logika w agent.py."""
from __future__ import annotations

import argparse
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="tfaudit",
        description="Audyt Terraforma: bezpieczeństwo i koszty, poprawki jako szkic PR.",
    )
    p.add_argument("tf_dir", nargs="?", type=Path, help="katalog z plikami .tf")
    p.add_argument("--model", help="nadpisuje TFAUDIT_MODEL")
    p.add_argument("--demo", action="store_true", help="bez klucza API: zapisany scenariusz modelu")
    p.add_argument("--open-pr", action="store_true", help="otwórz szkic PR (od etapu 3)")
    p.add_argument("--report", type=Path, help="zapisz raport HTML (od etapu 5)")
    args = p.parse_args(argv)

    if args.tf_dir is None:
        p.print_help()
        return 0

    from .agent import run_audit

    run_audit(args.tf_dir.resolve(), model=args.model, demo=args.demo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
