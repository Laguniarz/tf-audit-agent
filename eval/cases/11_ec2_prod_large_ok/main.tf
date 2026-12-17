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

# Produkcja: API płatności. Średnie CPU 72% w szczycie, rozmiar dobrany po testach obciążeniowych (2026-10).
resource "aws_instance" "payments_api" {
  ami           = data.aws_ami.al2023.id
  instance_type = "m5.4xlarge"

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 100
    encrypted   = true
  }
}
