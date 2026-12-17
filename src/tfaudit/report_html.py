"""Raport HTML dla nietechnicznego szefa: jeden plik, bez zewnętrznych zasobów, do wysłania mailem.

Cała treść pochodzi z raportu (część od modelu), więc KAŻDY tekst jest escapowany (html.escape).
Model nie generuje HTML-a.
"""
from __future__ import annotations

import datetime as dt
from html import escape
from pathlib import Path

from .pr_body import STATUS_PL, _money, _saving, headline
from .schemas import AuditReport

SEV = {"critical": ("Krytyczne", "#b42318"), "high": ("Wysokie", "#c4320a"),
       "medium": ("Średnie", "#a15c07"), "low": ("Niskie", "#475467")}
LIGHT = {"ready": "#12b76a", "escalated": "#f79009", "failed": "#f04438"}

CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;max-width:960px;margin:40px auto;padding:0 20px;
color:#101828;line-height:1.5}
h1{font-size:28px;margin:0}.sub{color:#475467;margin:4px 0 28px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:28px}
.kpi{border:1px solid #eaecf0;border-radius:12px;padding:16px}.kpi b{display:block;font-size:28px}
.kpi span{color:#475467;font-size:14px}
table{width:100%;border-collapse:collapse;margin-bottom:28px}td,th{text-align:left;padding:10px;
border-bottom:1px solid #eaecf0;vertical-align:top}th{font-size:13px;color:#475467;font-weight:600}
.dot{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px;vertical-align:-1px}
.sev{font-size:12px;font-weight:600;padding:2px 8px;border-radius:10px;color:#fff;white-space:nowrap}
.card{border:1px solid #eaecf0;border-radius:12px;padding:16px 20px;margin-bottom:14px}
.card h3{margin:0 0 6px;font-size:17px}.muted{color:#475467;font-size:13px}
pre{background:#f9fafb;border:1px solid #eaecf0;border-radius:8px;padding:12px;overflow-x:auto;font-size:12px}
.add{color:#067647}.del{color:#b42318}footer{color:#667085;font-size:13px;margin-top:36px}
"""


def _diff_html(diff: str) -> str:
    out = []
    for line in diff.splitlines():
        cls = "add" if line.startswith("+") and not line.startswith("+++") else \
              "del" if line.startswith("-") and not line.startswith("---") else ""
        out.append(f'<span class="{cls}">{escape(line)}</span>' if cls else escape(line))
    return "<pre>" + "\n".join(out) + "</pre>"


def render_html(report: AuditReport, repo_name: str = "") -> str:
    h = headline(report)
    fixes = {f.finding_id: f for f in report.fixes}
    date = dt.date.today().strftime("%d.%m.%Y")
    rows, cards = [], []
    for x in report.findings:
        fix = fixes.get(x.id)
        label, color = SEV.get(x.severity, ("", "#475467"))
        status = fix.status if fix else "failed"
        status_txt = STATUS_PL.get(status, "")
        if fix and fix.status == "ready" and fix.needs_human:
            status_txt += " (do przeglądu)"
        saving = _saving(fix) if fix else 0
        rows.append(
            f'<tr><td><span class="dot" style="background:{LIGHT[status]}"></span>{escape(x.title_pl)}</td>'
            f'<td><span class="sev" style="background:{color}">{label}</span></td>'
            f"<td>{escape(status_txt)}</td><td>{_money(saving) + ' USD' if saving else ''}</td></tr>")
        body = [f'<div class="card"><h3>{escape(x.id)}. {escape(x.title_pl)}</h3>',
                f"<p><b>Dlaczego to ważne:</b> {escape(x.why_it_matters_pl)}</p>"]
        if fix and fix.reason_pl:
            what = "Co zmienił agent" if fix.status == "ready" else "Dlaczego czeka na decyzję"
            body.append(f"<p><b>{what}:</b> {escape(fix.reason_pl)}</p>")
        body.append(f'<p class="muted">Zasób: <code>{escape(x.resource)}</code> w pliku {escape(x.file)}</p>')
        if fix and fix.diff:
            body.append(f"<details><summary class='muted'>Zmiana w kodzie</summary>{_diff_html(fix.diff)}</details>")
        cards.append("".join(body) + "</div>")

    kpis = [
        (str(h["critical_fixed"]), "krytycznych luk zamkniętych"),
        (f"{_money(h['saving'])} USD", "mniej co miesiąc na AWS"),
        (f"{_money(h['potential_saving'])} USD", "do odzyskania po Twojej decyzji"),
        (f"{h['fixed']}/{h['found']}", "problemów z gotową poprawką"),
    ]
    return f"""<!DOCTYPE html>
<html lang="pl"><head><meta charset="utf-8"><title>Audyt infrastruktury {escape(repo_name)}</title>
<style>{CSS}</style></head><body>
<h1>Audyt infrastruktury AWS{': ' + escape(repo_name) if repo_name else ''}</h1>
<p class="sub">{date} · bezpieczeństwo i koszty · poprawki czekają w szkicu pull requesta na akceptację zespołu</p>
<div class="kpis">{''.join(f'<div class="kpi"><b>{escape(v)}</b><span>{escape(t)}</span></div>' for v, t in kpis)}</div>
<table><tr><th>Problem</th><th>Ważność</th><th>Status</th><th>Oszczędność / mies.</th></tr>{''.join(rows)}</table>
{''.join(cards)}
<footer>Raport przygotował tf-audit-agent (model {escape(report.model)}, koszt audytu
{report.cost_usd:.2f} USD, {report.duration_s:.0f} s). Kwoty liczy kod z cennika AWS (eu-central-1, On-Demand),
nie model. Agent pracuje na kopii kodu, ma w AWS wyłącznie odczyt i nigdy niczego nie wdraża:
każdą zmianę zatwierdza człowiek.</footer>
</body></html>
"""


def write_html(report: AuditReport, path: Path, repo_name: str = "") -> Path:
    path.write_text(render_html(report, repo_name), encoding="utf-8")
    return path
