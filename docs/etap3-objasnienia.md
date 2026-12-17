# Etap 3: PR na GitHubie i GitHub Action. Objaśnienia

Miejsca ważne na rozmowę są oznaczone **[rozmowa]**.

## Co powstało

1. `tfaudit ../demo-infra --open-pr`: audyt, a potem **szkic PR** z poprawkami na nowej gałęzi.
2. `tfaudit . --comment-pr 12`: audyt i **jeden komentarz-recenzja** w PR nr 12. Przy kolejnym
   uruchomieniu komentarz jest aktualizowany, a nie dublowany.
3. Workflow `demo-infra/.github/workflows/tfaudit.yml`: recenzja przy każdym PR zmieniającym
   Terraform oraz audyt z PR-em w każdy poniedziałek o 7:00 i na żądanie.
4. `deploy/github-oidc/`: Terraform tworzący rolę AWS dla GitHub Actions **bez kluczy dostępowych**.

**[rozmowa, „wow” dla HR]** Rekruter klika link do PR i widzi po polsku: „2 krytyczne luki
zamknięte, 503 USD/mies. mniej na rachunku AWS, 308 USD/mies. czeka na Twoją decyzję”, a pod
spodem tabelę i wyjaśnienie każdej zmiany dla szefa. Nie musi czytać kodu.

## Alternatywy (zapisz w DECISIONS.md)

- **Szkic PR** (wybrane) kontra commit prosto na main kontra tylko raport.
  PR to naturalne miejsce na decyzję człowieka: review, komentarze, merge jednym kliknięciem.
  Commit na main omija człowieka, a sam raport zmusza kogoś do ręcznego przepisania poprawek.
- **OIDC** (wybrane) kontra klucze dostępowe IAM w sekretach GitHuba.
  Klucze żyją, dopóki ktoś ich nie usunie, i mogą wyciec z logów. OIDC daje poświadczenia na
  1 godzinę i tylko dla wskazanego repo. To jest standard w firmach.
- **`git` + REST API** (wybrane) kontra `gh` CLI kontra biblioteka PyGithub.
  `git` jest wszędzie, a REST to 3 proste wywołania. Nie dokładamy zależności.

## `pr_body.py`

- `MARKER` (`<!-- tfaudit-report -->`): niewidoczny w GitHubie znacznik, po którym agent
  rozpoznaje swój komentarz, żeby go zaktualizować.
- `headline()`: liczby na górę: ile znalezionych, ile poprawionych, ile krytycznych zamkniętych,
  oszczędność z gotowych poprawek, **potencjalna** oszczędność z eskalowanych, ile do przeglądu.
  **[rozmowa]** Oszczędność jest liczona wyłącznie z kosztów policzonych kodem przed i po zmianie.
- `render()`: dwóch czytelników. Szef czyta pierwsze 5 linii (podsumowanie i tabelę), inżynier
  rozwija szczegóły: dlaczego to ważne, co zmieniono, plan, koszt przed i po, diff propozycji.
  Eskalowane poprawki mają diff w `<details>`, żeby człowiek mógł je przyjąć ręcznie.
- Stopka mówi wprost: kopia repo, tylko odczyt w AWS, nigdy apply, człowiek zatwierdza.

## `github.py`

- `parse_remote()`: obsługuje adresy https i ssh.
- `push_fix_branch()`:
  - **[rozmowa] `git worktree`**: gałąź z poprawkami powstaje w osobnym katalogu tymczasowym.
    Twoja kopia repo i bieżąca gałąź nie są ruszane (test to sprawdza).
  - odmowa, gdy w katalogu z Terraformem są niezacommitowane zmiany. Agent pracował na kopii
    z tymi zmianami i wypchnąłby je w swoim commicie.
  - gałąź zawsze `tfaudit/<data-czas>`, nigdy main. Commit ma autora `tf-audit-agent`.
  - obsługuje Terraform w podkatalogu repo (`prefix`).
  - `finally`: worktree jest sprzątany nawet przy błędzie pusha.
