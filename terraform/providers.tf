provider "aws" {
  region  = var.region
  profile = var.aws_profile

  default_tags {
    tags = {
      Project   = "online-code-test"
      ManagedBy = "terraform"
      Env       = var.env
    }
  }
}
