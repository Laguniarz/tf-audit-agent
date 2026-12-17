# Etap 2: pętla agenta z autokorektą. Objaśnienia kodu

Miejsca ważne na rozmowę są oznaczone **[rozmowa]**.

## Najważniejsza idea

**[rozmowa]** Model może twierdzić, że naprawił problem, kiedy go nie naprawił. Dlatego o wyniku
**nie decyduje odpowiedź modelu, tylko weryfikacja w kodzie**: validate, ponowny skan, plan
i koszt. Jeśli weryfikacja nie przejdzie, jej konkretny wynik (np. „skaner dalej zgłasza TFA_NET_1”)
wraca do modelu i model próbuje jeszcze raz. To jest „autokorekta”. Test
`test_self_correction_after_failed_verification` pokazuje dokładnie ten scenariusz.

```
triage (1 wywołanie, structured output)
  └─► dla każdego problemu:
        model: read_file → edit_file → validate → scan → (plan) → (koszty) → „gotowe”
        kod:   verify()  ── nie ──► <verification>powód</verification> → model próbuje znowu (max 3)
                  │ tak
                  ▼
        rules.decide(): ready / ready + przegląd / escalated (cofnięte, propozycja w raporcie)
```

## Alternatywy (zapisz w DECISIONS.md)

- **Pętla napisana ręcznie** (wybrane) kontra Tool Runner z SDK kontra Managed Agents.
  Ręczna pętla daje pełną kontrolę: weryfikację między próbami, budżet kroków, ślad każdego
  kroku i cofanie zmian. Tool Runner sam kręci pętlą, więc trudno wcisnąć weryfikację „po”
  odpowiedzi modelu. Managed Agents (Anthropic hostuje pętlę i kontener) to mniej kodu, ale
  mniej kontroli, a narzędzia z `terraform plan` i tak muszą działać u nas (poświadczenia AWS).
- **Osobna rozmowa na każdy problem** (wybrane) kontra jedna długa rozmowa na wszystko.
  Osobne rozmowy są krótsze i tańsze, a błąd przy jednym problemie nie psuje pozostałych.
  Wada: model nie widzi, co zmienił przy poprzednim problemie (widzi to tylko w plikach).
- **Edycja przez str_replace** (wybrane) kontra przepisywanie całego pliku.
  Model generuje tylko zmieniany fragment: mniej tokenów, mniejsze ryzyko, że przy okazji „poprawi”
  coś jeszcze. Wymóg „dokładnie jedno wystąpienie” chroni przed zmianą w złym miejscu.

## `workspace.py` (rozszerzony)

- `resolve()` sprawdza teraz także rozszerzenie: czytać i edytować można tylko `.tf` i `.tfvars`.
- `edit()`: fragment musi wystąpić dokładnie raz. Przy 0 albo 2 wystąpieniach rzucamy błąd z
  instrukcją, co zrobić. Ten błąd wraca do modelu jako `is_error`, a model sam poprawia wywołanie
  (test `test_tool_error_goes_back_to_model`). Zwracamy diff, żeby model widział efekt.
- `snapshot()` / `restore()`: stan plików przed każdą poprawką. Nieudana albo odrzucona poprawka
  jest cofana, więc do PR trafia tylko to, co przeszło weryfikację.
- `unified_diff()`: diff w formacie `git diff`, gotowy do PR.

## `tools/pricing.py`: koszty bez planu

`costs_from_hcl()` liczy koszty wprost z plików `.tf`. Działa dla wartości wpisanych literalnie,
a zmienne trafiają do `not_priced`. **[rozmowa]** Dzięki temu agent działa też bez AWS: w CI,
w ewaluacji i w trybie demo. Gdy plan jest dostępny, ma pierwszeństwo, bo zna wartości zmiennych
i domyślne ustawienia providera.

Po każdej edycji `plan.json` jest kasowany (`tools/__init__.py`), żeby koszty nie były liczone
ze starego planu.

## `changes.py`: co zmieniła poprawka, gdy nie ma planu

Porównuje zasoby przed i po (parser HCL): `create`, `update`, `delete`. Zmiana atrybutu z listy
`FORCE_NEW` (np. `storage_encrypted` na RDS) jest traktowana jako `replace`. To ostrożny szacunek
z dokumentacji providera. Plan zawsze ma pierwszeństwo.

## `rules.py`: twarde reguły

| sytuacja | wynik |
| --- | --- |
| usunięcie lub odtworzenie zasobu z danymi (RDS, S3, EBS, DynamoDB...) | `escalated`: zmiana cofnięta, propozycja w raporcie |
| usunięcie zasobu bez danych | `ready`, ale `needs_human` |
| zmiana IAM, security group, KMS, polityki bucketa | `ready`, ale `needs_human` (etykieta w PR) |
| reszta | `ready` |

**[rozmowa]** „Czemu to nie jest w prompcie?” Prompt to prośba, a model może się pomylić albo
zostać zmanipulowany treścią pliku. Kod działa zawsze i ma testy (`tests/test_rules.py`).
`_type()` obsługuje zasoby w modułach (`module.x.aws_iam_role.y`).

## `prompts.py`

- Wersja `v1`, żeby w etapie 4 porównać kolejne wersje promptu.
- Triage: kto jest odbiorcą, co jest danymi (tagi), jak łączyć checki w jeden problem, kolejność,
  „nie podawaj kwot”, maksymalna liczba problemów.
- Naprawa: krok po kroku, jak pracować i jak się sprawdzać. Konkretne zasady dla najczęstszych
  poprawek (hasło RDS: `manage_master_user_password`, CIDR jako zmienna z bezpiecznym domyślnym,
  typ instancji tylko z `cheaper_instance_types`).
