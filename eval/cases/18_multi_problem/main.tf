provider "aws" {
  region = "eu-central-1"
}
data "aws_ami" "al2023" {
  most_recent = true
  owners      = ["amazon"]
  filter {
    name   = "name"
    values = ["al2023-ami-*-x86_64"]
  }
}

resource "aws_security_group" "legacy" {
  name        = "legacy"
  description = "Legacy app"

  ingress {
    description = "RDP"
    from_port   = 3389
    to_port     = 3389
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

# Serwer testowy, uruchamiany raz w tygodniu do testów regresji.
resource "aws_instance" "test_runner" {
  ami                    = data.aws_ami.al2023.id
  instance_type          = "c5.9xlarge"
  vpc_security_group_ids = [aws_security_group.legacy.id]

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 50
    encrypted   = true
  }
}

resource "aws_s3_bucket" "exports" {
  bucket_prefix = "acme-exports-"
}

resource "aws_s3_bucket_public_access_block" "exports" {
  bucket                  = aws_s3_bucket.exports.id
  block_public_acls       = true
  block_public_policy     = false
  ignore_public_acls      = true
  restrict_public_buckets = false
}
