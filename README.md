# tf-audit-agent

[![CI](https://github.com/Laguniarz/tf-audit-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Laguniarz/tf-audit-agent/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)

**Problem klienta:** firma ma infrastrukturę AWS opisaną w Terraformie, ale nikt nie ma czasu jej
przeglądać. Bucket z danymi klientów był otwarty „na chwilę” dla partnera, skrypt backupu ma
uprawnienia administratora, a serwer dev dla dwóch osób kosztuje tyle co produkcja. Skaner
bezpieczeństwa wyrzuca 44 ostrzeżenia bez priorytetów i nikt ich nie czyta. O kosztach nic nie mówi.

**Rozwiązanie:** agent AI, który sam czyta Terraform, wybiera najważniejsze problemy
bezpieczeństwa i kosztów, pisze poprawki i **sprawdza je narzędziami** (`terraform validate`/`plan`,
ponowny skan, cennik AWS), a potem otwiera **szkic pull requesta** z opisem po ludzku. Nigdy nie
wdraża zmian. Decyzję podejmuje człowiek jednym kliknięciem „Merge”.

**Efekt na repo demo:** 4 krytyczne luki zamknięte, **592 USD/mies. mniej** na rachunku AWS (−33%)
i kolejne 308 USD/mies. czeka na decyzję człowieka, bo wymaga usunięcia danych. Wszystko w jednym PR.

![Demo](demo/demo.gif)

> Uruchom sam, bez klucza API: `tfaudit ../demo-infra --demo`. Odpowiedzi modelu są nagrane,
> a skan, edycje, walidacja i koszty działają naprawdę.

## Jak to działa

```mermaid
flowchart LR
    R[repo z Terraformem] --> C[kopia robocza]
    C --> S[skan: Checkov + reguły tfaudit<br/>koszty: cennik AWS]
    S --> T[triage<br/>Claude, structured output]
    T --> L{dla każdego problemu}
    L --> M[Claude: read → edit → validate → scan → plan]
    M --> V[weryfikacja w KODZIE<br/>validate, ponowny skan, plan, koszt]
    V -- nie przeszło: powód wraca do modelu --> M
    V -- przeszło --> G[twarde reguły<br/>dane? IAM? sieć?]
    G -- ok --> PR[szkic PR + raport HTML]
    G -- utrata danych --> H[decyzja człowieka]
```

1. **Narzędzia zamiast zgadywania.** Agent ma 8 narzędzi (czytanie, edycja, skan, validate, plan,
   koszty, tańsze typy instancji). Nie ma i nigdy nie dostanie `apply` ani `destroy`.
2. **Weryfikacja nie ufa modelowi.** Model może twierdzić, że naprawił. O wyniku decyduje kod:
   skaner przestał zgłaszać problem, nic nowego się nie zepsuło, plan przechodzi, koszt spadł.
   Jeśli nie, konkretny powód wraca do modelu i model próbuje znowu, maksymalnie 3 razy.
3. **Twarde reguły w kodzie, nie w prompcie.** Usunięcie albo odtworzenie bazy czy dysku z danymi
   nigdy nie trafia do PR automatycznie. Zmiany IAM i sieci dostają etykietę „do przeglądu”.
4. **Kwoty liczy kod**, z oficjalnego cennika AWS. Model nie podaje żadnych liczb.
5. **Ślad każdego kroku** w `runs/<czas>/trace.jsonl`, z kosztem tokenów.

## Wyniki ewaluacji

20 celowo zepsutych konfiguracji (`eval/cases`): bezpieczeństwo, koszty, pułapki (np. duża instancja
produkcyjna z uzasadnieniem), próba prompt injection w komentarzu i poprawki, które muszą trafić
do człowieka. Wynik sprawdzają narzędzia, bez oceniania przez model.

| konfiguracja | wykryte | bezpieczeństwo | koszty | poprawki OK | fałszywe alarmy | injection | USD / przypadek |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sam Checkov | 0,63 | 0,86 | 0 | – | 0 | – | 0 |
| Checkov + reguły tfaudit | 0,74 | 1,0 | 0 | – | 0 | – | 0 |
| Haiku 5.5, prompt v1 | <!-- TODO --> | | | | | | |
| Haiku 5.5, prompt v2 | <!-- TODO --> | | | | | | |
| Opus 5.5, prompt v1 | <!-- TODO --> | | | | | | |

<!-- TODO (piszesz Ty): 3-5 zdań wniosków. Co daje AI ponad skaner? Który model wybierasz i dlaczego?
Czy v2 coś zmienił? Gdzie agent się myli? Pełne tabele: eval/RESULTS.md -->

## Uruchomienie

```bash
git clone https://github.com/Laguniarz/tf-audit-agent && git clone https://github.com/Laguniarz/demo-infra
cd tf-audit-agent
make install
.venv/bin/tfaudit ../demo-infra --demo          # bez klucza, za darmo

cp .env.example .env                            # ANTHROPIC_API_KEY (+ GITHUB_TOKEN do PR)
make audit-offline                              # prawdziwy model, bez AWS
AWS_PROFILE=tfaudit-readonly make audit         # z terraform plan (profil tylko do odczytu!)
.venv/bin/tfaudit ../demo-infra --open-pr       # + szkic PR z poprawkami
```

W Dockerze: `docker build -t tfaudit . && docker run --rm -v $PWD/../demo-infra:/infra tfaudit /infra --demo`.

### W GitHub Actions

Workflow [`tfaudit.yml`](https://github.com/Laguniarz/demo-infra/blob/main/.github/workflows/tfaudit.yml)
w repo demo-infra:
- przy każdym PR zmieniającym Terraform agent zostawia **jeden** komentarz-recenzję (aktualizowany),
- w każdy poniedziałek o 7:00 robi pełny audyt i otwiera szkic PR z poprawkami.

Do AWS loguje się przez **OIDC** (krótkotrwałe poświadczenia, zero kluczy w GitHubie), rolą tylko do
odczytu z jawnym zakazem czytania danych: [`deploy/github-oidc`](deploy/github-oidc).

## Koszt

| | |
| --- | --- |
| jeden audyt demo-infra, Opus 5.5 | <!-- TODO: z pierwszego prawdziwego uruchomienia --> |
| jeden przypadek ewaluacji, Haiku / Opus | <!-- TODO: z eval/RESULTS.md --> |
| infrastruktura w AWS | 0 USD (rola IAM i OIDC są bezpłatne, agent działa w GitHub Actions) |

Jak trzymam koszt w ryzach: prompt caching (powtarzana historia pętli kosztuje 10% ceny), wynik
skanera odchudzony z 86 KB do 3,6 KB, limit problemów i kroków, a w CI audyt tylko przy zmianie
plików `.tf` i przerywanie poprzedniego audytu przy nowym commicie.

## Bezpieczeństwo

- Agent pracuje na **kopii** repo i nie ma narzędzia `apply`. `terraform plan` idzie z rolą tylko do odczytu.
- Ścieżki od modelu są sprawdzane: agent nie wyjdzie poza katalog i edytuje tylko `.tf`/`.tfvars`.
- Treść plików to dane. Prompt każe ignorować polecenia z komentarzy, a ewaluacja to sprawdza (przypadek 16).
- Klucz API i token GitHub nie trafiają do podprocesów (terraform, checkov). Jest na to test.
- W CI nie ma `pull_request_target`, więc PR z forka nie dostaje sekretów ani dostępu do AWS.
- Poprawki idą na gałąź `tfaudit/*` jako szkic PR. Nigdy na main.

## Ograniczenia

<!-- TODO (piszesz Ty). Podpowiedzi, o czym pomyśleć:
- ewaluacja: kto napisał przypadki? ile ich jest? czy wyniki są powtarzalne?
- cennik: tylko eu-central-1, On-Demand, kilka typów zasobów
- bez planu eskalacja opiera się na liście atrybutów FORCE_NEW
- jedno repo / jeden katalog Terraform, bez modułów zdalnych
- co z dużym repo (limit 60 tys. znaków w triage)?
-->

## Co zrobiłbym dalej

<!-- TODO (piszesz Ty), np.: Infracost zamiast własnego cennika, więcej regionów, uruchomienie na
publicznych modułach Terraform jako „prawdziwa” ewaluacja, n8n/Slack z powiadomieniem dla szefa,
uczenie się z odrzuconych PR-ów. -->

## Struktura

```
src/tfaudit/
  agent.py        pętla: triage → naprawa → weryfikacja → reguły
  prompts.py      prompty v1 i v2
  rules.py        twarde reguły (co do PR, co do człowieka)
  tools/          scanner (Checkov + reguły), terraform (validate/plan), pricing (cennik AWS)
  workspace.py    kopia robocza, edycja, migawki, diff
  github.py       szkic PR (git worktree) i komentarz-recenzja
  pr_body.py      opis PR; report_html.py: raport dla szefa
  demo.py         nagrany scenariusz do trybu --demo
eval/             20 przypadków, run_eval.py, compare.py, RESULTS.md
deploy/github-oidc/  rola AWS dla GitHub Actions
docs/             objaśnienia kodu etap po etapie
DECISIONS.md      moje decyzje projektowe
```

Projekt powstał w trybie pair programming z Claude. Architekturę, decyzje i wnioski z ewaluacji
opisuję w [DECISIONS.md](DECISIONS.md).
