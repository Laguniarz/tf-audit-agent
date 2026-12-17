"""Ręczne sprawdzenie narzędzi z etapu 1, bez modelu i bez kosztów API.

Uruchom: python -m tfaudit.check ../demo-infra          (skan + validate)
         python -m tfaudit.check ../demo-infra --plan   (+ plan i koszty, wymaga AWS_PROFILE)
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .tools import execute
from .workspace import Workspace


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("tf_dir", type=Path)
    ap.add_argument("--plan", action="store_true", help="uruchom też terraform plan i koszty")
    args = ap.parse_args()

    ws = Workspace(args.tf_dir)
    print(f"Kopia robocza: {ws.path}\n")
    steps = [("list_files", {}), ("scan_security", {"only_resources": [], "min_severity": "high"}),
             ("terraform_validate", {})]
    if args.plan:
        steps += [("terraform_plan", {}), ("estimate_costs", {}),
                  ("cheaper_instance_types", {"instance_type": "m5.4xlarge"})]
    for name, tool_args in steps:
        out, is_error = execute(ws, name, tool_args)
        print(f"=== {name} {'(BŁĄD)' if is_error else ''}")
        try:
            print(json.dumps(json.loads(out), ensure_ascii=False, indent=2)[:3000])
        except json.JSONDecodeError:
            print(out[:3000])
        print()


if __name__ == "__main__":
    main()
