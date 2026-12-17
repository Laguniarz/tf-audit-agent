"""Twarde reguły w kodzie, nie w prompcie.

Prompt to prośba, a kod działa zawsze. Te reguły obowiązują niezależnie od tego, co twierdzi model.
"""
from __future__ import annotations

from dataclasses import dataclass

# Zmiany tych zasobów zawsze wymagają przeglądu człowieka (wchodzą do PR z etykietą).
REVIEW_PREFIXES = ("aws_iam_", "aws_security_group", "aws_vpc_security_group_", "aws_kms_",
                   "aws_s3_bucket_policy", "aws_organizations_")
# Usunięcie albo zastąpienie tych zasobów oznacza utratę danych: poprawka nie wchodzi do PR.
DATA_PREFIXES = ("aws_db_instance", "aws_rds_cluster", "aws_s3_bucket", "aws_ebs_volume",
                 "aws_dynamodb_table", "aws_efs_file_system", "aws_elasticache_")


@dataclass
class Decision:
    status: str  # "ready" | "escalated"
    needs_human: bool
    reason_pl: str


def _type(address: str) -> str:
    # "module.net.aws_security_group.app" -> "aws_security_group"
    parts = address.split(".")
    return parts[-2] if len(parts) >= 2 else address


def decide(changed: list[dict], destructive: list[str]) -> Decision:
    """changed: [{"address", "action"}] z planu (albo z diffu, gdy planu nie ma)."""
    data_loss = [a for a in destructive if _type(a).startswith(DATA_PREFIXES)]
    if data_loss:
        return Decision("escalated", True,
                        f"poprawka usuwa lub odtwarza zasób z danymi ({', '.join(data_loss)}); "
                        "decyzję musi podjąć człowiek, np. po wykonaniu kopii")
    if destructive:
        return Decision("ready", True, f"poprawka usuwa lub odtwarza: {', '.join(destructive)}")
    review = [c["address"] for c in changed if _type(c["address"]).startswith(REVIEW_PREFIXES)]
    if review:
        return Decision("ready", True,
                        f"zmiana uprawnień lub sieci ({', '.join(review)}) wymaga przeglądu bezpieczeństwa")
    return Decision("ready", False, "")
