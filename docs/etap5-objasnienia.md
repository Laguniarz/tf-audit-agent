# Etap 5: demo, raport dla szefa, README. Objaśnienia

## `demo.py`: tryb `--demo`

- **[rozmowa]** Rekruter albo klient uruchamia projekt w minutę, bez klucza API i bez kosztów.
  Nagrane są tylko odpowiedzi modelu. Skan, edycje plików, `terraform fmt`/`validate`, koszty,
  weryfikacja i reguły działają naprawdę, więc demo nie może „oszukać”: zła edycja w scenariuszu
  kończy się porażką weryfikacji (sprawdziłem to przy pisaniu, bo pierwsza wersja scenariusza
  miała złe wcięcia i weryfikacja ją odrzuciła).
- Scenariusz zawiera **autokorektę** (F2): model najpierw zamyka tylko SSH, weryfikacja zgłasza,
  że Postgres dalej jest otwarty (`TFA_NET_1`), a w 2. próbie model poprawia Postgresa.
- F6 (usunięcie dysku) kończy się eskalacją, bo reguła nie pozwala usuwać danych automatycznie.
- `DemoClient` udaje klienta Anthropic. Rozpoznaje fazę po `output_config.format` (triage) i
  problem po `id` w pierwszej wiadomości. `TFAUDIT_DEMO_DELAY` spowalnia kroki do nagrania GIF-a.
- Wynik demo na demo-infra: 5/6 gotowych, 4 krytyczne luki zamknięte, koszt z 1818,41 na
  1226,00 USD/mies. (−592,41), a 308,50 USD/mies. czeka na decyzję człowieka.

## `terraform fmt` po każdej próbie

Model zostawia nierówne wcięcia. Formatowanie robi kod (`terraform.fmt`), bo jest deterministyczne
i darmowe. Diff w PR wygląda jak napisany przez człowieka.

## `report_html.py`: raport dla szefa

- Jeden plik HTML bez zewnętrznych zasobów, do wysłania mailem.
- Na górze 4 liczby: krytyczne luki zamknięte, oszczędność miesięczna, kwota czekająca na decyzję
  i ile problemów ma gotową poprawkę. Potem tabela z kolorowymi statusami („światła drogowe”)
  i karty z wyjaśnieniem po ludzku. Kod zmiany jest schowany pod „Zmiana w kodzie”.
- **[rozmowa]** Każdy tekst jest escapowany (`html.escape`), bo część pochodzi od modelu. Model
  nie generuje HTML-a, więc `<script>` w odpowiedzi modelu nic nie zrobi. Jest na to test.

## README

Struktura jak u ludzi, którzy sprzedają rozwiązania: najpierw **problem klienta**, potem
**rozwiązanie**, potem **efekt w liczbach**, GIF i dopiero później szczegóły techniczne.
Sekcje „Ograniczenia”, „Co zrobiłbym dalej” i wnioski z ewaluacji zostawiłem z podpowiedziami,
bo piszesz je Ty. Na rozmowie musisz je umieć powiedzieć własnymi słowami.

## GIF: `demo/demo.tape`

Nagranie przez VHS (`sudo dnf install vhs` albo `go install github.com/charmbracelet/vhs@latest`),
z katalogu tf-audit-agent: `vhs demo/demo.tape`, wynik w `demo/demo.gif`.
