provider "aws" {
  region = "eu-central-1"
}

data "aws_iam_policy_document" "assume" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "thumbnailer" {
  name               = "thumbnailer"
  assume_role_policy = data.aws_iam_policy_document.assume.json
}

# Lambda robi miniatury zdjęć z jednego bucketa "acme-photos".
resource "aws_iam_role_policy" "thumbnailer" {
  name = "s3"
  role = aws_iam_role.thumbnailer.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "s3:*"
      Resource = "*"
    }]
  })
}
