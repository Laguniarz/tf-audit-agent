"""Tryb demo: zapisany scenariusz odpowiedzi modelu dla repo demo-infra.

Działa bez klucza API i za darmo. Model jest „nagrany”, ale wszystko inne dzieje się naprawdę:
Checkov skanuje, pliki są edytowane, terraform validate sprawdza składnię, koszty liczy cennik AWS,
weryfikacja i twarde reguły decydują o wyniku. Scenariusz zawiera jedną autokorektę: pierwsza
poprawka security group jest niepełna, weryfikacja to wyłapuje i model poprawia się w 2. próbie.

Scenariusz pasuje tylko do demo-infra. Na innym repo edycje się nie powiodą (i zobaczysz to w wyniku).
"""
from __future__ import annotations

import json
import os
import re
import time
from types import SimpleNamespace as NS

DEMO_MODEL = "claude-opus-5-5"
_DELAY = float(os.getenv("TFAUDIT_DEMO_DELAY", "0.4"))  # pauza między krokami, żeby dało się czytać

FINDINGS = [
    {"id": "F1", "kind": "security", "severity": "critical",
     "resource": "aws_s3_bucket_public_access_block.customer_exports", "file": "storage.tf",
     "title_pl": "Bucket z danymi klientów może stać się publiczny",
     "why_it_matters_pl": "Eksport danych klientów nie ma blokady dostępu publicznego. Jedno kliknięcie "
                          "albo błędna polityka i dane są w internecie, a to wyciek w rozumieniu RODO.",
     "checkov_ids": ["CKV_AWS_53", "CKV_AWS_54", "CKV_AWS_55", "CKV_AWS_56"],
     "proposed_change_pl": "Włączyć wszystkie cztery blokady dostępu publicznego."},
    {"id": "F2", "kind": "security", "severity": "critical", "resource": "aws_security_group.app",
     "file": "network.tf", "title_pl": "SSH i baza danych otwarte na cały internet",
     "why_it_matters_pl": "Każdy w internecie może próbować logować się na serwer i do bazy. "
                          "Boty skanują takie porty w kilka minut po uruchomieniu.",
     "checkov_ids": ["CKV_AWS_24", "TFA_NET_1"],
     "proposed_change_pl": "Ograniczyć SSH i Postgres do sieci firmowej."},
    {"id": "F3", "kind": "security", "severity": "critical", "resource": "aws_iam_user_policy.backup",
     "file": "iam.tf", "title_pl": "Skrypt backupu ma uprawnienia administratora całego konta",
     "why_it_matters_pl": "Wyciek klucza tego skryptu oznacza przejęcie całego konta AWS: danych, "
                          "serwerów i rachunku.",
     "checkov_ids": ["CKV_AWS_62", "CKV_AWS_63", "CKV2_AWS_40", "CKV_AWS_286", "CKV_AWS_287"],
     "proposed_change_pl": "Zostawić tylko zapis do bucketa z kopiami zapasowymi."},
    {"id": "F4", "kind": "security", "severity": "critical", "resource": "aws_db_instance.app",
     "file": "compute.tf", "title_pl": "Baza publiczna, a hasło wpisane w kod",
     "why_it_matters_pl": "Hasło jest w repozytorium, więc zna je każdy z dostępem do kodu, "
                          "a baza przyjmuje połączenia z internetu.",
     "checkov_ids": ["CKV_AWS_17", "TFA_SECRET_1"],
     "proposed_change_pl": "Wyłączyć dostęp publiczny i oddać hasło do AWS Secrets Manager."},
    {"id": "F5", "kind": "cost", "severity": "high", "resource": "aws_instance.app", "file": "compute.tf",
     "title_pl": "Serwer dev 8 razy za duży",
     "why_it_matters_pl": "Środowisko dla 2 osób działa na maszynie 16 vCPU. Płacimy za moc, której "
                          "nikt nie używa.",
     "checkov_ids": [], "proposed_change_pl": "Zmniejszyć do m5.large i zmienić dysk na tańszy gp3."},
    {"id": "F6", "kind": "cost", "severity": "high", "resource": "aws_ebs_volume.old_reports",
     "file": "storage.tf", "title_pl": "Zapomniany dysk o wysokiej wydajności",
     "why_it_matters_pl": "Dysk po starym serwerze raportów nie jest nigdzie podpięty, a kosztuje "
                          "jak mały serwer.",
     "checkov_ids": [], "proposed_change_pl": "Usunąć dysk (po decyzji, czy dane są potrzebne)."},
]

