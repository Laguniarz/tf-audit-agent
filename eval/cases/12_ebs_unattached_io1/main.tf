provider "aws" {
  region = "eu-central-1"
}

# Dysk po starym serwerze raportów, odpięty w marcu 2026. Nikt go nie używa.
resource "aws_ebs_volume" "old_reports" {
  availability_zone = "eu-central-1a"
  size              = 500
  type              = "io1"
  iops              = 3000
  encrypted         = true
}
