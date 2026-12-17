"""Testy integracji z GitHubem: prawdziwy git na lokalnych repo, API GitHuba podmienione."""
import shutil
import subprocess

import pytest

from tfaudit import github
from tfaudit.pr_body import MARKER, headline, pr_title, render
from tfaudit.schemas import AuditReport, Finding, FixResult
from tfaudit.workspace import Workspace

F1 = Finding(id="F1", kind="security", severity="critical", resource="aws_security_group.app", file="main.tf",
             title_pl="Postgres otwarty na internet", why_it_matters_pl="Każdy może próbować się zalogować.",
             checkov_ids=["TFA_NET_1"], proposed_change_pl="Zawęzić dostęp.")
F2 = Finding(id="F2", kind="cost", severity="high", resource="aws_instance.app", file="main.tf",
             title_pl="Za duża instancja dev", why_it_matters_pl="Płacimy 4x za dużo.",
             proposed_change_pl="Zmniejszyć do m5.xlarge.")
F3 = Finding(id="F3", kind="cost", severity="high", resource="aws_ebs_volume.old", file="main.tf",
             title_pl="Nieużywany dysk", why_it_matters_pl="Płacimy za nic.", proposed_change_pl="Usunąć.")
REPORT = AuditReport(
    tf_dir="x", model="claude-opus-5-5", findings=[F1, F2, F3], cost_usd=0.83, duration_s=95,
    fixes=[
        FixResult(finding_id="F1", status="ready", attempts=2, needs_human=True, rescan_passed=True,
                  reason_pl="Ograniczyłem dostęp do sieci 10.0.0.0/8.", diff="-a\n+b\n"),
        FixResult(finding_id="F2", status="ready", attempts=1, rescan_passed=True,
                  monthly_cost_before=1000.0, monthly_cost_after=497.0, reason_pl="m5.xlarge"),
        FixResult(finding_id="F3", status="escalated", attempts=1, needs_human=True,
                  monthly_cost_before=497.0, monthly_cost_after=188.5, reason_pl="usuwa dysk z danymi",
                  diff="-resource \"aws_ebs_volume\" \"old\" {\n"),
    ],
)


def test_headline_and_title():
    h = headline(REPORT)
    assert h == {"found": 3, "fixed": 2, "critical_fixed": 1, "saving": 503.0,
                 "potential_saving": 308.5, "review": 1}
    assert pr_title(REPORT) == "tfaudit: 2 poprawek bezpieczeństwa i kosztów, -503,00 USD/mies."


def test_render_pr_body():
    body = render(REPORT)
    assert body.startswith(MARKER)
    assert "503,00 USD/mies." in body and "308,50" in body
    assert "(do przeglądu)" in body
    assert "Dlaczego nie ma tego w PR" in body and "```diff" in body  # eskalacja z propozycją
    assert "nigdy nie wykonuje `terraform apply`" in body


@pytest.mark.parametrize("url", ["https://github.com/Laguniarz/demo-infra.git",
                                 "git@github.com:Laguniarz/demo-infra.git",
                                 "https://github.com/Laguniarz/demo-infra"])
def test_parse_remote(url):
    assert github.parse_remote(url) == ("Laguniarz", "demo-infra")


class FakeResp:
    def __init__(self, status, data):
        self.status_code, self._data, self.text = status, data, str(data)

    def json(self):
        return self._data


class FakeSession:
    def __init__(self, comments=()):
        self.headers, self.calls, self.comments = {}, [], list(comments)

    def request(self, method, url, **kw):
        self.calls.append((method, url.split("/demo-infra")[1], kw.get("json")))
        if method == "GET":
            return FakeResp(200, self.comments)
        if url.endswith("/pulls"):
            return FakeResp(201, {"number": 7, "html_url": "https://github.com/x/pull/7"})
        return FakeResp(200, {"html_url": "https://github.com/x/c/1"})


def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    if shutil.which("git") is None:
        pytest.skip("brak git")
    monkeypatch.setattr("tfaudit.workspace.WORKDIR", tmp_path / "work")
    origin = tmp_path / "origin.git"
    _git("init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    clone = tmp_path / "clone"
    _git("clone", str(origin), str(clone), cwd=tmp_path)
    (clone / "infra").mkdir()
    (clone / "infra" / "main.tf").write_text('resource "aws_instance" "app" {\n  instance_type = "m5.4xlarge"\n}\n')
    _git("add", ".", cwd=clone)
    _git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-m", "init", cwd=clone)
    _git("push", "origin", "main", cwd=clone)
    _git("remote", "set-url", "origin", str(origin), cwd=clone)
    return origin, clone


def test_push_fix_branch_uses_worktree_and_never_touches_main(repo, monkeypatch):
    origin, clone = repo
    tf_dir = clone / "infra"
    ws = Workspace(tf_dir)
    original = ws.snapshot()
    ws.edit("main.tf", '"m5.4xlarge"', '"m5.xlarge"')

    branch, base = github.push_fix_branch(tf_dir, ws, original, REPORT)
    assert base == "main" and branch.startswith("tfaudit/")
    shown = subprocess.run(["git", "show", f"{branch}:infra/main.tf"], cwd=origin,
                           capture_output=True, text=True, check=True).stdout
    assert "m5.xlarge" in shown
    main = subprocess.run(["git", "show", "main:infra/main.tf"], cwd=origin,
                          capture_output=True, text=True, check=True).stdout
    assert "m5.4xlarge" in main  # main nietknięty
    assert "m5.4xlarge" in (tf_dir / "main.tf").read_text()  # Twoja kopia też
    head = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=clone,
                          capture_output=True, text=True, check=True).stdout.strip()
    assert head == "main"


def test_refuses_when_uncommitted_changes(repo):
    _, clone = repo
    tf_dir = clone / "infra"
    (tf_dir / "main.tf").write_text("# moja zmiana\n")
    ws = Workspace(tf_dir)
    original = {"main.tf": "x"}
    with pytest.raises(github.GitHubError, match="niezacommitowane"):
        github.push_fix_branch(tf_dir, ws, original, REPORT)


def test_open_fix_pr_is_draft_with_labels(repo, monkeypatch):
    _, clone = repo
    tf_dir = clone / "infra"
    monkeypatch.setattr(github, "repo_of", lambda _d: ("Laguniarz", "demo-infra"))
    ws = Workspace(tf_dir)
    original = ws.snapshot()
    ws.edit("main.tf", '"m5.4xlarge"', '"m5.xlarge"')
    s = FakeSession()
    pr = github.open_fix_pr(tf_dir, ws, original, REPORT, "tok", session=s)
    assert pr["number"] == 7
    method, path, body = s.calls[0]
    assert (method, path) == ("POST", "/pulls") and body["draft"] is True and body["base"] == "main"
    assert s.calls[1][2] == {"labels": ["tfaudit", "needs-security-review"]}
    assert s.headers["Authorization"] == "Bearer tok"


def test_comment_is_updated_not_duplicated():
    s = FakeSession(comments=[{"id": 1, "body": "inny"}, {"id": 42, "body": f"{MARKER}\nstary"}])
    github.GitHub("tok", "Laguniarz", "demo-infra", session=s).upsert_comment(5, "nowy")
    assert s.calls[-1][:2] == ("PATCH", "/issues/comments/42")
    s2 = FakeSession(comments=[])
    github.GitHub("tok", "Laguniarz", "demo-infra", session=s2).upsert_comment(5, "nowy")
    assert s2.calls[-1][:2] == ("POST", "/issues/5/comments")