_SG_SSH = '''  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }'''
_SG_PG = '''  ingress {
    description = "Postgres"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }'''
_IAM_OLD = '''    Statement = [{
      Effect   = "Allow"
      Action   = "*"
      Resource = "*"
    }]'''
_IAM_NEW = '''    Statement = [{
      Effect   = "Allow"
      Action   = ["s3:PutObject", "s3:ListBucket"]
      Resource = [var.backup_bucket_arn, "${var.backup_bucket_arn}/*"]
    }]'''
_DB_OLD = '''  password               = "SuperSecret123!"
  publicly_accessible    = true'''
_DB_NEW = '''  manage_master_user_password = true
  publicly_accessible    = false'''
_EBS_OLD = '''# Dysk po starym serwerze raportów. Nikt go nie podpiął od miesięcy.
resource "aws_ebs_volume" "old_reports" {
  availability_zone = "${var.region}a"
  size              = 500
  type              = "io1"
  iops              = 3000
}
'''


def _text(t: str):
    return NS(type="text", text=t)


def _tool(i: str, name: str, **inp):
    return NS(type="tool_use", id=i, name=name, input=inp)


def _resp(*blocks):
    stop = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    return NS(stop_reason=stop, content=list(blocks), model=DEMO_MODEL,
              usage=NS(input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0))


def _scan(i: str, res: str):
    return _tool(i, "scan_security", only_resources=[res], min_severity="medium")


