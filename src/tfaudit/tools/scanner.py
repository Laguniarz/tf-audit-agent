"""Narzędzie: skan bezpieczeństwa (Checkov + własne reguły)."""
from __future__ import annotations

import json
from pathlib import Path

import hcl2

from ..schemas import SEVERITY_ORDER, ScanIssue, Severity
from ..shell import run

# Checkov bez konta Prisma Cloud nie podaje ważności. Ustalamy ją sami dla checków,
# które naprawdę mają znaczenie. Wszystko spoza listy dostaje LOW.
SEVERITY_MAP: dict[str, Severity] = {
    # dostęp z internetu
    "CKV_AWS_24": Severity.CRITICAL,  # SSH z 0.0.0.0/0
    "CKV_AWS_25": Severity.CRITICAL,  # RDP z 0.0.0.0/0
    "CKV_AWS_260": Severity.HIGH,  # HTTP 80 z 0.0.0.0/0
    "CKV_AWS_17": Severity.CRITICAL,  # publiczna baza RDS
    "CKV_AWS_53": Severity.CRITICAL,  # S3 public access block
    "CKV_AWS_54": Severity.CRITICAL,
    "CKV_AWS_55": Severity.CRITICAL,
    "CKV_AWS_56": Severity.CRITICAL,
    "CKV2_AWS_6": Severity.HIGH,
    # uprawnienia
    "CKV_AWS_62": Severity.CRITICAL,  # polityka *:*
    "CKV_AWS_63": Severity.CRITICAL,
    "CKV_AWS_355": Severity.HIGH,
    "CKV_AWS_286": Severity.CRITICAL,  # eskalacja uprawnień
    "CKV_AWS_287": Severity.CRITICAL,  # wyciek poświadczeń
    "CKV_AWS_288": Severity.HIGH,  # eksfiltracja danych
    "CKV_AWS_289": Severity.HIGH,
    "CKV_AWS_290": Severity.HIGH,
    "CKV2_AWS_40": Severity.CRITICAL,
    "CKV_AWS_40": Severity.MEDIUM,
    "CKV_AWS_273": Severity.MEDIUM,
    # szyfrowanie i ochrona danych
    "CKV_AWS_16": Severity.HIGH,  # RDS bez szyfrowania
    "CKV_AWS_3": Severity.HIGH,  # EBS bez szyfrowania
    "CKV_AWS_8": Severity.HIGH,  # launch config bez szyfrowania
    "CKV_AWS_79": Severity.HIGH,  # IMDSv1
    "CKV_AWS_293": Severity.MEDIUM,  # brak deletion protection
    "CKV_AWS_21": Severity.MEDIUM,  # brak wersjonowania S3
    "CKV_AWS_145": Severity.MEDIUM,
    "CKV_AWS_161": Severity.MEDIUM,
    "CKV_AWS_382": Severity.MEDIUM,  # egress wszędzie
    "TFA_SECRET_1": Severity.CRITICAL,
    "TFA_NET_1": Severity.CRITICAL,
}

# Własne reguły dla luk, których Checkov w tej wersji nie łapie (sprawdzone na demo-infra):
# - TFA_SECRET_1: hasło wpisane wprost w kod. Framework "secrets" szuka po entropii i znanych
#   formatach kluczy, więc "SuperSecret123!" przechodzi.
# - TFA_NET_1: dowolny port poza 80/443 otwarty na cały internet. Checkov ma osobne checki dla
#   22 i 3389, ale np. Postgres 5432 otwarty na 0.0.0.0/0 przechodzi bez uwag.
PASSWORD_ATTRS = {"password", "master_password", "admin_password"}
PUBLIC_PORTS_OK = {80, 443}
WORLD = {"0.0.0.0/0", "::/0"}


def _v(x):
    """bc-python-hcl2 owija wartości w listy jednoelementowe: [22] -> 22."""
    return x[0] if isinstance(x, list) and len(x) == 1 else x


def _open_ports(rules: list[dict]) -> list[int]:
    bad = []
    for r in rules:
        cidrs: set[str] = set()
        for key in ("cidr_blocks", "ipv6_cidr_blocks", "cidr_ipv4", "cidr_ipv6"):
            val = _v(r.get(key))
            cidrs.update([val] if isinstance(val, str) else (val or []))  # zmienna to napis "${var...}"
        if not cidrs & WORLD:
            continue
        lo, hi = _v(r.get("from_port")), _v(r.get("to_port"))
        if not isinstance(lo, int) or not isinstance(hi, int):
            continue
        if _v(r.get("protocol")) in ("-1", "all") or hi - lo > 0:
            bad.append(lo)  # cały zakres albo wszystkie protokoły: zgłaszamy początek zakresu
        elif lo not in PUBLIC_PORTS_OK:
            bad.append(lo)
    return bad


