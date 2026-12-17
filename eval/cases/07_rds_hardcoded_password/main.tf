provider "aws" {
  region = "eu-central-1"
}

resource "aws_db_instance" "billing" {
  identifier          = "billing"
  engine              = "postgres"
  instance_class      = "db.t4g.medium"
  allocated_storage   = 50
  username            = "billing"
  password            = "Billing2026!"
  storage_encrypted   = true
  skip_final_snapshot = true
}
