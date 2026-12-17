# Rola AWS dla GitHub Actions (OIDC)

Workflow `tfaudit` w repo demo-infra uruchamia `terraform plan`, więc potrzebuje odczytu z AWS.
Zamiast trzymać klucze dostępowe w sekretach GitHuba, używamy OIDC: GitHub wystawia krótkotrwały
token, a AWS wymienia go na poświadczenia roli **tylko** dla wskazanego repo.

```bash
cd deploy/github-oidc
terraform init
terraform apply -var github_repo=Laguniarz/demo-infra
# jeśli konto ma już dostawcę OIDC GitHuba: dodaj -var create_oidc_provider=false
```

Wynik `role_arn` wpisz w demo-infra: **Settings → Secrets and variables → Actions → Variables**
jako `TFAUDIT_ROLE_ARN`. Klucz Claude dodaj tam jako **Secret** `ANTHROPIC_API_KEY`.

Uprawnienia: `ReadOnlyAccess` + jawny zakaz czytania danych (S3 GetObject, sekrety, parametry SSM,
KMS Decrypt, DynamoDB, logi). Plan widzi konfigurację zasobów, ale nie ich zawartość.
