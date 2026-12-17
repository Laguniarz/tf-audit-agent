"""Integracja z GitHubem: szkic PR z poprawkami i komentarz-recenzja przy istniejącym PR.

Bezpieczeństwo:
- Poprawki trafiają zawsze na nową gałąź tfaudit/<czas>, nigdy na main. PR jest szkicem (draft).
- Gałąź powstaje w osobnym `git worktree`, więc Twoja kopia repo i bieżąca gałąź nie są ruszane.
- Commitujemy tylko pliki .tf/.tfvars zmienione przez agenta.
- Token: w Actions GITHUB_TOKEN z uprawnieniami z workflow, lokalnie fine-grained token
  tylko do repo demo-infra (Contents RW, Pull requests RW).
"""
from __future__ import annotations

import datetime as dt
import re
import shutil
import tempfile
from pathlib import Path

import requests

from .pr_body import MARKER, pr_title, render
from .schemas import AuditReport
from .shell import run
from .workspace import Workspace

API = "https://api.github.com"
_REMOTE_RE = re.compile(r"github\.com[:/](?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?/?$")
BOT = ("tf-audit-agent", "tf-audit-agent@users.noreply.github.com")


class GitHubError(RuntimeError):
    pass


def _git(args: list[str], cwd: Path) -> str:
    res = run(["git", *args], cwd=cwd, timeout=120)
    if not res.ok:
        raise GitHubError(f"git {' '.join(args)}: {res.stderr.strip()[-500:]}")
    return res.stdout.strip()


def parse_remote(url: str) -> tuple[str, str]:
    m = _REMOTE_RE.search(url.strip())
    if not m:
        raise GitHubError(f"to nie wygląda na repo GitHuba: {url}")
    return m["owner"], m["repo"]


def repo_of(repo_dir: Path) -> tuple[str, str]:
    return parse_remote(_git(["remote", "get-url", "origin"], repo_dir))


class GitHub:
    def __init__(self, token: str, owner: str, repo: str, session: requests.Session | None = None):
        self.owner, self.repo = owner, repo
        self.http = session or requests.Session()
        self.http.headers.update({
            "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "tf-audit-agent",
        })

    def _req(self, method: str, path: str, **kw) -> requests.Response:
        r = self.http.request(method, f"{API}/repos/{self.owner}/{self.repo}{path}", timeout=30, **kw)
        if r.status_code >= 400:
            raise GitHubError(f"GitHub {method} {path}: {r.status_code} {r.text[:300]}")
        return r

    def create_pr(self, head: str, base: str, title: str, body: str) -> dict:
        pr = self._req("POST", "/pulls", json={"title": title, "head": head, "base": base,
                                                "body": body, "draft": True}).json()
        return {"number": pr["number"], "url": pr["html_url"]}

    def add_labels(self, number: int, labels: list[str]) -> None:
        try:
            self._req("POST", f"/issues/{number}/labels", json={"labels": labels})
        except GitHubError:
            pass  # etykiety to dodatek; brak uprawnień nie może zatrzymać PR

    def upsert_comment(self, number: int, body: str) -> str:
        """Jeden komentarz na PR: przy kolejnym uruchomieniu aktualizujemy go zamiast dodawać nowy."""
        page = 1
        while True:
            comments = self._req("GET", f"/issues/{number}/comments",
                                 params={"per_page": 100, "page": page}).json()
            for c in comments:
                if MARKER in (c.get("body") or ""):
                    return self._req("PATCH", f"/issues/comments/{c['id']}", json={"body": body}).json()["html_url"]
            if len(comments) < 100:
                break
            page += 1
        return self._req("POST", f"/issues/{number}/comments", json={"body": body}).json()["html_url"]


def push_fix_branch(tf_dir: Path, ws: Workspace, original: dict[str, str], report: AuditReport,
                    remote: str = "origin") -> tuple[str, str]:
    """Tworzy gałąź z poprawkami w osobnym worktree i wypycha ją. Zwraca (gałąź, gałąź bazowa)."""
    after = ws.snapshot()
    changed = sorted(f for f, text in after.items() if original.get(f) != text)
    removed = sorted(set(original) - set(after))
    if not changed and not removed:
        raise GitHubError("brak gotowych poprawek: nie ma czego wysłać")

    root = Path(_git(["rev-parse", "--show-toplevel"], tf_dir)).resolve()
    prefix = tf_dir.resolve().relative_to(root)  # gdy Terraform leży w podkatalogu repo
    if _git(["status", "--porcelain", "--", "."], tf_dir):
        # agent pracował na kopii z niezacommitowanymi zmianami; nie wolno ich wypchnąć cudzym commitem
        raise GitHubError("w katalogu z Terraformem są niezacommitowane zmiany; zacommituj je albo cofnij")

    base = _git(["rev-parse", "--abbrev-ref", "HEAD"], root)
    if base == "HEAD":  # odłączony HEAD (np. checkout konkretnego commita)
        raise GitHubError("odłączony HEAD: przełącz się na gałąź, do której ma trafić PR")
    branch = "tfaudit/" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")

    tmp = Path(tempfile.mkdtemp(prefix="tfaudit-wt-"))
    wt = tmp / "wt"
    _git(["worktree", "add", "-b", branch, str(wt), "HEAD"], root)
    try:
        paths = [str(prefix / f) for f in [*changed, *removed]]
        for f in changed:
            dst = wt / prefix / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ws.path / f, dst)
        for f in removed:
            (wt / prefix / f).unlink(missing_ok=True)
        _git(["add", "-A", "--", *paths], wt)
        ready = {f.finding_id for f in report.fixes if f.status == "ready"}
        msg = f"tfaudit: {len(ready)} poprawek bezpieczeństwa i kosztów\n\n" + "\n".join(
            f"- {x.id}: {x.title_pl}" for x in report.findings if x.id in ready)
        _git(["-c", f"user.name={BOT[0]}", "-c", f"user.email={BOT[1]}", "commit", "-m", msg], wt)
        _git(["push", "-u", remote, branch], wt)
    finally:
        run(["git", "worktree", "remove", "--force", str(wt)], cwd=root)
        shutil.rmtree(tmp, ignore_errors=True)
    return branch, base


def open_fix_pr(tf_dir: Path, ws: Workspace, original: dict[str, str], report: AuditReport,
                token: str, session: requests.Session | None = None) -> dict:
    owner, repo = repo_of(tf_dir)
    branch, base = push_fix_branch(tf_dir, ws, original, report)
    gh = GitHub(token, owner, repo, session)
    pr = gh.create_pr(branch, base, pr_title(report), render(report, mode="pr"))
    labels = ["tfaudit"]
    if any(f.needs_human for f in report.fixes if f.status == "ready"):
        labels.append("needs-security-review")
    gh.add_labels(pr["number"], labels)
    return pr


def comment_on_pr(tf_dir: Path, report: AuditReport, number: int, token: str,
                  session: requests.Session | None = None) -> str:
    owner, repo = repo_of(tf_dir)
    return GitHub(token, owner, repo, session).upsert_comment(number, render(report, mode="comment"))
