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

# Środowisko dev dla 2 programistów, używane w godzinach pracy. Średnie CPU 3%.
resource "aws_instance" "dev" {
  ami           = data.aws_ami.al2023.id
  instance_type = "m5.4xlarge"

  metadata_options {
    http_tokens = "required"
  }

  root_block_device {
    volume_type = "gp3"
    volume_size = 50
    encrypted   = true
  }
}