- Obie wersje mówią wprost, że komentarze w plikach mogą zawierać polecenia i trzeba je ignorować
  (prompt injection przez kod).

## `agent.py`

- `strict_schema()`: pydantic generuje schemat, ale structured output wymaga, żeby każde pole
  było w `required` i żeby `additionalProperties` było `false`. Funkcja to poprawia rekurencyjnie
  i usuwa `default`.
- `call()`: jedno miejsce na wszystkie wywołania API.
  - `output_config.effort` (domyślnie `medium`): w Opus 5.5 nie da się wyłączyć myślenia, a effort
    steruje jego głębokością i kosztem.
  - `cache_control` na poziomie zapytania: w pętli naprawy historia rośnie, a każde wywołanie
    wysyła ją od nowa. Cache sprawia, że powtarzany początek kosztuje 10% ceny.
    **[rozmowa]** To największa pojedyncza oszczędność w pętlach agentowych.
  - `fallbacks="default"` z betą `server-side-fallback-2026-07-01` (tylko dla modeli, które to
    wspierają; Haiku nie): narzędzie bezpieczeństwa może trafić na filtr modelu, a wtedy API
    powtarza zapytanie na modelu zapasowym.
  - Liczenie kosztu z `usage`, łącznie z tokenami z cache (odczyt 0,1x, zapis 1,25x ceny wejścia).
  - `stop_reason == "refusal"` kończy problem z czytelnym błędem, zamiast udawać pustą odpowiedź.
- `triage()`:
  - przy włączonym planie najpierw `terraform plan` na oryginale. Jeśli oryginał się nie planuje,
    nie ma sensu naprawiać.
  - model dostaje pliki, skan i koszty w tagach. Structured output gwarantuje JSON zgodny ze
    schematem, a pydantic waliduje go jeszcze raz. Przy błędzie jest jedna druga szansa z treścią
    błędu (ten sam wzorzec co w LogTriage).
  - **[rozmowa] halucynacje**: problem ze zasobem, którego nie ma w skanie ani w kosztach, jest
    odrzucany i zapisywany w śladzie (`test_hallucinated_resource_is_dropped`).
- `_tool_loop()`:
  - klasyczna pętla tool use. Wszystkie wyniki narzędzi z jednej odpowiedzi idą w **jednej**
    wiadomości (model może wołać kilka narzędzi naraz).
  - `budget`: wspólny limit wywołań modelu na problem, dla wszystkich prób razem
    (`TFAUDIT_MAX_STEPS`, domyślnie 15). **[rozmowa]** „Skąd wiesz, że pętla się skończy?”
    Dwa twarde limity: liczba wywołań i liczba prób. Każdy kończy się błędem, a nie pętlą bez końca.
  - wynik narzędzia jest przycinany do 20 tys. znaków, żeby jeden duży plik nie zjadł kontekstu.
  - `max_tokens` jako powód zatrzymania to błąd: ucięta odpowiedź nie może udawać poprawnej.
- `verify()` w kolejności od najtańszego:
  1. czy w ogóle coś się zmieniło,
  2. `terraform validate`,
  3. ponowny skan całości: czy checki z `finding.checkov_ids` zniknęły **i** czy nie pojawił się
     nowy problem critical/high (poprawka nie może psuć czegoś innego),
  4. plan (jeśli jest): czy się planuje i co zmienia; bez planu szacunek z `changes.py`,
  5. przy problemie kosztowym: czy koszt naprawdę spadł.
- `fix()`: migawka, pętla prób, weryfikacja, reguły. Przy porażce albo eskalacji przywraca
  migawkę. Opis z ostatniej odpowiedzi modelu trafia do `reason_pl`, a w etapie 3 do opisu PR.
- `run()`: wszystko razem. W `finally` zawsze zapisuje `report.json`, `trace.jsonl` i `final.diff`,
  nawet gdy coś wybuchnie w połowie.

## Testy (`tests/test_agent.py`, `tests/test_rules.py`, `tests/fake_client.py`)

`FakeClient` odtwarza zapisany scenariusz odpowiedzi modelu i zapamiętuje, co agent wysłał.
Checkov działa naprawdę, `terraform validate` jest podmieniony (CI nie pobiera providera AWS),
plan jest wyłączony. Scenariusze:
- autokorekta: pierwsza „poprawka” zmienia tylko opis, weryfikacja to wyłapuje, model dostaje
  `TFA_NET_1` w informacji zwrotnej i za drugim razem naprawia,
- usunięcie dysku z danymi: koszt spada, ale reguła eskaluje, a zmiana nie trafia do `final.diff`,
- model nic nie zmienia: 3 próby, potem `failed`, a pliki są cofnięte,
- halucynacja zasobu w triage,
- błąd narzędzia (`edit_file` z nieistniejącym tekstem) wraca do modelu jako `is_error`.

## Jak uruchomić naprawdę

```bash
make test                 # 25 testów, bez API
make audit-offline        # prawdziwy model, bez AWS (validate + skan + koszty z .tf)
AWS_PROFILE=tfaudit-readonly make audit   # pełna wersja z terraform plan
```
Wyniki są w `runs/<czas>-demo-infra/`: `report.json`, `trace.jsonl` (każdy krok) i `final.diff`.
Spodziewany koszt jednego audytu demo-infra na Opus 5.5 przy effort medium: rzędu 0,5-2 USD.
To szacunek, a nie pomiar. Prawdziwą liczbę dostaniemy z pierwszego uruchomienia.
