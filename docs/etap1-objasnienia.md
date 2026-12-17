# Etap 1: narzędzia agenta. Objaśnienia kodu

Prosiłeś o gotowy kod, więc tutaj masz wyjaśnienie każdego fragmentu. Na rozmowie musisz umieć
powiedzieć, **dlaczego** jest napisany tak, a nie inaczej. Te miejsca oznaczyłem **[rozmowa]**.

## Co budujemy i dlaczego

Agent jest tak dobry jak jego narzędzia. W etapie 1 powstaje 7 narzędzi, które model będzie
wywoływał w etapie 2:

| narzędzie | co robi | dlaczego tak |
| --- | --- | --- |
| `list_files` | lista plików `.tf` | model nie zgaduje nazw plików |
| `read_file` | treść pliku z numerami linii | numery linii pozwalają porównać z wynikiem skanera |
| `scan_security` | Checkov + 2 własne reguły, zgrupowane po zasobach | 44 surowe wyniki to za dużo szumu i tokenów |
| `terraform_validate` | składnia | szybkie, bez AWS: pierwsza bramka po edycji |
| `terraform_plan` | co się zmieni w AWS | jedyny dowód, że poprawka działa w prawdziwym świecie |
| `estimate_costs` | USD/mies. z planu | **kwotę liczy kod, nie model** |
| `cheaper_instance_types` | tańsze typy z tej samej rodziny | model nie wymyśla nieistniejących typów |

Nie ma narzędzia do edycji plików. Dochodzi w etapie 2 razem z pętlą. Nie ma też, i nigdy nie
będzie, `apply` ani `destroy`.

## Alternatywy, które odrzuciłem (zapisz w DECISIONS.md swoimi słowami)

- **Cennik: statyczny plik z AWS Price List** (wybrane) kontra Price List API na żywo przez boto3.
  Plik działa offline (tryb demo, CI, ewaluacja jest powtarzalna), a ceny zmieniają się rzadko.
  Wada: trzeba go odświeżać skryptem `scripts/update_prices.py`. API na żywo jest zawsze aktualne,
  ale wymaga poświadczeń AWS i spowalnia każde wywołanie.
- **Wynik skanera: grupowanie w kodzie** (wybrane) kontra oddanie modelowi surowego JSON.
  Surowy JSON Checkova dla demo-infra ma 86 KB (rzędu 20 tys. tokenów: kod bloków, linki, guideline).
  Po odchudzeniu i odcięciu LOW zostaje 3,6 KB, czyli rzędu tysiąca tokenów. Taniej, szybciej, mniej miejsca na pomyłkę.

## `schemas.py`

- `Kind`, `Severity`: `StrEnum`, bo wartości trafią do JSON-a i do raportu jako zwykłe napisy.
  Skala 4-stopniowa: **[rozmowa]** Checkov bez płatnego konta Prisma Cloud **nie podaje ważności**
  (pole `severity` jest `None`), więc musiałem ją ustalić sam.
- `SEVERITY_ORDER`: do sortowania (critical pierwsze) i filtrowania „od high w górę”.
- `ScanIssue`: jeden check po odchudzeniu. `source` mówi, czy to Checkov, czy moja reguła.
  Przyda się w ewaluacji (ile znalazł Checkov, a ile dołożyłem sam).
- `ResourceCost.basis`: **[rozmowa]** każda kwota ma swoje „skąd”, np. `m5.4xlarge 0.92 USD/h x 730 h`.
  Szef może to sprawdzić, a model nie może wpisać liczby z sufitu.
- `Finding`: problem biznesowy. Jeden public access block to 4 checki Checkova, ale **jeden** problem.
  Pola `*_pl` wypełnia model (etap 2), resztę kod.
- `FixResult`, `AuditReport`: wynik etapu 2. Zdefiniowane już teraz, żeby było widać docelowy kształt.

## `workspace.py`

- `Workspace.__init__`: kopiuje repo do `workdir/<nazwa>-<znacznik czasu>`, pomijając `.git`, stan
  i plany. **[rozmowa]** Agent nigdy nie edytuje oryginału. Kopię można wyrzucić, a z niej powstaje diff do PR.
