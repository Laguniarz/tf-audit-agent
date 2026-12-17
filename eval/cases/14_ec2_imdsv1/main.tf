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

resource "aws_instance" "web" {
  ami           = data.aws_ami.al2023.id
  instance_type = "t3.small"

  root_block_device {
    volume_type = "gp3"
    volume_size = 20
    encrypted   = true
  }
}
