provider "aws" {
  region = "eu-central-1"
}

# Baza do testów integracyjnych, czyszczona co noc. Max 2 GB danych.
resource "aws_db_instance" "itest" {
  identifier                  = "itest"
  engine                      = "postgres"
  instance_class              = "db.r6g.4xlarge"
  allocated_storage           = 20
  username                    = "itest"
  manage_master_user_password = true
  storage_encrypted           = true
  skip_final_snapshot         = true
}
