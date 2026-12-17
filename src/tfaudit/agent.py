"""Pętla agenta z autokorektą.

Przepływ:
  1. TRIAGE: skan + koszty + pliki -> jedno wywołanie modelu ze structured output -> lista Finding.
  2. NAPRAWA każdego problemu osobno:
       model używa narzędzi (czyta, edytuje, sprawdza) aż uzna, że skończył
       -> KOD niezależnie weryfikuje wynik (validate, ponowny skan, plan, koszt)
       -> jeśli weryfikacja nie przeszła, jej wynik wraca do modelu i model próbuje znowu
       -> limit prób; potem zmiana jest cofana (status "failed")
  3. Twarde reguły (rules.py) decydują, czy poprawka idzie do PR, czy do człowieka.
  4. Raport JSON, ślad kroków (JSONL) i końcowy diff w runs/<znacznik czasu>/.

Zasada: model może się mylić, a nawet twierdzić, że naprawił, kiedy nie naprawił.
Dlatego o statusie decyduje weryfikacja w kodzie, nie odpowiedź modelu.
"""
from __future__ import annotations

import datetime as dt
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from . import prompts, rules
from .changes import diff_resources
from .config import RUNS_DIR, cost_usd, settings
from .schemas import AuditReport, Finding, FixResult, Kind
from .tools import TOOLS, execute, pricing, scanner, terraform
from .workspace import Workspace, unified_diff

MAX_TOOL_RESULT_CHARS = 20_000
MAX_FILES_CHARS = 60_000
FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2")


class TriageOut(BaseModel):
    findings: list[Finding]


