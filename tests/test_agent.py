"""Testy pętli agenta na fałszywym kliencie. Checkov działa naprawdę, terraform validate jest podmieniony
(w CI nie pobieramy providera AWS), plan wyłączony (use_plan=False)."""
import json
import shutil
from pathlib import Path

import pytest

from tfaudit import agent as agent_mod
from tfaudit.agent import Agent, TriageOut, strict_schema
from tfaudit.config import settings

from .fake_client import FakeClient, resp, text, tool

pytestmark = pytest.mark.skipif(shutil.which("checkov") is None, reason="brak checkov")

TF = '''resource "aws_security_group" "db" {
  name        = "db"
  description = "db"
  ingress {
    description = "Postgres"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_ebs_volume" "old" {
  availability_zone = "eu-central-1a"
  size              = 500
  type              = "io1"
  iops              = 3000
  encrypted         = true
}
'''

SG = {"id": "F1", "kind": "security", "severity": "critical", "resource": "aws_security_group.db",
      "file": "main.tf", "title_pl": "Baza otwarta na internet", "why_it_matters_pl": "Każdy może się łączyć.",
      "checkov_ids": ["TFA_NET_1"], "proposed_change_pl": "Zawęzić dostęp."}
VOL = {"id": "F2", "kind": "cost", "severity": "high", "resource": "aws_ebs_volume.old", "file": "main.tf",
       "title_pl": "Nieużywany dysk io1", "why_it_matters_pl": "Płacimy za nic.", "checkov_ids": [],
       "proposed_change_pl": "Usunąć dysk."}


def triage(*findings):
    return resp(text(json.dumps({"findings": list(findings)})))


@pytest.fixture
def tf_dir(tmp_path: Path, monkeypatch) -> Path:
    d = tmp_path / "infra"
    d.mkdir()
    (d / "main.tf").write_text(TF)
    monkeypatch.setattr(agent_mod, "RUNS_DIR", tmp_path / "runs")
    monkeypatch.setattr("tfaudit.workspace.WORKDIR", tmp_path / "work")
    monkeypatch.setattr(agent_mod.terraform, "validate", lambda _d: {"ok": True, "errors": []})
    return d


def make(tf_dir, script):
    client = FakeClient(script)
    a = Agent(client, tf_dir, use_plan=False, out_dir=tf_dir.parent / "out")
    a.ws.path.parent.mkdir(parents=True, exist_ok=True)
    return a, client


def test_strict_schema_requires_everything():
    s = strict_schema(TriageOut)
    finding = s["$defs"]["Finding"]
    assert finding["additionalProperties"] is False
    assert set(finding["required"]) == set(finding["properties"])
    assert "default" not in json.dumps(s)


def test_self_correction_after_failed_verification(tf_dir):
    a, client = make(tf_dir, [
        triage(SG),
        # próba 1: model zmienia tylko opis i twierdzi, że naprawił
        resp(tool("t1", "edit_file", path="main.tf", old_text='description = "Postgres"',
                  new_text='description = "Postgres (fixed)"')),
        resp(text("Naprawione.")),
        # próba 2: po informacji z weryfikacji zawęża dostęp
        resp(tool("t2", "edit_file", path="main.tf", old_text='cidr_blocks = ["0.0.0.0/0"]',
                  new_text="cidr_blocks = var.db_allowed_cidrs"),
             tool("t3", "edit_file", path="main.tf", old_text='resource "aws_ebs_volume" "old" {',
                  new_text='variable "db_allowed_cidrs" {\n  type    = list(string)\n'
                           '  default = ["10.0.0.0/8"]\n}\n\nresource "aws_ebs_volume" "old" {')),
        resp(text("Dostęp do Postgresa ograniczony do sieci prywatnej.")),
    ])
    report = a.run(progress=lambda *_: None)
    fix = report.fixes[0]
    assert fix.status == "ready" and fix.attempts == 2 and fix.rescan_passed
    assert fix.needs_human  # security group -> zawsze przegląd człowieka
    feedback = client.calls[3]["messages"][-1]["content"]
    assert "TFA_NET_1" in feedback  # model dostał konkretny powód porażki
    final = (a.out_dir / "final.diff").read_text()
    assert "var.db_allowed_cidrs" in final and "(fixed)" in final
    assert report.cost_usd > 0 and (a.out_dir / "trace.jsonl").exists()


def test_deleting_data_volume_is_escalated_and_reverted(tf_dir):
    old_block = TF[TF.index('resource "aws_ebs_volume"'):]
    a, _ = make(tf_dir, [
        triage(VOL),
        resp(tool("t1", "edit_file", path="main.tf", old_text=old_block, new_text="")),
        resp(text("Usunąłem nieużywany dysk.")),
    ])
    report = a.run(progress=lambda *_: None)
    fix = report.fixes[0]
    assert fix.status == "escalated" and fix.needs_human
    assert fix.monthly_cost_after < fix.monthly_cost_before
    assert "-resource \"aws_ebs_volume\" \"old\"" in fix.diff  # propozycja zostaje w raporcie
    assert (a.out_dir / "final.diff").read_text() == ""  # ale nie trafia do PR
    assert "aws_ebs_volume" in a.ws.read("main.tf")


def test_gives_up_after_max_attempts_and_reverts(tf_dir):
    script = [triage(SG)] + [resp(text("Nic nie trzeba zmieniać."))] * settings.max_fix_attempts
    a, client = make(tf_dir, script)
    report = a.run(progress=lambda *_: None)
    fix = report.fixes[0]
    assert fix.status == "failed" and fix.attempts == settings.max_fix_attempts
    assert "nie wprowadzono" in fix.reason_pl
    assert len(client.calls) == 1 + settings.max_fix_attempts


def test_hallucinated_resource_is_dropped(tf_dir):
    ghost = {**SG, "id": "F9", "resource": "aws_instance.nie_istnieje"}
    a, _ = make(tf_dir, [triage(ghost)])
    report = a.run(progress=lambda *_: None)
    assert report.findings == [] and report.fixes == []


def test_tool_error_goes_back_to_model(tf_dir):
    a, client = make(tf_dir, [
        triage(SG),
        resp(tool("t1", "edit_file", path="main.tf", old_text="NIE MA TAKIEGO TEKSTU", new_text="x")),
        resp(tool("t2", "edit_file", path="main.tf", old_text='cidr_blocks = ["0.0.0.0/0"]',
                  new_text='cidr_blocks = ["10.0.0.0/8"]')),
        resp(text("Zawężone do 10.0.0.0/8.")),
    ])
    report = a.run(progress=lambda *_: None)
    tool_result = client.calls[2]["messages"][-1]["content"][0]
    assert tool_result["is_error"] is True and "0 razy" in tool_result["content"]
    assert report.fixes[0].status == "ready"
