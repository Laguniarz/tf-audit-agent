"""Tryb demo na prawdziwym demo-infra (jeśli leży obok) i raport HTML."""
import shutil
from pathlib import Path

import pytest

from tfaudit.report_html import render_html
from tfaudit.schemas import AuditReport, Finding, FixResult

DEMO_INFRA = Path(__file__).resolve().parents[2] / "demo-infra"


def test_html_escapes_model_text():
    x = Finding(id="F1", kind="security", severity="critical", resource="aws_s3_bucket.a", file="m.tf",
                title_pl="<script>alert(1)</script>", why_it_matters_pl="a & b", proposed_change_pl="x")
    r = AuditReport(tf_dir="x", model="m", findings=[x],
                    fixes=[FixResult(finding_id="F1", status="ready", attempts=1, diff="+<b>x</b>")])
    html = render_html(r, "demo")
    assert "<script>" not in html and "&lt;script&gt;" in html and "a &amp; b" in html
    assert "&lt;b&gt;x&lt;/b&gt;" in html


@pytest.mark.skipif(not DEMO_INFRA.exists() or shutil.which("checkov") is None or shutil.which("terraform") is None,
                    reason="potrzebne demo-infra obok repo, checkov i terraform")
def test_demo_scenario_end_to_end(tmp_path, monkeypatch):
    monkeypatch.setenv("TFAUDIT_DEMO_DELAY", "0")
    monkeypatch.setattr("tfaudit.workspace.WORKDIR", tmp_path / "work")
    from tfaudit import demo
    from tfaudit.agent import Agent

    monkeypatch.setattr(demo, "_DELAY", 0)
    a = Agent(demo.DemoClient(), DEMO_INFRA, model=demo.DEMO_MODEL, use_plan=False, out_dir=tmp_path / "out")
    report = a.run(progress=lambda *_: None)
    status = {f.finding_id: (f.status, f.attempts) for f in report.fixes}
    assert status == {"F1": ("ready", 1), "F2": ("ready", 2), "F3": ("ready", 1), "F4": ("ready", 1),
                      "F5": ("ready", 1), "F6": ("escalated", 1)}
    f5 = next(f for f in report.fixes if f.finding_id == "F5")
    assert f5.monthly_cost_after < f5.monthly_cost_before
