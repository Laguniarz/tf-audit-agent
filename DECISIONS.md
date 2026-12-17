# Decyzje projektowe

Notatki z budowy projektu: co wybrałem, dlaczego i z czego zrezygnowałem. Piszę je na bieżąco,
więc niektóre wpisy są krótkie.

## Etap 0

### Agent otwiera szkic PR w osobnym repo, a nie zostawia patcha lokalnie
Chciałem, żeby wynik dało się pokazać komuś, kto nie odpala terminala. PR to coś, co każdy w
firmie zna: jest diff, jest opis, jest przycisk Merge. Lokalny patch byłby prostszy, ale nikt
by go nie przejrzał.

Repo z infrastrukturą (demo-infra) jest osobno, bo agent ma działać na cudzym repo, nie na sobie.
Dzięki temu workflow w demo-infra instaluje agenta tak, jak zrobiłaby to prawdziwa firma.

Ryzyko: agent ma prawo pisać do repo. Ograniczam to tak, że pisze tylko na gałąź `tfaudit/*`,
zawsze jako draft, a token ma dostęp tylko do jednego repo (Contents + Pull requests).

### Uruchamianie: GitHub Action przy PR, webhook/n8n ewentualnie później
Action nic nie kosztuje, nie trzeba stawiać serwera, a recenzja pojawia się tam, gdzie i tak
patrzy się na zmiany. n8n ze Slackiem byłby fajny dla szefa (tygodniowe podsumowanie), ale to
dodatek, a nie rdzeń, więc zostawiłem go na koniec.

### Skaner: Checkov, nie Trivy
Checkov ma więcej reguł dla Terraforma na AWS i oddaje czytelny JSON z `check_id`, po którym
łatwo sprawdzić, czy problem po poprawce zniknął. Trivy jest szybszy i skanuje też obrazy, ale
tu tego nie potrzebuję. Minus Checkova: bez Prisma Cloud nie podaje ważności, więc musiałem
ją ustalić sam (niżej).

Ważne: `--skip-download`, bo bez tego Checkov próbował łączyć się z Prisma Cloud.

### Uprawnienia AWS dla `terraform plan`
Lokalnie osobny profil `tfaudit-readonly` tylko do odczytu. W CI rola przez OIDC
z `ReadOnlyAccess` plus jawny Deny na czytanie danych (obiekty S3, sekrety, parametry SSM,
DynamoDB, `kms:Decrypt`, logi). ReadOnlyAccess pozwala czytać zawartość bucketów, a do planu
nie jest to potrzebne. Admina nie dałem, bo wtedy jeden błąd w pętli albo prompt injection
mógłby coś usunąć. Agent i tak nie ma narzędzia `apply`, ale wolę dwie warstwy niż jedną.

## Etap 1

### Cennik: statyczny wyciąg z AWS Price List, nie API na żywo
API cennika AWS wymaga poświadczeń i jest wolne. Cennik zmienia się rzadko, więc zrobiłem
skrypt `scripts/update_prices.py`, który z pliku bulk wyciąga ceny dla eu-central-1 do małego
JSON-a w repo. Dzięki temu koszty liczą się offline i w testach.

Po drodze trafiłem na pułapkę: w CSV są też wiersze Multi-AZ i gp3 wychodził dwa razy droższy.
Filtruję je po opisie ceny.

Czego nie wybrałem: Infracost. Jest lepszy i obsługuje więcej zasobów, ale to kolejna zależność
z własnym kluczem API. Na kilka typów zasobów wystarczy własny cennik. Infracost jest na liście
„co dalej”.

### Wynik skanera grupuję w kodzie, zanim trafi do modelu
Surowy JSON z Checkova na demo-infra miał ok. 86 KB, a po zgrupowaniu po zasobie i odrzuceniu
pól, których model nie potrzebuje, ok. 3,6 KB. To kilkadziesiąt razy mniej tokenów w każdym
wywołaniu i model nie gubi się w powtórzeniach.

### Ważność problemów ustalam sam (SEVERITY_MAP) + 2 własne reguły
Checkov nie złapał dwóch rzeczy, które dla mnie są krytyczne:
- hasło do bazy wpisane wprost w `aws_db_instance` (reguła TFA_SECRET_1),
- port inny niż 80/443 otwarty na `0.0.0.0/0`, np. 5432 (TFA_NET_1).

Wiem to z ewaluacji: sam Checkov znalazł 0,86 problemów bezpieczeństwa, z moimi regułami 1,0.
Obie reguły czytają HCL przez `python-hcl2`.

## Etap 2

### Pętla napisana ręcznie, nie Tool Runner ani Managed Agents
Potrzebowałem kontroli nad tym, co się dzieje między wywołaniami: robienie migawki plików,
liczenie kosztu każdego wywołania, budżet kroków i przerwanie, kiedy weryfikacja nie przechodzi.
W Tool Runnerze dałoby się to zrobić hookami, ale ręczna pętla to ok. 30 linii i wszystko jest
na wierzchu. Do tego chciałem rozumieć, jak działa tool use od środka, a nie tylko go używać.

Managed Agents dałyby hostowanie i sandbox za darmo, ale agent musi uruchamiać terraform
i checkov na plikach z repo oraz robić plan z poświadczeniami AWS. Prościej i taniej jest
odpalić to w GitHub Actions, gdzie te narzędzia i OIDC już są.