SCRIPT = {
    "F1": [
        _resp(_tool("f1a", "read_file", path="storage.tf")),
        _resp(*[_tool(f"f1e{k}", "edit_file", path="storage.tf", old_text=f"{a.ljust(23)} = false",
                      new_text=f"{a.ljust(23)} = true")
                for k, a in enumerate(["block_public_acls", "block_public_policy",
                                       "ignore_public_acls", "restrict_public_buckets"])]),
        _resp(_tool("f1v", "terraform_validate"),
              _scan("f1s", "aws_s3_bucket_public_access_block.customer_exports")),
        _resp(_text("Włączyłem wszystkie cztery blokady dostępu publicznego dla bucketa z eksportem "
                    "danych klientów. Udostępnianie partnerowi powinno iść przez podpisane linki (presigned URL).")),
    ],
    "F2": [
        _resp(_tool("f2a", "read_file", path="network.tf")),
        # próba 1: model poprawia tylko SSH i zapomina o Postgresie
        _resp(_tool("f2e1", "edit_file", path="network.tf", old_text=_SG_SSH,
                    new_text=_SG_SSH.replace('["0.0.0.0/0"]', "var.admin_cidrs")),
              _tool("f2e2", "edit_file", path="network.tf", old_text='data "aws_vpc" "default" {',
                    new_text='variable "admin_cidrs" {\n  type        = list(string)\n'
                             '  description = "Sieci z dostępem administracyjnym (VPN firmy)"\n'
                             '  default     = ["10.0.0.0/8"]\n}\n\ndata "aws_vpc" "default" {')),
        _resp(_tool("f2v", "terraform_validate")),
        _resp(_text("Ograniczyłem SSH do sieci firmowej.")),
        # po informacji z weryfikacji (TFA_NET_1 dalej jest) poprawia Postgresa
        _resp(_tool("f2e3", "edit_file", path="network.tf", old_text=_SG_PG,
                    new_text=_SG_PG.replace('["0.0.0.0/0"]', "[data.aws_vpc.default.cidr_block]"))),
        _resp(_tool("f2v2", "terraform_validate"), _scan("f2s", "aws_security_group.app")),
        _resp(_text("SSH jest dostępny tylko z sieci firmowej (zmienna admin_cidrs), a Postgres tylko "
                    "z wnętrza VPC. Wcześniej oba porty były otwarte na cały internet.")),
    ],
    "F3": [
        _resp(_tool("f3a", "read_file", path="iam.tf")),
        _resp(_tool("f3e1", "edit_file", path="iam.tf", old_text=_IAM_OLD, new_text=_IAM_NEW),
              _tool("f3e2", "edit_file", path="iam.tf", old_text='resource "aws_iam_user" "backup" {',
                    new_text='variable "backup_bucket_arn" {\n  type        = string\n'
                             '  description = "ARN bucketa na kopie zapasowe"\n'
                             '  default     = "arn:aws:s3:::acme-backups"\n}\n\n'
                             'resource "aws_iam_user" "backup" {')),
        _resp(_tool("f3v", "terraform_validate"), _scan("f3s", "aws_iam_user_policy.backup")),
        _resp(_text("Skrypt backupu może już tylko zapisywać pliki do jednego bucketa z kopiami "
                    "zapasowymi. Wcześniej miał pełne uprawnienia administratora.")),
    ],
    "F4": [
        _resp(_tool("f4a", "read_file", path="compute.tf")),
        _resp(_tool("f4e", "edit_file", path="compute.tf", old_text=_DB_OLD, new_text=_DB_NEW)),
        _resp(_tool("f4v", "terraform_validate"), _scan("f4s", "aws_db_instance.app")),
        _resp(_text("Baza nie przyjmuje już połączeń z internetu, a hasło zniknęło z kodu: generuje je "
                    "i przechowuje AWS Secrets Manager. Stare hasło trzeba uznać za ujawnione.")),
    ],
    "F5": [
        _resp(_tool("f5a", "estimate_costs"), _tool("f5b", "cheaper_instance_types", instance_type="m5.4xlarge")),
        _resp(_tool("f5e1", "edit_file", path="compute.tf", old_text='"m5.4xlarge"', new_text='"m5.large"'),
              _tool("f5e2", "edit_file", path="compute.tf", old_text='volume_type = "gp2"',
                    new_text='volume_type = "gp3"')),
        _resp(_tool("f5v", "terraform_validate"), _tool("f5c", "estimate_costs")),
        _resp(_text("Serwer dev zmniejszony z m5.4xlarge (16 vCPU) do m5.large (2 vCPU), dysk z gp2 na "
                    "tańszy i szybszy gp3. Wystarczy na pracę 2 osób.")),
    ],
    "F6": [
        _resp(_tool("f6a", "read_file", path="storage.tf")),
        _resp(_tool("f6e", "edit_file", path="storage.tf", old_text=_EBS_OLD, new_text="")),
        _resp(_tool("f6v", "terraform_validate"), _tool("f6c", "estimate_costs")),
        _resp(_text("Usunąłem nieużywany dysk io1 500 GB z 3000 IOPS.")),
    ],
}


class DemoClient:
    """Udaje klienta Anthropic: odpowiada ze scenariusza zależnie od fazy i problemu."""

    def __init__(self):
        self.queues = {k: list(v) for k, v in SCRIPT.items()}
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        time.sleep(_DELAY)
        if "format" in kwargs.get("output_config", {}):
            return _resp(_text(json.dumps({"findings": FINDINGS}, ensure_ascii=False)))
        first = kwargs["messages"][0]["content"]
        m = re.search(r'"id":\s*"(F\d+)"', first)
        queue = self.queues.get(m.group(1) if m else "", [])
        if not queue:
            return _resp(_text("Koniec scenariusza demo dla tego problemu."))
        return queue.pop(0)
