variable "region" {
  description = "AWS region. The live demo runs in us-east-1 (AWS Academy Learner Lab)."
  type        = string
  default     = "us-east-1"
}

variable "aws_profile" {
  description = "Local AWS CLI profile used for plan/apply. The Learner Lab account uses 'lab'."
  type        = string
  default     = "lab"
}

variable "env" {
  description = "Environment name, used in tags."
  type        = string
  default     = "phase1"
}

variable "project" {
  description = "Short project slug, used as a name prefix."
  type        = string
  default     = "octest"
}

# ---------------------------------------------------------------------------
# EC2 / k3s node
# ---------------------------------------------------------------------------

variable "instance_type" {
  description = "EC2 instance type for the single-node k3s server."
  type        = string
  default     = "t3.large"
}

variable "key_name" {
  description = "Name of the existing EC2 key pair used for SSH (login user: ubuntu)."
  type        = string
  default     = "k3s-key"
}

variable "root_volume_gb" {
  description = "Root EBS volume size in GiB."
  type        = number
  default     = 30
}

variable "iam_instance_profile" {
  description = <<-EOT
    Name of an EXISTING IAM instance profile to attach to the node.
    AWS Academy Learner Lab forbids creating IAM roles, so the live node uses the
    lab-managed 'LabInstanceProfile'. In a real account you would instead create a
    dedicated role (see the commented block in iam.tf) and put its name here.
  EOT
  type        = string
  default     = "LabInstanceProfile"
}

variable "ssh_ingress_cidrs" {
  description = <<-EOT
    CIDRs allowed to SSH (port 22) into the node. The live SG also has 0.0.0.0/0,
    which is broad — kept here to mirror reality, but tighten it for any real deploy.
  EOT
  type        = list(string)
  default = [
    "140.114.77.132/32", # campus
    "140.114.232.75/32", # campus
    "0.0.0.0/0",         # FIXME: broad; remove for production
  ]
}

variable "subnet_id" {
  description = "Optional explicit subnet ID. If empty, the first subnet of the default VPC is used."
  type        = string
  default     = ""
}

# ---------------------------------------------------------------------------
# ECR
# ---------------------------------------------------------------------------

variable "ecr_repositories" {
  description = "Container image repositories. Mirrors the repos pushed to by the build/CD pipeline."
  type        = list(string)
  default = [
    "octest-backend",
    "judge-worker",
    "sandbox-python",
    "sandbox-cpp",
    "pg-backup",
  ]
}
