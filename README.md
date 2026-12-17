# tf-audit-agent

> Szkic. README piszemy na końcu, zaczynając od problemu klienta.

**Problem klienta:** <!-- TODO etap 5: 2-3 zdania o firmie, która płaci za zapomniane zasoby
i nie wie, że bucket z danymi klientów jest publiczny -->

**Rozwiązanie:** agent czyta Terraform, sam znajduje problemy bezpieczeństwa i kosztów,
pisze poprawkę, sprawdza ją przez `terraform plan` i ponowny skan, a potem otwiera szkic PR.
Nigdy nie robi `apply`. Decyzję podejmuje człowiek.

**Wynik w liczbach:** <!-- TODO etap 4: X/20 problemów, Y poprawek przeszło plan, koszt audytu -->

## Uruchomienie

```bash
make install
cp .env.example .env      # uzupełnij klucz
make test                 # testy bez API
make check                # narzędzia bez modelu: skan, validate
make audit-offline        # agent z modelem, bez AWS
AWS_PROFILE=tfaudit-readonly make audit   # agent z terraform plan
.venv/bin/tfaudit ../demo-infra --open-pr # + szkic PR z poprawkami (GITHUB_TOKEN w .env)
```

W CI (GitHub Actions) agent komentuje każdy PR zmieniający Terraform i raz w tygodniu otwiera
szkic PR z poprawkami: zobacz `demo-infra/.github/workflows/tfaudit.yml` i `deploy/github-oidc/`.

Wyniki: `runs/<czas>-<repo>/report.json`, `trace.jsonl`, `final.diff`.
