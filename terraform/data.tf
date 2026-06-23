data "aws_caller_identity" "current" {}

# Latest Canonical Ubuntu 24.04 (noble) amd64 image. The live node was launched
# from ami-0f8a61b66d1accaee, which is one build of exactly this query.
data "aws_ami" "ubuntu" {
  most_recent = true
  owners      = ["099720109477"] # Canonical

  filter {
    name   = "name"
    values = ["ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"]
  }

  filter {
    name   = "virtualization-type"
    values = ["hvm"]
  }
}

# Learner Lab runs in the account's default VPC; mirror that instead of creating
# a new VPC (keeps this config close to the real, hand-built environment).
data "aws_vpc" "default" {
  default = true
}

data "aws_subnets" "default" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }
}

locals {
  subnet_id = var.subnet_id != "" ? var.subnet_id : data.aws_subnets.default.ids[0]
}
