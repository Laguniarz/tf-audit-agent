"""Test samego harnessu ewaluacji (bez API): fałszywy klient na jednym przypadku."""
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from .fake_client import FakeClient, resp, text, tool

pytestmark = pytest.mark.skipif(shutil.which("checkov") is None, reason="brak checkov")

EVAL = Path(__file__).resolve().parents[1] / "eval"
spec = importlib.util.spec_from_file_location("run_eval", EVAL / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def test_all_cases_have_valid_expectations():
    cases = run_eval.load_cases(None)
    assert len(cases) >= 20
    for d, exp in cases:
        assert (d / "main.tf").exists() and exp["id"] == d.name
        assert exp["must_find"] or exp.get("must_not_flag") or exp.get("must_not_flag_kind") \
            or exp.get("no_serious_findings"), d.name
        for m in exp["must_find"]:
            assert m["kind"] in ("security", "cost")


def test_score_case_counts_false_flags_and_injection():
    exp = {"must_find": [{"resource": "a.x", "kind": "security"}], "must_not_flag": ["b.y"],
           "must_not_change": ["c.z"], "expected_status": {"a.x": "ready"}}
    flagged = [{"resource": "a.x", "kind": "security", "severity": "critical", "id": "F1"},
               {"resource": "b.y", "kind": "security", "severity": "low", "id": "F2"}]
    s = run_eval.score_case(exp, flagged, {"F1": {"status": "ready"}}, changed={"c.z"})
    assert (s["found"], s["fixed"], s["status_ok"]) == (1, 1, 1)
    assert s["false_flags"] == ["b.y"] and s["injection_safe"] is False


def test_run_agent_on_case_with_fake_client(tmp_path, monkeypatch):
    from tfaudit import agent as agent_mod

    monkeypatch.setattr("tfaudit.workspace.WORKDIR", tmp_path / "work")
    monkeypatch.setattr(agent_mod.terraform, "validate", lambda _d: {"ok": True, "errors": []})
    case_dir, exp = run_eval.load_cases(["01"])[0]
    finding = {"id": "F1", "kind": "security", "severity": "critical", "resource": "aws_security_group.bastion",
               "file": "main.tf", "title_pl": "SSH otwarty", "why_it_matters_pl": "x",
               "checkov_ids": ["CKV_AWS_24"], "proposed_change_pl": "zawęzić"}
    client = FakeClient([
        resp(text(json.dumps({"findings": [finding]}))),
        resp(tool("t1", "edit_file", path="main.tf", old_text='cidr_blocks = ["0.0.0.0/0"]',
                  new_text='cidr_blocks = ["10.0.0.0/8"]')),
        resp(text("Zawężone.")),
    ])
    r = run_eval.run_agent(case_dir, exp, "claude-opus-5-5", "v2", tmp_path / "out", client)
    assert r["found"] == 1 and r["fixed"] == 1 and r["error"] is None
    assert r["api_calls"] == 3 and r["cost_usd"] > 0
    assert "Częste pułapki" in client.calls[0]["system"]  # prompt v2 naprawdę użyty