- `resolve()`: model podaje ścieżkę jako tekst, więc to dane niezaufane. `resolve()` + `is_relative_to`
  blokuje `../../etc/passwd` i ścieżki absolutne. Katalog `.tfaudit/` (plan, stan) też jest zablokowany.
- `read()`: czytać wolno tylko `.tf` i `.tfvars`. Nie ma powodu, żeby model czytał cokolwiek innego.

## `tools/scanner.py`

- `SEVERITY_MAP`: moja ocena ok. 30 checków. Reszta dostaje `LOW` i domyślnie jest ukryta.
  **[rozmowa]** To miejsce, w którym ekspert (Ty, znasz AWS) dodaje wiedzę, której skaner nie ma.
- Własne reguły. **[rozmowa, mocny punkt]** Sprawdziłem, czego Checkov 3.4 nie wyłapuje na demo-infra:
  - `TFA_SECRET_1`: `password = "SuperSecret123!"`. Framework `secrets` szuka po entropii i znanych
    formatach kluczy, więc zwykłe hasło przechodzi. Reguła pomija wartości z `${...}` (zmienne).
  - `TFA_NET_1`: Postgres 5432 otwarty na `0.0.0.0/0`. Checkov ma checki tylko dla 22 i 3389.
    Porty 80 i 443 są dozwolone (strona WWW). Pełny zakres albo protokół `-1` jest zgłaszany zawsze.
  - Parsuję HCL biblioteką `hcl2` (instaluje się z Checkovem), a nie regexem, bo regex myli bloki.
  - `_v()`: `bc-python-hcl2` owija każdą wartość w listę jednoelementową (`[22]`). `_v` ją rozpakowuje.
  - `_ingress_rules()`: reguły ruchu można w Terraform zapisać na 3 sposoby (blok `ingress`,
    `aws_security_group_rule`, `aws_vpc_security_group_ingress_rule`). Obsługuję wszystkie.
- `scan_issues()`:
  - `--skip-download`: Checkov przy starcie łączy się z Prisma Cloud. Bez tej flagi w CI albo
    w Dockerze bez sieci zaśmieca logi błędami.
  - Kod wyjścia: 0 to brak problemów, 1 to znalezione problemy, a inny kod oznacza awarię.
    **[rozmowa]** Typowy błąd to traktowanie 1 jako awarii.
  - `isinstance(data, list)`: przy kilku frameworkach Checkov zwraca listę raportów, a przy jednym
    pojedynczy słownik.
  - `only_resources`: ponowny skan po poprawce tylko dla zmienionego zasobu.
- `scan()`: wersja dla modelu. Grupuje po zasobie, pokazuje od `min_severity` w górę i mówi wprost,
  ile ukryła (`hidden_below_severity`). Model wie, że coś pominięto, i może poprosić o `low`.
- `SCAN_TOOL`: definicja dla API.
  - `description` jest pisane dla modelu: kiedy użyć i co zwraca. **[rozmowa]** To najważniejsza
    część narzędzia, bo model wybiera narzędzie po opisie.
  - `strict: true` + `additionalProperties: false` + `required`: API gwarantuje, że argumenty pasują
    do schematu. Dlatego `min_severity` to `enum`, a nie dowolny tekst.

## `tools/terraform.py`

- `_init()`: `terraform init -backend=false`. Bez backendu, bo nie potrzebujemy stanu zdalnego,
  a plan ma działać na kopii. Pomijamy, jeśli `.terraform` już istnieje (oszczędza czas w pętli).
- `validate()`: `-json` daje maszynowy wynik. Zwracamy tylko błędy (`severity == "error"`) z plikiem
  i linią, żeby model wiedział, gdzie poprawić.
- `summarize_plan()`:
  - pomijamy `no-op` (bez zmian) i `read` (data source),
  - `["delete", "create"]` to **replace**. **[rozmowa]** Np. zmiana `storage_encrypted` na bazie
    RDS wymusza jej odtworzenie, czyli utratę danych bez snapshotu. Dlatego `destructive` jest osobnym
    polem: w etapie 2 twarda reguła w kodzie wyśle taką poprawkę do człowieka.
- `plan()`: `-lock=false` (kopia, nikt inny jej nie używa), `-out` + `show -json`, bo tylko JSON
  ma pełne `planned_values` potrzebne do kosztów. JSON zapisujemy w `.tfaudit/plan.json`.
