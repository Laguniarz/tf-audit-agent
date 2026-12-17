provider "aws" {
  region = "eu-central-1"
}

resource "aws_security_group" "win" {
  name        = "windows"
  description = "Windows jump host"
}

resource "aws_vpc_security_group_ingress_rule" "rdp" {
  security_group_id = aws_security_group.win.id
  description       = "RDP"
  cidr_ipv4         = "0.0.0.0/0"
  from_port         = 3389
  to_port           = 3389
  ip_protocol       = "tcp"
}