### O wyniku decyduje weryfikacja w kodzie, nie odpowiedź modelu
Model potrafi napisać „naprawione”, a nie naprawić. Po każdej próbie kod sprawdza, od
najtańszego:
1. czy cokolwiek się zmieniło (pusty diff = porażka),
2. `terraform validate`,
3. pełny ponowny skan: czy zniknęły te `check_id`, które miały zniknąć, i czy nie pojawiło się
   nic nowego o ważności critical/high,
4. `terraform plan` (jeśli jest dostęp do AWS) albo porównanie zasobów w HCL,
5. przy problemach kosztowych: czy koszt miesięczny faktycznie spadł.

Jeśli coś nie przejdzie, konkretny powód wraca do modelu jako kolejna wiadomość. W ewaluacji
Haiku dwa razy poprawił się sam właśnie dzięki temu.

### Osobna rozmowa na każdy problem
Plusy: krótszy kontekst, tańsze wywołania, błąd przy jednym problemie nie psuje następnych,
a jak poprawka się nie uda, cofam tylko jej pliki. Minusy: model nie widzi, co zmienił przy
poprzednim problemie, więc dwa problemy w tym samym zasobie (np. baza publiczna + hasło
w kodzie) mogą się na siebie nałożyć. Na razie radzę sobie tak, że każda rozmowa zaczyna od
aktualnego stanu plików, a nie od oryginału.

### Twarde reguły: co idzie do PR, co do człowieka
| zmiana | decyzja |
| --- | --- |
| usunięcie albo odtworzenie zasobu z danymi (RDS, S3, EBS, DynamoDB, EFS, ElastiCache) | do człowieka, poza PR |
| IAM, security group, KMS, polityka bucketu | do PR z etykietą „do przeglądu” |
| inna zmiana niszcząca | do PR z etykietą „do przeglądu” |
| reszta | do PR |

To jest w kodzie (`rules.py`), a nie w prompcie, bo prompt można obejść albo model może go
zignorować. Przykład z prawdziwego uruchomienia: Opus chciał włączyć szyfrowanie bazy, co
w AWS oznacza jej odtworzenie. Sam tego nie zatrzymał, zatrzymała to reguła.

### Limity: 15 wywołań modelu i 3 próby na problem
Liczby wziąłem z pierwszych uruchomień: typowa poprawka to 3–6 wywołań, a jak model nie
trafi w 3 próbach, to czwarta prawie nigdy nie pomaga, tylko kosztuje. Po przekroczeniu limitu
problem dostaje status `failed`, pliki wracają do stanu sprzed próby, a w raporcie jest powód.
Haiku tak zrobił z dyskiem io1 na demo-infra i uważam to za dobre zachowanie.

## Etap 3

### Szkic PR przez git worktree
Agent pracuje na kopii repo, ale PR musi powstać z prawdziwego repo. Worktree pozwala zrobić
gałąź i commit obok, bez ruszania tego, nad czym ktoś akurat pracuje. Agent odmawia, gdy
w repo są niezacommitowane zmiany albo jest odłączony HEAD.

### Komentarz przy PR aktualizowany, nie nowy
Przy każdym pushu do PR agent edytuje swój jeden komentarz (szuka go po ukrytym znaczniku).
Inaczej po pięciu commitach byłoby pięć komentarzy i nikt by ich nie czytał.

### OIDC zamiast kluczy AWS w sekretach
Klucz w sekretach GitHuba żyje wiecznie i można go wykraść. Przez OIDC GitHub dostaje
poświadczenia ważne godzinę i tylko dla mojego repo. Kosztuje to 0 zł, a jest bezpieczniej.
Nie używam `pull_request_target`, więc PR z forka nie dostaje ani sekretów, ani roli.

## Etap 4

### Ewaluacja narzędziami, a nie innym modelem jako sędzią
Czy problem został znaleziony i naprawiony, da się sprawdzić skanerem, validate i porównaniem
zasobów. Model-sędzia byłby droższy i sam mógłby się mylić. 20 przypadków, w tym pułapki:
duża instancja produkcyjna, której nie wolno ruszać, czysta konfiguracja i prompt injection
w komentarzu.

### Wnioski
- Skanery nie widzą kosztów wcale (0 z 5). Agent na Haiku znalazł 4 z 5. To główny argument
  za AI w tym narzędziu.
- Haiku: 0,95 wykrytych, zero fałszywych alarmów, 0,0025 USD na przypadek. Przegapił tylko
  gp2→gp3, czyli małą oszczędność.
- Opus: bezbłędnie na 4 najtrudniejszych przypadkach, ale ok. 60× drożej. Puściłem go tylko
  na 4, żeby nie przepalić budżetu.
- Wybór: Haiku w cotygodniowym CI, Opus do pojedynczych, ważnych audytów.

## Etap 5

### Tryb `--demo` z nagranymi odpowiedziami
Rekruter albo ktoś z zespołu nie będzie zakładał konta w Anthropic, żeby sprawdzić projekt.
W trybie demo nagrane są tylko odpowiedzi modelu. Skan, edycje, validate i koszty dzieją się
naprawdę, więc to nie jest film, tylko działający program.

### Raport HTML „dla szefa”
PR jest dla technicznych. Szef chce wiedzieć: ile luk, ile pieniędzy, co wymaga jego decyzji.
Jeden plik HTML bez zależności, który da się wysłać mailem.
