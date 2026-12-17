"""Narzędzia: terraform validate i plan.

Bezpieczeństwo:
- W kodzie NIE MA funkcji apply ani destroy. Model nie może o nie poprosić, bo takiego narzędzia nie zna.
- plan idzie z profilem AWS tylko do odczytu, więc nawet obejście kodu nie zmieni infrastruktury.
- Wszystko dzieje się w kopii roboczej (Workspace), nie w oryginalnym repo.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..shell import run

PLAN_FILE = ".tfaudit/tfplan"
PLAN_JSON = ".tfaudit/plan.json"


def _init(tf_dir: Path) -> dict | None:
    if (tf_dir / ".terraform").exists():
        return None
    res = run(["terraform", "init", "-input=false", "-backend=false", "-no-color"], cwd=tf_dir)
    if not res.ok:
        return {"ok": False, "stage": "init", "error": res.stderr[-2000:]}
    return None


def validate(tf_dir: Path) -> dict:
    if err := _init(tf_dir):
        return err
    res = run(["terraform", "validate", "-json", "-no-color"], cwd=tf_dir)
    out = json.loads(res.stdout or "{}")
    errors = [
        {
            "summary": d.get("summary"),
            "detail": (d.get("detail") or "")[:500],
            "file": (d.get("range") or {}).get("filename"),
            "line": ((d.get("range") or {}).get("start") or {}).get("line"),
        }
        for d in out.get("diagnostics", []) if d.get("severity") == "error"
    ]
    return {"ok": bool(out.get("valid")), "errors": errors}


def fmt(tf_dir: Path) -> bool:
    """terraform fmt: wyrównuje formatowanie po edycji modelu. Błąd składni zgłosi potem validate."""
    return run(["terraform", "fmt", "-no-color", "-list=false"], cwd=tf_dir).ok


def summarize_plan(plan: dict) -> dict:
    """Z `terraform show -json` robi krótkie podsumowanie dla modelu i reguł."""
    counts: Counter[str] = Counter()
    changes = []
    for rc in plan.get("resource_changes", []):
        actions = rc["change"]["actions"]
        if actions == ["no-op"] or actions == ["read"]:
            continue
        kind = "replace" if set(actions) == {"delete", "create"} else actions[0]
        counts[kind] += 1
        changes.append({"address": rc["address"], "action": kind})
    return {
        "summary": f"{counts['create']} to add, {counts['update']} to change, "
                   f"{counts['delete']} to destroy, {counts['replace']} to replace",
        "changes": changes,
        "destructive": [c["address"] for c in changes if c["action"] in ("delete", "replace")],
    }


def plan(tf_dir: Path) -> dict:
    if err := _init(tf_dir):
        return err
    res = run(["terraform", "plan", "-input=false", "-lock=false", "-refresh=true",
               "-no-color", f"-out={PLAN_FILE}"], cwd=tf_dir)
    if not res.ok:
        return {"ok": False, "stage": "plan", "error": res.stderr[-3000:]}
    show = run(["terraform", "show", "-json", PLAN_FILE], cwd=tf_dir)
    if not show.ok:
        return {"ok": False, "stage": "show", "error": show.stderr[-2000:]}
    (tf_dir / PLAN_JSON).write_text(show.stdout, encoding="utf-8")
    return {"ok": True, **summarize_plan(json.loads(show.stdout))}


def load_last_plan(tf_dir: Path) -> dict | None:
    p = tf_dir / PLAN_JSON
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


VALIDATE_TOOL = {
    "name": "terraform_validate",
    "description": (
        "Sprawdza składnię i spójność plików Terraform w katalogu roboczym (terraform validate). "
        "Szybkie, nie łączy się z AWS. Uruchom po każdej zmianie pliku, przed terraform_plan. "
        "Zwraca ok oraz listę błędów z plikiem i linią."
    ),
    "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    "strict": True,
}

PLAN_TOOL = {
    "name": "terraform_plan",
    "description": (
        "Uruchamia terraform plan (tylko odczyt, nic nie zmienia w AWS) i zwraca, które zasoby "
        "zostałyby dodane, zmienione, usunięte lub zastąpione. Pole destructive wymienia zasoby "
        "do usunięcia lub zastąpienia: taka poprawka wymaga decyzji człowieka. Trwa do kilku minut."
    ),
    "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    "strict": True,
}
