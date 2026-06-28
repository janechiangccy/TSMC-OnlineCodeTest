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

# ---------------------------------------------------------------------------
# EKS (Phase 3 — managed control plane, replaces the self-managed k3s node)
# ---------------------------------------------------------------------------

variable "eks_cluster_name" {
  description = "Name of the EKS cluster."
  type        = string
  default     = "octest-eks"
}

variable "eks_version" {
  description = "Kubernetes version for the EKS control plane. List valid values with: aws eks describe-cluster-versions."
  type        = string
  default     = "1.32"
}

variable "eks_cluster_role_name" {
  description = <<-EOT
    Name of the EXISTING IAM role for the EKS control plane. AWS Academy Learner
    Lab forbids creating IAM roles, so we reference the lab-managed
    'LabEksClusterRole'. The real name has an account-specific suffix, so it is
    set in terraform.tfvars (gitignored), not defaulted here.
  EOT
  type        = string
}

variable "eks_node_role_name" {
  description = <<-EOT
    Name of the EXISTING IAM role for the worker nodes ('LabEksNodeRole'). It
    carries the ECR-read permission, so nodes pull images without an ecr-secret.
    Set in terraform.tfvars (account-specific suffix).
  EOT
  type        = string
}

variable "eks_azs" {
  description = <<-EOT
    Availability Zones whose default-VPC subnets host the cluster ENIs and nodes.
    EKS needs >=2 AZs. us-east-1e is excluded on purpose: its subnets were
    rejected by RDS/ElastiCache subnet groups in Phase 2 and EKS often won't
    schedule there either. 1a+1b also co-locate nodes with the RDS/ElastiCache
    subnet group, minimising cross-AZ traffic.
  EOT
  type        = list(string)
  default     = ["us-east-1a", "us-east-1b"]
}

variable "eks_node_instance_type" {
  description = <<-EOT
    Worker node instance type. Learner Lab allows nano..large only; t3.medium
    (2 vCPU) gives ~17 pods/node, enough for backend + judge-worker + judge Jobs
    + system pods. Stay well under the lab's 9-instance / 32-vCPU cap.
  EOT
  type        = string
  default     = "t3.medium"
}

variable "eks_node_desired_size" {
  description = "Desired number of worker nodes (2 = one per AZ, basic HA)."
  type        = number
  default     = 2
}

variable "eks_node_min_size" {
  description = "Minimum worker nodes the EKS-managed ASG keeps."
  type        = number
  default     = 1
}

variable "eks_node_max_size" {
  description = "Maximum worker nodes the EKS-managed ASG may scale to."
  type        = number
  default     = 3
}
