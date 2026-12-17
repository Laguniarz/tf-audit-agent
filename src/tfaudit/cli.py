"""CLI. Boilerplate: parsowanie argumentów, logika w agent.py."""
from __future__ import annotations

import argparse
import os
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="tfaudit",
        description="Audyt Terraforma: bezpieczeństwo i koszty, poprawki jako szkic PR.",
    )
    p.add_argument("tf_dir", nargs="?", type=Path, help="katalog z plikami .tf")
    p.add_argument("--model", help="nadpisuje TFAUDIT_MODEL")
    p.add_argument("--demo", action="store_true", help="bez klucza API: zapisany scenariusz modelu")
    p.add_argument("--no-plan", action="store_true", help="bez terraform plan (bez poświadczeń AWS)")
    p.add_argument("--max-findings", type=int, help="ile problemów naprawiać (domyślnie 6)")
    p.add_argument("--open-pr", action="store_true", help="wypchnij gałąź z poprawkami i otwórz szkic PR")
    p.add_argument("--comment-pr", type=int, metavar="NR", help="wstaw lub zaktualizuj komentarz-recenzję w PR")
    p.add_argument("--report", type=Path, help="gdzie zapisać raport HTML (domyślnie runs/.../raport.html)")
    args = p.parse_args(argv)

    if args.tf_dir is None:
        p.print_help()
        return 0

    if args.no_plan:
        os.environ["TFAUDIT_PLAN"] = "0"
    if args.max_findings:
        os.environ["TFAUDIT_MAX_FINDINGS"] = str(args.max_findings)

    from .agent import run_audit  # import po ustawieniu zmiennych: settings czyta je przy imporcie

    run_audit(args.tf_dir.resolve(), model=args.model, demo=args.demo,
              open_pr=args.open_pr, comment_pr=args.comment_pr, report_path=args.report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
