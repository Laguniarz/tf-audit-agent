provider "aws" {
  region = "eu-central-1"
}

resource "aws_ebs_volume" "hr_docs" {
  availability_zone = "eu-central-1a"
  size              = 100
  type              = "gp3"
  encrypted         = false
}
