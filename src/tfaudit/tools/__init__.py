"""Rejestr narzędzi agenta: definicje dla API + wykonanie wywołania.

execute() zwraca (treść_dla_modelu, is_error). Wyjątek w narzędziu NIE wywraca programu:
wraca do modelu jako is_error=True, żeby mógł się poprawić (to samo podejście co w LogTriage).
"""
from __future__ import annotations

import json

from ..workspace import Workspace
from . import pricing, scanner, terraform

READ_FILE_TOOL = {
    "name": "read_file",
    "description": "Zwraca treść pliku .tf lub .tfvars z katalogu roboczego, z numerami linii.",
    "input_schema": {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "ścieżka względna, np. network.tf"}},
        "required": ["path"],
        "additionalProperties": False,
    },
    "strict": True,
}

LIST_FILES_TOOL = {
    "name": "list_files",
    "description": "Zwraca listę plików .tf w katalogu roboczym.",
    "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    "strict": True,
}

EDIT_FILE_TOOL = {
    "name": "edit_file",
    "description": (
        "Zamienia w pliku .tf dokładnie jeden fragment old_text na new_text. old_text musi wystąpić "
        "w pliku dokładnie raz: skopiuj go z read_file bez numerów linii i z wcięciami. "
        "Żeby usunąć fragment, podaj pusty new_text. Zwraca diff zmiany. "
        "Zmieniaj tylko to, co jest potrzebne do naprawy wskazanego problemu."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old_text": {"type": "string"},
            "new_text": {"type": "string"},
        },
        "required": ["path", "old_text", "new_text"],
        "additionalProperties": False,
    },
    "strict": True,
}

READ_TOOLS = [
    LIST_FILES_TOOL,
    READ_FILE_TOOL,
    scanner.SCAN_TOOL,
    terraform.VALIDATE_TOOL,
    terraform.PLAN_TOOL,
    pricing.COST_TOOL,
    pricing.ALTERNATIVES_TOOL,
]
# Do naprawy: wszystko powyżej + edycja. Kolejność stała (prompt caching).
TOOLS = [*READ_TOOLS, EDIT_FILE_TOOL]


def _numbered(text: str) -> str:
    return "\n".join(f"{i:4d}  {line}" for i, line in enumerate(text.splitlines(), 1))


def execute(ws: Workspace, name: str, args: dict) -> tuple[str, bool]:
    try:
        match name:
            case "list_files":
                result = {"files": ws.tf_files()}
            case "read_file":
                return _numbered(ws.read(args["path"])), False
            case "edit_file":
                result = ws.edit(args["path"], args["old_text"], args["new_text"])
                # stary plan nie opisuje już plików: usuwamy go, żeby koszty nie były nieaktualne
                (ws.path / terraform.PLAN_JSON).unlink(missing_ok=True)
            case "scan_security":
                result = scanner.scan(ws.path, args.get("only_resources") or None,
                                      args.get("min_severity", "medium"))
            case "terraform_validate":
                result = terraform.validate(ws.path)
            case "terraform_plan":
                result = terraform.plan(ws.path)
            case "estimate_costs":
                result = pricing.estimate_costs(ws.path)
            case "cheaper_instance_types":
                result = {"alternatives": pricing.cheaper_alternatives(args["instance_type"])}
            case _:
                return f"nieznane narzędzie: {name}", True
    except Exception as e:  # noqa: BLE001 - każdy błąd narzędzia wraca do modelu
        return f"{type(e).__name__}: {e}", True
    is_error = result.get("ok") is False
    return json.dumps(result, ensure_ascii=False), is_error
