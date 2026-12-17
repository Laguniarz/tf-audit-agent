provider "aws" {
  region = "eu-central-1"
}

# Publiczny load balancer sklepu internetowego. Ruch HTTPS z internetu jest zamierzony.
resource "aws_security_group" "public_lb" {
  name        = "shop-public-lb"
  description = "Public HTTPS load balancer"

  ingress {
    description = "HTTPS from the internet"
    from_port   = 443
    to_port     = 443
    protocol    = "tcp"
    cidr_blocks = ["0.0.0.0/0"]
  }
}
