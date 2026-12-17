provider "aws" {
  region = "eu-central-1"
}

# Dysk danych serwera plików, używany.
resource "aws_ebs_volume" "files" {
  availability_zone = "eu-central-1a"
  size              = 2000
  type              = "gp2"
  encrypted         = true
}
