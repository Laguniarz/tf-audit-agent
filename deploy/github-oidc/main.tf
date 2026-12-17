# Rola AWS dla GitHub Actions przez OIDC: zero długoterminowych kluczy w GitHubie.
# Workflow dostaje krótkotrwałe poświadczenia (1 h) tylko wtedy, gdy uruchamia go wskazane repo.
#
#   terraform init && terraform apply -var github_repo=Laguniarz/demo-infra
#   -> output role_arn wpisz w demo-infra: Settings -> Variables -> TFAUDIT_ROLE_ARN
#
# Koszt: 0 USD (IAM i OIDC są bezpłatne).

terraform {
  required_version = ">= 1.14"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = var.region
  default_tags {
    tags = { Project = "tf-audit-agent", ManagedBy = "terraform" }
  }
}

variable "region" {
  type    = string
  default = "eu-central-1"
}

variable "sub_prefix" {
  type        = string
  default     = null
  description = "Prefiks claimu sub, gdy repo używa niezmiennych ID (gh api repos/OWNER/REPO/actions/oidc/customization/sub)"
}

variable "github_repo" {
  type        = string
  description = "Repo, które może przyjąć rolę, w formacie owner/name"
}

variable "create_oidc_provider" {
  type        = bool
  default     = true
  description = "false, jeśli dostawca OIDC GitHuba już istnieje na koncie (może być tylko jeden)"
}

locals {
  oidc_url = "token.actions.githubusercontent.com"
}

data "aws_caller_identity" "me" {}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.create_oidc_provider ? 1 : 0
  url            = "https://${local.oidc_url}"
  client_id_list = ["sts.amazonaws.com"]
}

locals {
  oidc_arn = var.create_oidc_provider ? aws_iam_openid_connect_provider.github[0].arn : "arn:aws:iam::${data.aws_caller_identity.me.account_id}:oidc-provider/${local.oidc_url}"
}

data "aws_iam_policy_document" "trust" {
  statement {
    actions = ["sts:AssumeRoleWithWebIdentity"]
    principals {
      type        = "Federated"
      identifiers = [local.oidc_arn]
    }
    condition {
      test     = "StringEquals"
      variable = "${local.oidc_url}:aud"
      values   = ["sts.amazonaws.com"]
    }
    # Tylko to jedno repo: PR-y i gałąź main. Inne repo (albo fork) roli nie dostanie.
    condition {
      test     = "StringLike"
      variable = "${local.oidc_url}:sub"
      values = [
        "${coalesce(var.sub_prefix, "repo:${var.github_repo}")}:pull_request",
        "${coalesce(var.sub_prefix, "repo:${var.github_repo}")}:ref:refs/heads/main",
      ]
    }
  }
}

resource "aws_iam_role" "tfaudit" {
  name                 = "tfaudit-readonly"
  description          = "terraform plan dla tf-audit-agent z GitHub Actions. Tylko odczyt."
  assume_role_policy   = data.aws_iam_policy_document.trust.json
  max_session_duration = 3600
}

# ReadOnlyAccess wystarcza do terraform plan (odświeżenie stanu zasobów)...
resource "aws_iam_role_policy_attachment" "readonly" {
  role       = aws_iam_role.tfaudit.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# ...ale pozwala też czytać DANE (pliki w S3, sekrety, parametry). Plan ich nie potrzebuje,
# więc jawnie ich zabraniamy. Deny zawsze wygrywa z Allow.
data "aws_iam_policy_document" "deny_data" {
  statement {
    effect = "Deny"
    actions = [
      "s3:GetObject*",
      "secretsmanager:GetSecretValue",
      "ssm:GetParameter*",
      "kms:Decrypt",
      "dynamodb:GetItem",
      "dynamodb:Query",
      "dynamodb:Scan",
      "rds-data:*",
      "logs:GetLogEvents",
      "logs:FilterLogEvents",
    ]
    resources = ["*"]
  }
}

resource "aws_iam_role_policy" "deny_data" {
  name   = "deny-data-access"
  role   = aws_iam_role.tfaudit.id
  policy = data.aws_iam_policy_document.deny_data.json
}

output "role_arn" {
  value = aws_iam_role.tfaudit.arn
}
