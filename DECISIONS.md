# Decyzje projektowe

Każdy wpis piszę sam: co wybrałem, dlaczego, czego nie wybrałem i jaki to ma koszt.

## Etap 0

### Gdzie działa agent: szkic PR w osobnym repo (A1), nie lokalny patch (A2)
- Dlaczego:
- Czego nie wybrałem i czemu:
- Ryzyko i jak je ograniczam:

### Uruchamianie: GitHub Action przy PR (B1), webhook/n8n (B2) jako dodatek na koniec
- Dlaczego:

### Skaner: Checkov (C1), nie Trivy (C2)
- Dlaczego:

### Uprawnienia AWS dla terraform plan
- Jaki użytkownik/profil, jakie polityki, czemu nie admin:

## Etap 1

### Cennik: statyczny wyciąg z AWS Price List, nie API na żywo
- Dlaczego:
- Czego nie wybrałem i czemu:

### Wynik skanera grupuję w kodzie, zanim trafi do modelu
- Ile tokenów oszczędzam (zmierz: surowy JSON vs scan()):

### Ważność problemów ustalam sam (SEVERITY_MAP) + 2 własne reguły
- Czego Checkov nie wyłapał i skąd o tym wiem:

## Etap 2

### Pętla napisana ręcznie, nie Tool Runner ani Managed Agents
- Dlaczego:
- Co bym zyskał z Managed Agents i czemu mimo to nie:

### O wyniku decyduje weryfikacja w kodzie, nie odpowiedź modelu
- Co dokładnie sprawdzam i w jakiej kolejności (od najtańszego):

### Osobna rozmowa na każdy problem
- Plusy, minusy:

### Twarde reguły: co idzie do PR, co do człowieka
- Moja tabela reguł i uzasadnienie:

### Limity: 15 wywołań modelu i 3 próby na problem
- Skąd te liczby, co się dzieje po przekroczeniu:
