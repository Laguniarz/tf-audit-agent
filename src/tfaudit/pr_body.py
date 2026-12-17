"""Opis PR i komentarz-recenzja w Markdown. Czysta funkcja: raport na wejściu, tekst na wyjściu.

Pisane dla dwóch czytelników: szef czyta tabelę i oszczędność na górze,
inżynier rozwija szczegóły i diff.
"""
from __future__ import annotations

from .schemas import AuditReport, Finding, FixResult

MARKER = "<!-- tfaudit-report -->"
SEV_ICON = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "⚪"}
STATUS_PL = {"ready": "✅ poprawione", "escalated": "🙋 decyzja człowieka", "failed": "❌ nie udało się"}


def _money(x: float | None) -> str:
    return "" if x is None else f"{x:,.2f}".replace(",", " ").replace(".", ",")


def _saving(fix: FixResult) -> float:
    if fix.monthly_cost_before is None or fix.monthly_cost_after is None:
        return 0.0
    return max(0.0, fix.monthly_cost_before - fix.monthly_cost_after)


def headline(report: AuditReport) -> dict:
    fixes = {f.finding_id: f for f in report.fixes}
    ready = [f for f in report.fixes if f.status == "ready"]
    return {
        "found": len(report.findings),
        "fixed": len(ready),
        "critical_fixed": sum(1 for x in report.findings
                              if x.severity == "critical" and fixes.get(x.id) and fixes[x.id].status == "ready"),
        "saving": round(sum(_saving(f) for f in ready), 2),
        "potential_saving": round(sum(_saving(f) for f in report.fixes if f.status == "escalated"), 2),
        "review": sum(1 for f in ready if f.needs_human),
    }


def _row(x: Finding, fix: FixResult | None) -> str:
    status = STATUS_PL.get(fix.status, "") if fix else "pominięte"
    if fix and fix.status == "ready" and fix.needs_human:
        status += " (do przeglądu)"
    saving = _money(_saving(fix)) if fix and _saving(fix) else ""
    return f"| {x.id} | {SEV_ICON.get(x.severity, '')} {x.severity} | {x.title_pl} | `{x.resource}` | {status} | {saving} |"


def render(report: AuditReport, mode: str = "pr") -> str:
    """mode="pr": opis PR z poprawkami; mode="comment": recenzja istniejącego PR."""
    h = headline(report)
    fixes = {f.finding_id: f for f in report.fixes}
    lines = [MARKER, ""]
    if mode == "pr":
        lines.append(f"## 🤖 tf-audit-agent: {h['fixed']} poprawek z {h['found']} znalezionych problemów")
    else:
        lines.append(f"## 🤖 tf-audit-agent: przegląd zmian ({h['found']} problemów)")
    lines.append("")
    summary = []
    if h["critical_fixed"]:
        summary.append(f"**{h['critical_fixed']}** krytycznych luk bezpieczeństwa zamkniętych")
    if h["saving"]:
        summary.append(f"**{_money(h['saving'])} USD/mies.** mniej na rachunku AWS")
    if h["potential_saving"]:
        summary.append(f"kolejne {_money(h['potential_saving'])} USD/mies. czeka na Twoją decyzję")
    if h["review"]:
        summary.append(f"{h['review']} zmian wymaga przeglądu bezpieczeństwa")
    if summary:
        lines += ["> " + " · ".join(summary), ""]

    lines += ["| # | ważność | problem | zasób | status | oszczędność USD/mies. |",
              "| --- | --- | --- | --- | --- | --- |"]
    lines += [_row(x, fixes.get(x.id)) for x in report.findings]
    lines.append("")

    for x in report.findings:
        fix = fixes.get(x.id)
        if not fix:
            continue
        lines += [f"### {x.id}. {x.title_pl}", "", f"**Dlaczego to ważne:** {x.why_it_matters_pl}", ""]
        if fix.reason_pl:
            label = "Co zmieniłem" if fix.status == "ready" else "Dlaczego nie ma tego w PR"
            lines += [f"**{label}:** {fix.reason_pl}", ""]
        details = [f"próby: {fix.attempts}", f"ponowny skan: {'czysty' if fix.rescan_passed else 'nie'}"]
        if fix.plan_summary:
            details.append(f"plan: `{fix.plan_summary}`")
        if fix.monthly_cost_before is not None and fix.monthly_cost_after is not None:
            details.append(f"koszt: {_money(fix.monthly_cost_before)} → {_money(fix.monthly_cost_after)} USD/mies.")
        lines += ["<sub>" + " · ".join(details) + "</sub>", ""]
        if fix.diff and (fix.status != "ready" or mode == "comment"):
            title = "Proponowana zmiana" if fix.status != "failed" else "Ostatnia próba"
            lines += ["<details><summary>" + title + "</summary>", "", "```diff", fix.diff.rstrip(), "```",
                      "", "</details>", ""]

    lines += [
        "---",
        (f"<sub>Model `{report.model}` · koszt audytu {report.cost_usd:.2f} USD · {report.duration_s:.0f} s · "
        "agent działa na kopii repo, ma tylko odczyt w AWS i nigdy nie wykonuje `terraform apply`. "
        "Każdą zmianę zatwierdza człowiek.</sub>"),
    ]
    return "\n".join(lines)


def pr_title(report: AuditReport) -> str:
    h = headline(report)
    parts = [f"{h['fixed']} poprawek bezpieczeństwa i kosztów"]
    if h["saving"]:
        parts.append(f"-{_money(h['saving'])} USD/mies.")
    return "tfaudit: " + ", ".join(parts)
