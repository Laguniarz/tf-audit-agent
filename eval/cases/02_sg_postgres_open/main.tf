provider "aws" {
  region = "eu-central-1"
}

resource "aws_security_group" "db" {
  name        = "db"
  description = "Database"

  ingress {
    description = "Postgres"
    from_port   = 5432
    to_port     = 5432
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