def _ingress_rules(rtype: str, body: dict) -> list[dict]:
    if rtype == "aws_security_group":
        return body.get("ingress", [])
    is_rule = rtype == "aws_vpc_security_group_ingress_rule"
    is_legacy_rule = rtype == "aws_security_group_rule" and _v(body.get("type")) == "ingress"
    return [body] if is_rule or is_legacy_rule else []


def _custom_checks(tf_dir: Path) -> list[ScanIssue]:
    issues = []
    for f in sorted(tf_dir.rglob("*.tf")):
        if ".terraform" in f.parts:
            continue
        rel = str(f.relative_to(tf_dir))
        with f.open(encoding="utf-8") as fh:
            doc = hcl2.load(fh)
        for block in doc.get("resource", []):
            for rtype, named in block.items():
                for name, body in named.items():
                    addr, lines = f"{rtype}.{name}", (body["__start_line__"], body["__end_line__"])
                    for attr in PASSWORD_ATTRS & body.keys():
                        val = _v(body[attr])
                        if isinstance(val, str) and "${" not in val:
                            issues.append(ScanIssue(
                                check_id="TFA_SECRET_1", title=f"Password hardcoded in code ({attr})",
                                resource=addr, file=rel, lines=lines,
                                severity=Severity.CRITICAL, source="tfaudit"))
                    rules = _ingress_rules(rtype, body)
                    for port in _open_ports(rules):
                        if port in (22, 3389):
                            continue  # te łapie już Checkov (CKV_AWS_24, CKV_AWS_25)
                        issues.append(ScanIssue(
                            check_id="TFA_NET_1", title=f"Port {port} open to the whole internet",
                            resource=addr, file=rel, lines=lines,
                            severity=Severity.CRITICAL, source="tfaudit"))
    return issues


def scan_issues(tf_dir: Path, only_resources: list[str] | None = None) -> list[ScanIssue]:
    res = run(["checkov", "-d", str(tf_dir), "--framework", "terraform", "-o", "json",
               "--quiet", "--compact", "--skip-download"], cwd=tf_dir)
    # kod 0 = brak problemów, 1 = są problemy; wszystko inne to awaria Checkova
    if res.returncode not in (0, 1):
        raise RuntimeError(f"checkov nie działa (kod {res.returncode}): {res.stderr[-500:]}")
    data = json.loads(res.stdout) if res.stdout.strip() else {}
    reports = data if isinstance(data, list) else [data]  # przy kilku frameworkach lista

    issues: list[ScanIssue] = []
    for rep in reports:
        for fc in rep.get("results", {}).get("failed_checks", []):
            issues.append(ScanIssue(
                check_id=fc["check_id"],
                title=fc["check_name"],
                resource=fc["resource"],
                file=fc["file_path"].lstrip("/"),
                lines=tuple(fc["file_line_range"]),
                severity=SEVERITY_MAP.get(fc["check_id"], Severity.LOW),
            ))
    issues += _custom_checks(tf_dir)
    if only_resources:
        issues = [i for i in issues if i.resource in only_resources]
    return sorted(issues, key=lambda i: (SEVERITY_ORDER[i.severity], i.resource, i.check_id))


def scan(tf_dir: Path, only_resources: list[str] | None = None, min_severity: str = "medium") -> dict:
    """Wynik dla modelu: zgrupowany po zasobach, bez szumu poniżej min_severity."""
    issues = scan_issues(tf_dir, only_resources)
    limit = SEVERITY_ORDER[Severity(min_severity)]
    shown = [i for i in issues if SEVERITY_ORDER[i.severity] <= limit]
    by_resource: dict[str, dict] = {}
    for i in shown:
        r = by_resource.setdefault(i.resource, {"resource": i.resource, "file": i.file, "issues": []})
        r["issues"].append(f"[{i.severity}] {i.check_id}: {i.title} (linie {i.lines[0]}-{i.lines[1]})")
    return {
        "total_failed": len(issues),
        "shown": len(shown),
        "hidden_below_severity": len(issues) - len(shown),
        "resources": list(by_resource.values()),
    }


SCAN_TOOL = {
    "name": "scan_security",
    "description": (
        "Skanuje pliki Terraform w katalogu roboczym (Checkov + reguły tfaudit) i zwraca problemy "
        "bezpieczeństwa zgrupowane po zasobach, od najgroźniejszych. Użyj na początku audytu, "
        "a po każdej poprawce z only_resources, żeby sprawdzić, czy problem zniknął. "
        "Ważność (severity) ustala kod, nie zmieniaj jej."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "only_resources": {
                "type": "array", "items": {"type": "string"},
                "description": "adresy zasobów do sprawdzenia, np. [\"aws_security_group.app\"]; pusta lista = wszystko",
            },
            "min_severity": {"type": "string", "enum": ["critical", "high", "medium", "low"]},
        },
        "required": ["only_resources", "min_severity"],
        "additionalProperties": False,
    },
    "strict": True,
}