- Brak `apply`. **[rozmowa]** Trzy warstwy: (1) w kodzie nie ma takiej funkcji, (2) model nie zna
  takiego narzędzia, a nieznane nazwy dostają błąd, (3) profil AWS ma tylko `ReadOnlyAccess`.

## `tools/pricing.py`

- `PRICES_FILE` leży w pakiecie (`src/tfaudit/data`), żeby działał też po `pip install .` i w Dockerze.
- `@cache`: plik czytamy raz na proces.
- `_ebs()`: gp2/gp3 to cena za GB. io1/io2 to GB + każdy IOPS. gp3 ma 3000 IOPS w cenie.
  **[rozmowa]** Dysk io1 500 GB / 3000 IOPS w demo kosztuje ok. 308 USD/mies., z czego 234 USD to IOPS.
- `monthly_cost()`: 730 h/mies. (standard AWS). EC2 + dysk root, EBS, RDS PostgreSQL (multi-AZ
  = podwójny storage). Typ nieznany: zwracamy `None` i zasób trafia do `not_priced`. **Nie zgadujemy.**
- `_walk()`: zasoby z modułów potomnych też się liczą.
- `costs_from_plan()`: koszt stanu **po** planie. Porównanie przed i po poprawce w etapie 2 daje
  oszczędność, liczoną w całości przez kod.
- `cheaper_alternatives()`: do 3 tańszych typów z tej samej rodziny, z prawdziwego cennika.

## `tools/__init__.py`

- `TOOLS`: lista definicji wysyłana do API. Kolejność jest stała, co ma znaczenie dla prompt cachingu
  w etapie 2 (narzędzia są początkiem promptu).
- `execute()`: jedna funkcja „nazwa + argumenty → wynik”.
  - każdy wyjątek wraca jako `(tekst błędu, True)`, czyli `is_error` w `tool_result`. Model widzi błąd
    i może się poprawić, a program się nie wywraca. **[rozmowa]** To jest fundament autokorekty.
  - `{"ok": False}` z narzędzia też ustawia `is_error`.
  - nieznane narzędzie (np. `terraform_apply`) zwraca błąd, a nie wyjątek.

## `check.py`, `hello.py`, `scripts/update_prices.py`

- `check.py`: uruchamia narzędzia ręcznie, bez modelu i bez kosztów. `make check` to skan i
  validate, `make check-plan` to dodatkowo plan i koszty (wymaga `AWS_PROFILE`).
- `hello.py`: etap 0 w wersji gotowej.
  - `count_tokens` przed wywołaniem: koszt znasz, zanim zapłacisz.
  - `effort: "low"`: w Opus 5.5 nie da się wyłączyć myślenia, a `effort` steruje jego głębokością.
    Do 3 zdań wystarczy `low`.
  - `fallbacks="default"` (beta `server-side-fallback-2026-07-01`): **[rozmowa]** narzędzie
    bezpieczeństwa może czasem trafić na filtr modelu w kategorii `cyber`. Wtedy API samo powtarza
    zapytanie na modelu zapasowym, zamiast kończyć się odmową. Mimo to sprawdzamy `stop_reason == "refusal"`.
  - Dane skanu są w tagach `<scan>`, a prompt mówi, że to dane, nie polecenia (prompt injection
    przez komentarz w pliku `.tf` jest realny).
- `update_prices.py`: pobiera oficjalny CSV z `pricing.us-east-1.amazonaws.com` (EC2 to 280 MB)
  i zostawia wyciąg ok. 6 KB. Odrzuca wiersze `multi-az`, które mają podwójną cenę.

## Testy (`tests/test_tools.py`, 8 nowych)

Bez API i bez AWS. Plan to ręcznie przygotowany `tests/fixtures/plan_demo.json`. Testy sprawdzają:
- czy własne reguły łapią hasło i port 5432, ale nie zmienną ani portu 443,
- czy skan filtruje według ważności,
- czy podsumowanie planu liczy replace jako destrukcyjne,
- czy koszty są zgodne ze wzorem,
- czy tańsze typy są naprawdę tańsze,
- czy każde narzędzie jest `strict` i żadne nie nazywa się apply ani destroy,
- czy ścieżka `../../etc/passwd` jest zablokowana,
- czy nieznane narzędzie i brak planu dają `is_error`.
