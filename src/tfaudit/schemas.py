"""Schematy danych agenta (pydantic).

Zasada: pola, które da się policzyć kodem (koszt, wynik planu), wypełnia KOD.
Model wypełnia tylko to, co wymaga oceny: grupowanie, ważność, opis po ludzku, poprawkę.
"""
from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, Field


class Kind(StrEnum):
    SECURITY = "security"
    COST = "cost"


class Severity(StrEnum):
    CRITICAL = "critical"  # dane lub konto dostępne z internetu, pełne uprawnienia
    HIGH = "high"  # brak szyfrowania, słabe ustawienia, duży zbędny koszt
    MEDIUM = "medium"  # dobre praktyki, które realnie zmniejszają ryzyko
    LOW = "low"  # higiena (opisy, tagi, monitoring)


SEVERITY_ORDER = {Severity.CRITICAL: 0, Severity.HIGH: 1, Severity.MEDIUM: 2, Severity.LOW: 3}


class ScanIssue(BaseModel):
    """Jeden nieudany check skanera, już odchudzony dla modelu."""

    check_id: str
    title: str
    resource: str  # adres Terraform, np. aws_security_group.app
    file: str
    lines: tuple[int, int]
    severity: Severity
    source: Literal["checkov", "tfaudit"] = "checkov"


class ResourceCost(BaseModel):
    address: str
    type: str
    usd_per_month: float
    basis: str  # skąd liczba, np. "m5.4xlarge 0.92 USD/h x 730 h"


class Finding(BaseModel):
    """Jeden problem z perspektywy biznesu (może łączyć kilka checków skanera)."""

    id: str = Field(description="krótki identyfikator, np. F1")
    kind: Kind
    severity: Severity
    resource: str
    file: str
    title_pl: str = Field(description="tytuł po polsku, max 80 znaków")
    why_it_matters_pl: str = Field(description="1-2 zdania dla nietechnicznego szefa")
    checkov_ids: list[str] = Field(default_factory=list)
    proposed_change_pl: str = Field(description="co agent zamierza zmienić, 1 zdanie")


class FixResult(BaseModel):
    finding_id: str
    status: Literal["ready", "escalated", "failed"]
    attempts: int
    diff: str = ""
    plan_summary: str = ""  # np. "0 to add, 1 to change, 0 to destroy"
    rescan_passed: bool = False
    monthly_cost_before: float | None = None
    monthly_cost_after: float | None = None
    needs_human: bool = False
    reason_pl: str = ""


class AuditReport(BaseModel):
    tf_dir: str
    model: str
    prompt: str = "v1"
    findings: list[Finding] = Field(default_factory=list)
    fixes: list[FixResult] = Field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    duration_s: float = 0.0
