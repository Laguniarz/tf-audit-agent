"""Jakie zasoby zmieniła poprawka. Z planu, a gdy planu nie ma, z porównania plików .tf."""
from __future__ import annotations

import hcl2

from .tools.pricing import _unwrap

# Atrybuty, których zmiana wymusza odtworzenie zasobu (fragment dokumentacji providera AWS).
# Używane tylko bez planu, jako ostrożny szacunek. Plan zawsze ma pierwszeństwo.
FORCE_NEW = {
    "aws_db_instance": {"storage_encrypted", "kms_key_id", "engine", "identifier", "availability_zone",
                        "db_name", "username", "character_set_name"},
    "aws_ebs_volume": {"availability_zone", "encrypted", "kms_key_id", "snapshot_id"},
    "aws_instance": {"ami", "availability_zone", "subnet_id", "key_name", "private_ip"},
    "aws_s3_bucket": {"bucket", "bucket_prefix"},
    "aws_security_group": {"name", "name_prefix", "vpc_id"},
    "aws_iam_user": {"name"},
}


def resources(files: dict[str, str]) -> dict[str, dict]:
    out = {}
    for text in files.values():
        doc = hcl2.loads(text)
        for block in doc.get("resource", []):
            for rtype, named in block.items():
                for name, body in named.items():
                    out[f"{rtype}.{name}"] = _unwrap(body)
    return out


def diff_resources(before: dict[str, str], after: dict[str, str]) -> dict:
    a, b = resources(before), resources(after)
    changed, destructive = [], []
    for addr in sorted(set(a) | set(b)):
        if addr not in b:
            changed.append({"address": addr, "action": "delete"})
            destructive.append(addr)
        elif addr not in a:
            changed.append({"address": addr, "action": "create"})
        elif a[addr] != b[addr]:
            rtype = addr.split(".")[0]
            keys = {k for k in set(a[addr]) | set(b[addr]) if a[addr].get(k) != b[addr].get(k)}
            if keys & FORCE_NEW.get(rtype, set()):
                changed.append({"address": addr, "action": "replace"})
                destructive.append(addr)
            else:
                changed.append({"address": addr, "action": "update"})
    return {"changes": changed, "destructive": destructive, "source": "porównanie plików .tf"}
