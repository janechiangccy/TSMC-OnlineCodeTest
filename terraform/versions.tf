terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }

  # State is kept LOCAL on purpose (see README). It may contain secrets, so it is
  # gitignored and never committed. No S3/DynamoDB remote backend for this course
  # project — a single operator, no concurrent applies.
  # backend "local" {}  # implicit default; kept here as a reminder
}
