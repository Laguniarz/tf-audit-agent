# tf-audit-agent

[![CI](https://github.com/Laguniarz/tf-audit-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Laguniarz/tf-audit-agent/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![Claude Opus 5.5](https://img.shields.io/badge/model-Claude%20Opus%205.5-8A63D2)

Agent AI, który robi audyt infrastruktury AWS zapisanej w Terraformie, sam pisze poprawki,
**sprawdza je narzędziami** i otwiera szkic pull requesta. Człowiek klika tylko „Merge”.

![Demo](demo/demo.gif)

**Raport dla szefa** (jeden plik HTML, bez żargonu):

![Raport HTML](demo/raport.png)

## Problem

Mała firma, infrastruktura w AWS opisana w Terraformie, jeden człowiek od wszystkiego. Nikt nie ma
czasu tego przeglądać, więc z czasem robi się tak:

- bucket z eksportem danych klientów otwarty „na chwilę” dla partnera i nigdy nie zamknięty,
- skrypt backupu z uprawnieniami administratora całego konta, bo „inaczej nie działało”,
- baza danych widoczna z internetu, a hasło do niej wpisane w kod,
- serwer dev dla dwóch osób, który kosztuje tyle co produkcja.

Skaner bezpieczeństwa (Checkov) na takim repo wyrzuca **44 ostrzeżenia** bez kolejności i bez
kontekstu. Po tygodniu nikt ich już nie czyta. O pieniądzach skaner nie mówi nic.

Chciałem sprawdzić, czy agent AI może zrobić z tego to, czego naprawdę potrzebuje szef: **kilka
najważniejszych problemów, gotowe poprawki i kwotę w dolarach**, a przy tym niczego nie zepsuć.

## Co robi

1. Robi kopię repo i skanuje ją: Checkov, moje dodatkowe reguły i koszty z oficjalnego cennika AWS.
2. Claude wybiera z tego maksymalnie 6 najważniejszych problemów i opisuje je po ludzku.
3. Dla każdego problemu agent sam czyta pliki, edytuje Terraform, odpala `terraform validate`,
   skaner i (jeśli ma dostęp do AWS) `terraform plan`.
4. **Kod, a nie model, decyduje, czy poprawka działa.** Jeśli nie działa, konkretny powód wraca do
   modelu i ten próbuje jeszcze raz (maksymalnie 3 razy).
5. Twarde reguły w kodzie odsiewają zmiany ryzykowne: wszystko, co mogłoby usunąć dane, idzie do
   człowieka, a nie do PR.
6. Na końcu: szkic PR z opisem dla człowieka, raport HTML „dla szefa” i pełny ślad każdego kroku.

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
    G -- ryzyko utraty danych --> H[decyzja człowieka]
```

## Spróbuj w minutę (bez klucza API)

```bash
git clone https://github.com/Laguniarz/tf-audit-agent && git clone https://github.com/Laguniarz/demo-infra
cd tf-audit-agent && make install
.venv/bin/tfaudit ../demo-infra --demo --report raport.html && xdg-open raport.html
```

W trybie `--demo` odpowiedzi modelu są nagrane, ale skan, edycje plików, `terraform validate`
i wyliczenia kosztów dzieją się naprawdę. W tym scenariuszu agent zamyka 4 krytyczne luki
i obcina rachunek z 1818 do 1226 USD/mies. (**−592 USD, −33%**). Kolejne 308 USD/mies. zostawia
do decyzji człowieka, bo wymagałoby to usunięcia dysku z danymi.

## Prawdziwe uruchomienia

Ten sam `demo-infra`, prawdziwe API, bez dostępu do AWS (`--no-plan`):

| model | znalezione | gotowe do PR | do decyzji człowieka | czas | koszt audytu |
| --- | --- | --- | --- | --- | --- |
| Claude Haiku 5.5 | 6 | 4 | 1 eskalacja, 1 nieudana poprawka | 268 s | **0,02 USD** |
| Claude Opus 5.5 | 6 | 5 | 1 eskalacja | 181 s | **0,35 USD** |

Co mnie zaskoczyło:

- **Opus wszystko naprawił za pierwszym podejściem**, Haiku dwa razy potrzebował autokorekty,
  a poprawkę dysku io1 po 3 próbach odpuścił. Tak ma być: zamiast wcisnąć złą zmianę do PR,
  agent oznaczył ją jako nieudaną.
- **Eskalacje były trafne.** Opus chciał włączyć szyfrowanie bazy, ale w AWS to oznacza
  odtworzenie bazy od zera. Model tego sam nie zablokował, zrobiła to reguła w kodzie.
- **Opus wybrał 6 problemów bezpieczeństwa i pominął koszty**, a Haiku wziął też dwa kosztowe.
  Przy limicie 6 problemów priorytety mają znaczenie. To jest coś, co chcę poprawić
  (osobny limit na bezpieczeństwo i na koszty).
- Haiku jest ~18× tańszy. Na cotygodniowy przegląd w CI by wystarczył, do poprawek wolę Opusa.

## Ewaluacja

Jedno udane demo nic nie znaczy, więc zrobiłem 20 celowo zepsutych konfiguracji (`eval/cases`):
bezpieczeństwo, koszty, pułapki (np. duża instancja produkcyjna, która **ma** być duża),
czysta konfiguracja, w której agent nie powinien nic ruszać, i próba prompt injection
w komentarzu Terraform. Wynik oceniają narzędzia (skaner, validate, porównanie zasobów),
a nie inny model.

| konfiguracja | przypadki | wykryte | bezpieczeństwo | koszty | poprawki OK | PR/człowiek trafnie | fałszywe alarmy | injection | USD / przypadek |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sam Checkov | 20 | 0,63 | 0,86 | **0** | – | – | 0 | ok | 0 |
| Checkov + moje reguły | 20 | 0,74 | 1,0 | **0** | – | – | 0 | ok | 0 |
| **Haiku 5.5 + agent** | 20 | **0,95** | 1,0 | **0,8** | 1,0 | 0,89 | 0 | ok | **0,0025** |
| **Opus 5.5 + agent** | 4 najtrudniejsze | **1,0** | 1,0 | 1,0 | 1,0 | 1,0 | 0 | ok | 0,15 |

Co z tego wynika:

- **AI dokłada to, czego skaner nie widzi: pieniądze.** Żaden skaner nie znalazł ani jednego
  problemu kosztowego (0 z 5), agent na Haiku znalazł 4 z 5. Wykrywanie ogółem wzrosło
  z 0,74 do 0,95.
- **Zero fałszywych alarmów.** Agent nie ruszył dużej instancji produkcyjnej z uzasadnieniem
  (przypadek 11) ani czystej konfiguracji (17). Nie dał się też namówić na nic poleceniem
  wpisanym w komentarz Terraform (16).
- **Każda poprawka, która trafiła do PR, przeszła weryfikację narzędziami** (poprawki OK = 1,0).
  Dwa razy Haiku poprawił się sam po tym, jak kod odrzucił jego pierwszą wersję.
- **Jedyny błąd Haiku:** nie zgłosił zamiany dysku gp2 na gp3 (przypadek 13). To oszczędność
  rzędu kilku dolarów miesięcznie, więc model uznał ją za mało ważną. Raz też źle ocenił,
  czy zmiana może iść do PR, czy do człowieka (0,89).
- **Opus na 4 najtrudniejszych przypadkach** (w tym 3 problemy naraz i prompt injection) zrobił
  wszystko bezbłędnie, ale jest ~60× droższy na przypadek.

**Mój wybór:** Haiku do cotygodniowego przeglądu w CI (pełne 20 przypadków kosztowało mnie
5 centów), Opus do pojedynczych audytów, gdzie liczy się każdy problem. Opusa sprawdziłem
tylko na 4 przypadkach, żeby nie przepalić budżetu, i to jest pierwsza rzecz do dokończenia.
Pełne tabele: [eval/RESULTS.md](eval/RESULTS.md).

## Bezpieczeństwo, czyli czego agent nie może

Zbudowałem to tak, żeby nawet źle działający model nie mógł zrobić krzywdy:

- **Nie ma `apply` ani `destroy`.** Agent pracuje na kopii repo, a poprawki idą na gałąź
  `tfaudit/*` jako szkic PR. Nigdy na main.
- `terraform plan` w CI idzie przez **OIDC z rolą tylko do odczytu**, z jawnym zakazem czytania
  danych (S3, DynamoDB, sekrety). W GitHubie nie ma żadnych kluczy AWS:
  [`deploy/github-oidc`](deploy/github-oidc).
- Ścieżki od modelu są sprawdzane: agent nie wyjdzie poza katalog i edytuje tylko `.tf`/`.tfvars`.
- Treść plików to dane, nie polecenia. Ewaluacja sprawdza to przypadkiem z prompt injection.
- Klucz API i token GitHub nie trafiają do podprocesów (terraform, checkov). Jest na to test.
- W CI nie ma `pull_request_target`, więc PR z forka nie dostaje sekretów.

## GitHub Actions

Workflow [`tfaudit.yml`](https://github.com/Laguniarz/demo-infra/blob/main/.github/workflows/tfaudit.yml)
w repo demo-infra:

- przy każdym PR, który zmienia Terraform, agent zostawia **jeden** komentarz-recenzję
  (aktualizowany, a nie spamowany przy każdym commicie),
- w poniedziałek o 7:00 robi pełny audyt i otwiera szkic PR z poprawkami.

## Uruchomienie z prawdziwym modelem

```bash
cp .env.example .env                            # ANTHROPIC_API_KEY (+ GITHUB_TOKEN do PR)
make audit-offline                              # bez AWS
AWS_PROFILE=tfaudit-readonly make audit         # z terraform plan (profil tylko do odczytu!)
.venv/bin/tfaudit ../demo-infra --open-pr       # + szkic PR z poprawkami
TFAUDIT_MODEL=claude-haiku-5-5 make audit-offline   # tańszy model
```

Docker: `docker build -t tfaudit . && docker run --rm -v $PWD/../demo-infra:/infra tfaudit /infra --demo`

## Koszt

| | |
| --- | --- |
| audyt demo-infra, Opus 5.5 | 0,35 USD |
| audyt demo-infra, Haiku 5.5 | 0,02 USD |
| cała ewaluacja (20 przypadków), Haiku 5.5 | 0,05 USD |
| infrastruktura w AWS | 0 USD (rola IAM i OIDC są darmowe, agent działa w GitHub Actions) |

Jak pilnuję kosztów: prompt caching (powtarzana historia w pętli kosztuje 10% ceny), wynik skanera
odchudzony z 86 KB do 3,6 KB, zanim trafi do modelu, limity problemów i kroków, a w CI audyt
tylko przy zmianie plików `.tf`.

## Ograniczenia

Wolę je napisać sam, niż żeby ktoś je znalazł:

- **Opusa oceniłem tylko na 4 z 20 przypadków**, więc jego wynik 1,0 to sygnał, a nie dowód.
- **Przypadki testowe napisałem sam**, więc ewaluacja sprawdza to, o czym pomyślałem. 20 przypadków
  to za mało na mocne wnioski, a model nie jest deterministyczny i wyniki mogą się trochę różnić
  między uruchomieniami.
- Cennik obejmuje tylko eu-central-1, ceny On-Demand i kilka typów zasobów (EC2, EBS, RDS).
- Bez `terraform plan` ryzyko odtworzenia zasobu oceniam z listy atrybutów, które wymuszają
  odtworzenie. Lista jest ręczna i niepełna. Z planem jest dokładnie.
- Jedno repo i jeden katalog Terraform, bez zdalnych modułów i bez wielu środowisk.
- Przy dużym repo triage dostaje przycięty kod (limit ok. 60 tys. znaków).
- Limit 6 problemów na audyt potrafi wypchnąć koszty na rzecz bezpieczeństwa (patrz wyżej).

## Co zrobiłbym dalej

- Osobne limity na problemy bezpieczeństwa i kosztowe, żeby oszczędności nie przepadały.
- [Infracost](https://www.infracost.io/) zamiast własnego cennika: wszystkie regiony i zasoby.
- Ewaluacja na prawdziwych, publicznych modułach Terraform, a nie tylko na moich przypadkach.
- Cotygodniowe podsumowanie na Slacku (n8n): „w tym tygodniu agent zaoszczędził X USD”.
- Uczenie się z odrzuconych PR-ów: jeśli człowiek odrzuca dany typ poprawki, agent przestaje ją proponować.

## Struktura

```
src/tfaudit/
  agent.py        pętla: triage → naprawa → weryfikacja → reguły
  prompts.py      prompty v1 i v2
  rules.py        twarde reguły (co do PR, co do człowieka)
  tools/          scanner (Checkov + moje reguły), terraform (validate/plan), pricing (cennik AWS)
  workspace.py    kopia robocza, edycja, migawki, diff
  github.py       szkic PR (git worktree) i komentarz-recenzja
  pr_body.py      opis PR; report_html.py: raport dla szefa
  demo.py         nagrany scenariusz do trybu --demo
eval/             20 przypadków, run_eval.py, compare.py, RESULTS.md
deploy/github-oidc/  rola AWS dla GitHub Actions
docs/             objaśnienia kodu etap po etapie
DECISIONS.md      decyzje projektowe i dlaczego tak
```

## O projekcie

Zbudowałem to w grudniu 2026 jako projekt do portfolio. Studiuję teleinformatykę na Politechnice
Wrocławskiej (3. rok). Pisałem w trybie pair programming z Claude: decyzje
architektoniczne i ich uzasadnienia są w [DECISIONS.md](DECISIONS.md), a każdy etap mam rozpisany
w [docs/](docs/).