def strict_schema(model: type[BaseModel]) -> dict:
    """Schemat pydantic -> schemat dla structured output: każde pole wymagane, brak dodatkowych."""
    schema = model.model_json_schema()

    def fix(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            node.pop("default", None)
            for v in node.values():
                fix(v)
        elif isinstance(node, list):
            for v in node:
                fix(v)

    fix(schema)
    return schema


@dataclass
class Verification:
    ok: bool
    problems: list[str] = field(default_factory=list)
    diff: str = ""
    plan_summary: str = ""
    changes: list[dict] = field(default_factory=list)
    destructive: list[str] = field(default_factory=list)
    cost_before: float | None = None
    cost_after: float | None = None
    rescan_passed: bool = False


class AgentError(RuntimeError):
    pass


class Agent:
    def __init__(self, client, tf_dir: Path, model: str | None = None, use_plan: bool | None = None,
                 out_dir: Path | None = None, max_findings: int | None = None, prompt: str | None = None):
        self.client = client
        self.model = model or settings.model
        self.use_plan = settings.use_plan if use_plan is None else use_plan
        self.max_findings = max_findings or settings.max_findings
        self.prompt = prompt or prompts.PROMPT_VERSION
        if self.prompt not in prompts.VERSIONS:
            raise ValueError(f"nieznana wersja promptu: {self.prompt}")
        self.ws = Workspace(tf_dir)
        stamp = dt.datetime.now().strftime("%Y%m%dT%H%M%S")
        self.out_dir = out_dir or RUNS_DIR / f"{stamp}-{tf_dir.name}"
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.trace = (self.out_dir / "trace.jsonl").open("a", encoding="utf-8")
        self.report = AuditReport(tf_dir=str(tf_dir), model=self.model, prompt=self.prompt)
        self.tools = [t for t in TOOLS if self.use_plan or t["name"] != "terraform_plan"]
        self.original: dict[str, str] = {}

    # ---------- infrastruktura ----------

    def log(self, event: str, **data: Any) -> None:
        rec = {"t": round(time.time(), 3), "event": event, **data}
        self.trace.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
        self.trace.flush()

    def call(self, system: str, messages: list, tools: list | None = None,
             output_format: dict | None = None, phase: str = "") -> Any:
        output_config: dict[str, Any] = {"effort": settings.effort}
        if output_format:
            output_config["format"] = {"type": "json_schema", "schema": output_format}
        kwargs: dict[str, Any] = {
            "model": self.model, "max_tokens": 16000, "system": system, "messages": messages,
            "output_config": output_config,
            "cache_control": {"type": "ephemeral"},  # historia rośnie w pętli: cache obniża koszt
        }
        if tools:
            kwargs["tools"] = tools
        if self.model in FALLBACK_MODELS:
            # Narzędzie bezpieczeństwa może trafić na filtr "cyber": wtedy API samo powtarza
            # zapytanie na modelu zapasowym zamiast kończyć odmową.
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
        resp = self.client.beta.messages.create(**kwargs)

        u = resp.usage
        cache_read = getattr(u, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(u, "cache_creation_input_tokens", 0) or 0
        self.report.input_tokens += u.input_tokens + cache_read + cache_write
        self.report.output_tokens += u.output_tokens
        # odczyt z cache kosztuje 0,1 ceny wejścia, zapis do cache 1,25 ceny wejścia
        self.report.cost_usd += cost_usd(resp.model, u.input_tokens + int(cache_read * 0.1)
                                         + int(cache_write * 1.25), u.output_tokens)
        self.log("api_call", phase=phase, model=resp.model, stop_reason=resp.stop_reason,
                 input_tokens=u.input_tokens, cache_read=cache_read, output_tokens=u.output_tokens)
        if resp.stop_reason == "refusal":
            raise AgentError(f"model odmówił: {getattr(resp, 'stop_details', None)}")
        return resp

    def current_costs(self) -> dict:
        return pricing.estimate_costs(self.ws.path)

    # ---------- 1. triage ----------

    def triage(self) -> list[Finding]:
        if self.use_plan:
            p = terraform.plan(self.ws.path)
            self.log("baseline_plan", result=p)
            if not p.get("ok"):
                raise AgentError(f"terraform plan nie działa na oryginalnym kodzie: {p.get('error', '')[:500]}")
        scan = scanner.scan(self.ws.path, min_severity="medium")
        costs = self.current_costs()
        files = "\n\n".join(f"# --- {f} ---\n{self.ws.read(f)}" for f in self.ws.tf_files())
        if len(files) > MAX_FILES_CHARS:
            files = files[:MAX_FILES_CHARS] + "\n# [obcięte: za dużo plików]"
        user = (f"<terraform>\n{files}\n</terraform>\n\n"
                f"<scan>\n{json.dumps(scan, ensure_ascii=False, indent=1)}\n</scan>\n\n"
                f"<costs>\n{json.dumps(costs, ensure_ascii=False, indent=1)}\n</costs>")
        system = prompts.triage_system(self.max_findings, self.prompt)
        messages: list = [{"role": "user", "content": user}]
        schema = strict_schema(TriageOut)

        findings: list[Finding] = []
        for attempt in (1, 2):  # nieudana walidacja dostaje jedną drugą szansę
            resp = self.call(system, messages, output_format=schema, phase="triage")
            text = "".join(b.text for b in resp.content if b.type == "text")
            try:
                findings = TriageOut.model_validate_json(text).findings[: self.max_findings]
                break
            except ValidationError as e:
                self.log("triage_invalid", attempt=attempt, error=str(e)[:1000])
                if attempt == 2:
                    raise AgentError(f"triage: niepoprawny JSON po 2 próbach: {e}") from e
                messages += [{"role": "assistant", "content": resp.content},
                             {"role": "user", "content": f"JSON nie przeszedł walidacji: {e}. Popraw."}]

        # Model może wskazać zasób, którego nie ma (halucynacja). Takie problemy odrzucamy.
        known = {i.resource for i in scanner.scan_issues(self.ws.path)} | {
            r["address"] for r in costs.get("resources", [])} | set(costs.get("not_priced", []))
        valid = [f for f in findings if f.resource in known]
        for f in findings:
            if f.resource not in known:
                self.log("triage_unknown_resource", finding=f.model_dump())
        self.report.findings = valid
        self.log("triage_done", findings=[f.model_dump() for f in valid])
        return valid

    # ---------- 2. naprawa ----------

    def _tool_loop(self, system: str, messages: list, finding_id: str, budget: list[int]) -> str:
        """Pętla tool use. budget[0] = ile wywołań API zostało dla tego problemu (wspólne dla prób)."""
        while budget[0] > 0:
            budget[0] -= 1
            resp = self.call(system, messages, tools=self.tools, phase=f"fix:{finding_id}")
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason == "pause_turn":
                continue
            if resp.stop_reason != "tool_use":
                if resp.stop_reason == "max_tokens":
                    raise AgentError("odpowiedź ucięta (max_tokens)")
                return "".join(b.text for b in resp.content if b.type == "text").strip()
            results = []
            for block in (b for b in resp.content if b.type == "tool_use"):
                out, is_error = execute(self.ws, block.name, block.input)
                if len(out) > MAX_TOOL_RESULT_CHARS:
                    out = out[:MAX_TOOL_RESULT_CHARS] + "\n[obcięte]"
                self.log("tool", finding=finding_id, name=block.name, input=block.input,
                         is_error=is_error, result=out[:2000])
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": out, "is_error": is_error})
            messages.append({"role": "user", "content": results})  # wszystkie wyniki w jednej wiadomości
        raise AgentError(f"przekroczony limit {settings.max_agent_steps} wywołań modelu")

    def verify(self, finding: Finding, before: dict[str, str], issues_before: list,
               cost_before: dict) -> Verification:
        after = self.ws.snapshot()
        v = Verification(ok=False, diff=unified_diff(before, after))
        if not v.diff:
            v.problems.append("nie wprowadzono żadnej zmiany w plikach")
            return v

        val = terraform.validate(self.ws.path)
        if not val.get("ok"):
            v.problems.append(f"terraform validate nie przechodzi: {json.dumps(val, ensure_ascii=False)[:1500]}")
            return v

        issues_after = scanner.scan_issues(self.ws.path)
        left = sorted({i.check_id for i in issues_after
                       if i.resource == finding.resource and i.check_id in finding.checkov_ids})
        if left:
            v.problems.append(f"skaner dalej zgłasza dla {finding.resource}: {', '.join(left)}")
        old = {(i.check_id, i.resource) for i in issues_before}
        new = [i for i in issues_after
               if (i.check_id, i.resource) not in old and i.severity in ("critical", "high")]
        if new:
            v.problems.append("zmiana wprowadziła nowe problemy: "
                              + "; ".join(f"{i.check_id} {i.resource} {i.title}" for i in new))
        v.rescan_passed = not left and not new

        if self.use_plan:
            p = terraform.plan(self.ws.path)
            if not p.get("ok"):
                v.problems.append(f"terraform plan nie przechodzi: {p.get('error', '')[:1500]}")
                return v
            v.plan_summary, v.changes, v.destructive = p["summary"], p["changes"], p["destructive"]
        else:
            d = diff_resources(before, after)
            v.changes, v.destructive = d["changes"], d["destructive"]
            v.plan_summary = "bez planu: " + ", ".join(f"{c['action']} {c['address']}" for c in v.changes)

        cost_after = self.current_costs()
        v.cost_before = cost_before.get("total_usd_per_month")
        v.cost_after = cost_after.get("total_usd_per_month")
        if (finding.kind == Kind.COST and v.cost_after is not None and v.cost_before is not None
                and v.cost_after >= v.cost_before):
            v.problems.append(f"koszt nie spadł: {v.cost_before} -> {v.cost_after} USD/mies.")

        v.ok = not v.problems
        return v

    def fix(self, finding: Finding) -> FixResult:
        before = self.ws.snapshot()
        issues_before = scanner.scan_issues(self.ws.path)
        cost_before = self.current_costs()
        system = prompts.fix_system(self.use_plan, self.prompt)
        messages: list = [{"role": "user", "content":
                           f"<finding>\n{finding.model_dump_json(indent=1)}\n</finding>"}]
        budget = [settings.max_agent_steps]
        result = FixResult(finding_id=finding.id, status="failed", attempts=0)
        v: Verification | None = None
        summary = ""

        try:
            for attempt in range(1, settings.max_fix_attempts + 1):
                result.attempts = attempt
                summary = self._tool_loop(system, messages, finding.id, budget)
                terraform.fmt(self.ws.path)  # formatowanie robi kod, nie model: równy diff w PR
                v = self.verify(finding, before, issues_before, cost_before)
                self.log("verify", finding=finding.id, attempt=attempt, ok=v.ok, problems=v.problems)
                if v.ok:
                    break
                messages.append({"role": "user", "content": (
                    "<verification>\nAutomatyczna weryfikacja nie przeszła:\n- "
                    + "\n- ".join(v.problems)
                    + "\n</verification>\nPopraw zmianę i sprawdź ją ponownie narzędziami.")})
        except AgentError as e:
            result.reason_pl = str(e)

        if v is not None:
            result.diff, result.plan_summary, result.rescan_passed = v.diff, v.plan_summary, v.rescan_passed
            result.monthly_cost_before, result.monthly_cost_after = v.cost_before, v.cost_after

        if v is None or not v.ok:
            result.status = "failed"
            result.reason_pl = result.reason_pl or "; ".join(v.problems if v else [])
            self.ws.restore(before)
        else:
            decision = rules.decide(v.changes, v.destructive)
            result.status, result.needs_human = decision.status, decision.needs_human
            if decision.status == "escalated":
                result.reason_pl = decision.reason_pl
                self.ws.restore(before)  # nie wchodzi do PR, zostaje jako propozycja w raporcie
            elif decision.needs_human:
                result.reason_pl = f"{summary}\n\nUwaga: {decision.reason_pl}"
            else:
                result.reason_pl = summary
        if result.status != "ready":
            (self.ws.path / terraform.PLAN_JSON).unlink(missing_ok=True)  # plan opisuje cofniętą zmianę
        self.log("fix_done", result=result.model_dump())
        return result

    # ---------- całość ----------

    def run(self, progress=print) -> AuditReport:
        start = time.time()
        original = self.original = self.ws.snapshot()
        try:
            findings = self.triage()
            progress(f"Znalezione problemy: {len(findings)}")
            for f in findings:
                progress(f"  [{f.severity}] {f.id} {f.title_pl} ({f.resource})")
                r = self.fix(f)
                self.report.fixes.append(r)
                progress(f"      -> {r.status}{' (do przeglądu)' if r.needs_human else ''}, prób: {r.attempts}")
        finally:
            self.report.duration_s = round(time.time() - start, 1)
            self.report.cost_usd = round(self.report.cost_usd, 4)
            (self.out_dir / "final.diff").write_text(unified_diff(original, self.ws.snapshot()),
                                                     encoding="utf-8")
            (self.out_dir / "report.json").write_text(self.report.model_dump_json(indent=2), encoding="utf-8")
            self.log("run_done", duration_s=self.report.duration_s, cost_usd=self.report.cost_usd)
            self.trace.close()
        return self.report


def run_audit(tf_dir: Path, model: str | None = None, demo: bool = False,
              open_pr: bool = False, comment_pr: int | None = None, report_path: Path | None = None) -> AuditReport:
    if demo:
        from .demo import DEMO_MODEL, DemoClient

        agent = Agent(DemoClient(), tf_dir, model=DEMO_MODEL, use_plan=False)
        print("TRYB DEMO: odpowiedzi modelu są nagrane, skan, edycje, validate i koszty działają naprawdę.")
    else:
        import anthropic

        agent = Agent(anthropic.Anthropic(), tf_dir, model=model)
    print(f"Audyt {tf_dir} | model {agent.model} | plan: {'tak' if agent.use_plan else 'nie'}")
    report = agent.run()
    ready = [f for f in report.fixes if f.status == "ready"]
    print(f"\nGotowe do PR: {len(ready)}/{len(report.fixes)} | koszt audytu {report.cost_usd} USD "
          f"| {report.duration_s} s\nWyniki: {agent.out_dir}")

    from .report_html import write_html

    html = write_html(report, report_path or agent.out_dir / "raport.html", tf_dir.name)
    print(f"Raport dla szefa: {html}")

    if open_pr or comment_pr:
        from . import github

        if not settings.github_token:
            raise SystemExit("brak GITHUB_TOKEN w środowisku")
        if comment_pr:
            print("Komentarz:", github.comment_on_pr(tf_dir, report, comment_pr, settings.github_token))
        if open_pr and ready:
            pr = github.open_fix_pr(tf_dir, agent.ws, agent.original, report, settings.github_token)
            print("Szkic PR:", pr["url"])
        elif open_pr:
            print("Brak gotowych poprawek, PR nie powstał.")
    return report
