"""Twarde reguły w kodzie, nie w prompcie. RDZEŃ.

Prompt to prośba, a kod działa zawsze. Przykłady reguł do napisania:
- zmiana w aws_iam_* lub aws_security_group* -> needs_human = True (nawet jeśli plan przeszedł),
- plan z akcją delete/replace na bazie danych lub buckecie -> eskalacja, bez PR,
- poprawka nie może dotykać plików spoza katalogu Terraform ani .github/.
Każda reguła powinna mieć test w tests/test_rules.py.
"""
from __future__ import annotations


def needs_human(resource_address: str, plan_actions: list[str]) -> tuple[bool, str]:
    """TODO: zwróć (czy_do_człowieka, uzasadnienie_po_polsku)."""
    raise NotImplementedError
