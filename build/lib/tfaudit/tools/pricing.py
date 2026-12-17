"""Narzędzie: miesięczny koszt zasobów na podstawie planu Terraform.

Kwotę liczy KOD z cennika AWS (src/tfaudit/data/prices_eu-central-1.json), model jej nie zgaduje.
Wspierane typy: aws_instance (+ dysk root), aws_ebs_volume, aws_db_instance (PostgreSQL).
Pozostałe zasoby są pomijane i wymienione w polu "not_priced", żeby było widać, czego nie liczymy.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from ..schemas import ResourceCost

PRICES_FILE = Path(__file__).resolve().parents[1] / "data" / "prices_eu-central-1.json"


@cache
def prices() -> dict:
    return json.loads(PRICES_FILE.read_text(encoding="utf-8"))


def _hours() -> int:
    return prices()["_hours_per_month"]


def _ebs(vol_type: str, size_gb: float, iops: float | None) -> tuple[float, str]:
    p = prices()
    gb = p["ebs_gb_month"][vol_type] * size_gb
    basis = f"{vol_type} {size_gb:g} GB x {p['ebs_gb_month'][vol_type]} USD"
    extra = 0.0
    if vol_type in ("io1", "io2") and iops:
        extra = p["ebs_iops_month"][vol_type] * iops
        basis += f" + {iops:g} IOPS x {p['ebs_iops_month'][vol_type]} USD"
    elif vol_type == "gp3" and iops and iops > p["ebs_gp3_free_iops"]:
        paid = iops - p["ebs_gp3_free_iops"]
        extra = p["ebs_iops_month"]["gp3"] * paid
        basis += f" + {paid:g} płatnych IOPS"
    return gb + extra, basis


def monthly_cost(address: str, rtype: str, v: dict) -> ResourceCost | None:
    p, h = prices(), _hours()
    if rtype == "aws_instance":
        it = v.get("instance_type")
        if it not in p["ec2_hourly"]:
            return None
        total = p["ec2_hourly"][it] * h
        basis = f"{it} {p['ec2_hourly'][it]} USD/h x {h} h"
        for rbd in v.get("root_block_device") or []:
            vt, size = rbd.get("volume_type") or "gp3", rbd.get("volume_size") or 8
            if vt in p["ebs_gb_month"]:
                cost, b = _ebs(vt, size, rbd.get("iops"))
                total += cost
                basis += f"; root: {b}"
        return ResourceCost(address=address, type=rtype, usd_per_month=round(total, 2), basis=basis)

    if rtype == "aws_ebs_volume":
        vt = v.get("type") or "gp3"
        if vt not in p["ebs_gb_month"]:
            return None
        cost, basis = _ebs(vt, v.get("size") or 0, v.get("iops"))
        return ResourceCost(address=address, type=rtype, usd_per_month=round(cost, 2), basis=basis)

    if rtype == "aws_db_instance":
        if (v.get("engine") or "") != "postgres":
            return None
        az = "multi_az" if v.get("multi_az") else "single_az"
        ic = v.get("instance_class")
        hourly = p["rds_postgres_hourly"][az].get(ic)
        if hourly is None:
            return None
        st = v.get("storage_type") or "gp2"
        st_price = p["rds_storage_gb_month"].get(st, p["rds_storage_gb_month"]["gp2"])
        storage = (v.get("allocated_storage") or 0) * st_price * (2 if az == "multi_az" else 1)
        total = hourly * h + storage
        basis = f"{ic} {az} {hourly} USD/h x {h} h + {v.get('allocated_storage')} GB {st}"
        return ResourceCost(address=address, type=rtype, usd_per_month=round(total, 2), basis=basis)
    return None


def _walk(module: dict):
    yield from module.get("resources", [])
    for child in module.get("child_modules", []):
        yield from _walk(child)


def costs_from_plan(plan: dict) -> dict:
    """Koszty zasobów w stanie PO planie (planned_values)."""
    items, not_priced = [], []
    for r in _walk(plan.get("planned_values", {}).get("root_module", {})):
        if r.get("mode") != "managed":
            continue
        c = monthly_cost(r["address"], r["type"], r.get("values") or {})
        if c:
            items.append(c)
        else:
            not_priced.append(r["address"])
    items.sort(key=lambda c: -c.usd_per_month)
    return {
        "currency": "USD",
        "region": "eu-central-1",
        "prices_date": prices()["_generated"],
        "total_usd_per_month": round(sum(c.usd_per_month for c in items), 2),
        "resources": [c.model_dump() for c in items],
        "not_priced": not_priced,
    }


def cheaper_alternatives(instance_type: str, n: int = 3) -> list[dict]:
    """Pomocnicze: tańsze typy EC2 z tej samej rodziny, żeby model nie wymyślał nazw typów."""
    p = prices()["ec2_hourly"]
    if instance_type not in p:
        return []
    family = instance_type.split(".")[0]
    same = sorted(((t, c) for t, c in p.items() if t.startswith(family + ".") and c < p[instance_type]),
                  key=lambda x: -x[1])
    return [{"instance_type": t, "usd_per_month": round(c * _hours(), 2)} for t, c in same[:n]]


def estimate_costs(tf_dir: Path) -> dict:
    from .terraform import load_last_plan

    plan = load_last_plan(tf_dir)
    if plan is None:
        return {"ok": False, "error": "brak planu: najpierw uruchom terraform_plan"}
    return {"ok": True, **costs_from_plan(plan)}


COST_TOOL = {
    "name": "estimate_costs",
    "description": (
        "Liczy miesięczny koszt (USD, eu-central-1, On-Demand) zasobów z OSTATNIEGO terraform_plan, "
        "według cennika AWS. Uruchom po planie przed poprawką i po niej, żeby podać oszczędność. "
        "Nigdy nie podawaj kwot, których nie zwróciło to narzędzie."
    ),
    "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    "strict": True,
}

ALTERNATIVES_TOOL = {
    "name": "cheaper_instance_types",
    "description": (
        "Zwraca do 3 tańszych typów instancji EC2 z tej samej rodziny wraz z kosztem miesięcznym. "
        "Użyj, zanim zaproponujesz zmniejszenie instancji, żeby wybrać istniejący typ."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"instance_type": {"type": "string", "description": "np. m5.4xlarge"}},
        "required": ["instance_type"],
        "additionalProperties": False,
    },
    "strict": True,
}