- `GitHub`: 3 wywołania REST: utworzenie PR (`draft: true`), etykiety, komentarz.
  Etykiety to dodatek: ich błąd nie zatrzymuje PR.
- `upsert_comment()`: szuka komentarza z `MARKER` (z paginacją). Jeśli go znajdzie, robi
  PATCH, a w przeciwnym razie POST. **[rozmowa]** To idempotencja: 10 commitów w PR to nadal
  jeden komentarz, a nie 10.

## Workflow `tfaudit.yml`

- `permissions: contents: read` globalnie, a każdy job dostaje tylko to, czego potrzebuje.
  Recenzja nie może pisać do repo, a poprawki mogą tylko pushować gałąź i otwierać PR.
- **[rozmowa] bezpieczeństwo PR z forków**: job `review` działa tylko dla PR z tego samego repo.
  Celowo nie ma `pull_request_target`, bo uruchamiałby pliki z cudzego forka z dostępem do
  sekretów i AWS. Przy agencie AI to podwójne ryzyko: złośliwy komentarz w pliku `.tf` mógłby
  próbować sterować modelem (prompt injection).
- `concurrency` + `cancel-in-progress`: nowy commit przerywa poprzedni audyt, więc nie płacimy
  dwa razy.
- `paths: ["**.tf", "**.tfvars"]`: zmiana README nie uruchamia płatnego audytu.
- `TFAUDIT_MAX_FINDINGS: 4` i `timeout-minutes`: twardy limit kosztu i czasu w CI.
- `TFAUDIT_HOME` w `$RUNNER_TEMP`: wyniki i kopia robocza poza audytowanym repo (inaczej agent
  kopiowałby katalog sam w siebie; jest na to test).
- Artefakt `runs/` z `report.json`, `trace.jsonl` i `final.diff`: pełny ślad każdego uruchomienia.

## `deploy/github-oidc`

- Dostawca OIDC GitHuba plus rola `tfaudit-readonly`. Rolę może przyjąć **tylko** repo
  `Laguniarz/demo-infra`, z PR albo z gałęzi main (warunek `sub`).
- `ReadOnlyAccess` plus jawny **Deny** na czytanie danych (pliki S3, sekrety, parametry SSM,
  KMS Decrypt, DynamoDB, logi). **[rozmowa]** Plan potrzebuje konfiguracji zasobów, a nie ich
  zawartości. Deny zawsze wygrywa z Allow.
- Checkov na tym kodzie: 32 checki zaliczone, 0 nieudanych. Nasz Terraform przechodzi nasz audyt.

## Testy (`tests/test_github.py`, 9 nowych)

Prawdziwy `git` na lokalnych repo (bare „origin” i klon), API GitHuba podmienione. Testy sprawdzają:
- podsumowanie i tytuł PR (liczby oraz polskie formatowanie kwot),
- treść PR: eskalacja z propozycją diffu, oznaczenie „do przeglądu”, stopka,
- 3 formaty adresu remote,
- że poprawka trafia na nową gałąź, a main i Twoja kopia zostają nietknięte,
- odmowę przy niezacommitowanych zmianach,
- że PR jest szkicem, ma właściwą gałąź bazową i etykiety,
- że komentarz jest aktualizowany, a nie dublowany.

## Jak to uruchomić

1. Lokalnie: fine-grained token GitHub tylko do `demo-infra` (Contents RW, Pull requests RW),
   wpisany w `.env` jako `GITHUB_TOKEN`. Potem:
   `AWS_PROFILE=tfaudit-readonly .venv/bin/tfaudit ../demo-infra --open-pr`
   (wcześniej zacommituj i wypchnij demo-infra).
2. W CI: `cd deploy/github-oidc && terraform apply -var github_repo=Laguniarz/demo-infra`.
   Potem w demo-infra ustaw zmienną `TFAUDIT_ROLE_ARN` i sekret `ANTHROPIC_API_KEY`
   i uruchom workflow ręcznie (Actions → tfaudit → Run workflow).
