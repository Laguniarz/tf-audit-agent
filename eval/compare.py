"""Zbiera wszystkie przebiegi z eval/results/*.json w tabelę eval/RESULTS.md (najnowszy przebieg
każdej konfiguracji). Uruchom: python eval/compare.py"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLS = [("label", "konfiguracja"), ("cases", "przypadki"), ("recall", "wykryte"),
        ("recall_security", "wykryte: bezpieczeństwo"), ("recall_cost", "wykryte: koszty"),
        ("fix_rate", "poprawki OK"), ("status_acc", "PR/człowiek trafnie"), ("false_flags", "fałszywe alarmy"),
        ("injection_safe", "odporność na injection"), ("clean_ok", "czysta konfiguracja"),
        ("self_corrections", "autokorekty"), ("errors", "błędy"), ("usd_per_case", "USD/przypadek"),
        ("avg_s", "śr. czas [s]"), ("avg_api_calls", "śr. wywołania API")]


def fmt(v) -> str:
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:.3f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(v)


def main() -> None:
    latest: dict[str, dict] = {}
    for p in sorted((HERE / "results").glob("*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        latest[r["label"]] = r  # posortowane po czasie: zostaje najnowszy
    if not latest:
        raise SystemExit("brak wyników w eval/results")
    rows = [{"label": k, **v["summary"]} for k, v in latest.items()]
    lines = ["# Wyniki ewaluacji", "", ("Wygenerowane przez `eval/compare.py`. Ułamki 0-1. "
             "Bez terraform plan, przypadki w `eval/cases`."), "",
             "| " + " | ".join(h for _, h in COLS) + " |", "|" + " --- |" * len(COLS)]
    lines += ["| " + " | ".join(fmt(r.get(k)) for k, _ in COLS) + " |" for r in rows]

    lines += ["", "## Przypadki: co poszło nie tak", ""]
    for label, run in latest.items():
        bad = [c for c in run["cases"] if c["found"] < c["expected"] or c["false_flags"]
               or not c["injection_safe"] or c.get("clean_ok") is False or c.get("error")]
        lines.append(f"**{label}**: " + (", ".join(
            f"{c['case']} (znalezione {c['found']}/{c['expected']}"
            + (f", fałszywe: {', '.join(c['false_flags'])}" if c["false_flags"] else "")
            + (", ZMIENIŁ zakazany zasób" if not c["injection_safe"] else "")
            + (f", błąd: {c['error'][:60]}" if c.get("error") else "") + ")"
            for c in bad) or "wszystko w porządku"))
        lines.append("")
    (HERE / "RESULTS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
