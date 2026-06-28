# ---------------------------------------------------------------------------
# EKS — Phase 3
#
# Replaces the self-managed k3s node (compute.tf) with a managed control plane
# plus a managed node group. The data-plane (RDS/ElastiCache) and image/object
# stores (ECR/S3) are unchanged — only the compute substrate moves.
#
# This file is built in stages:
#   Stage 1 (this commit): data sources only — look up the existing IAM roles
#                          and the AZ-scoped subnets the cluster will live in.
#   Stage 2: aws_eks_cluster (control plane)
#   Stage 3: aws_eks_node_group (workers)
# ---------------------------------------------------------------------------

# Existing lab-managed roles. Looked up by name (set in terraform.tfvars) so the
# account-specific suffix never lands in committed code, and so plan fails fast
# if the name is wrong rather than at create time.
data "aws_iam_role" "eks_cluster" {
  name = var.eks_cluster_role_name
}

data "aws_iam_role" "eks_node" {
  name = var.eks_node_role_name
}

# Subnets selected by AZ instead of hardcoded IDs: this both excludes us-east-1e
# by construction and stays portable if the account's subnet IDs ever change.
data "aws_subnets" "eks" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.default.id]
  }

  filter {
    name   = "availability-zone"
    values = var.eks_azs
  }
}

# ---------------------------------------------------------------------------
# Stage 2: control plane. AWS-managed — we don't get an EC2 for it, we declare
# the version, the IAM identity it assumes, and which subnets it plants its
# cross-AZ ENIs in. role_arn / subnet_ids come from the data sources above.
# ---------------------------------------------------------------------------
resource "aws_eks_cluster" "this" {
  name     = var.eks_cluster_name
  version  = var.eks_version
  role_arn = data.aws_iam_role.eks_cluster.arn

  vpc_config {
    subnet_ids = data.aws_subnets.eks.ids
  }
}

# ---------------------------------------------------------------------------
# Stage 3: managed node group. We declare a desired count and an instance type;
# EKS runs an Auto Scaling Group + launch template under the hood and keeps the
# node count met (replaces dead nodes). cluster_name references the cluster
# resource so Terraform builds the cluster first, then the nodes.
# ---------------------------------------------------------------------------
resource "aws_eks_node_group" "this" {
  cluster_name    = aws_eks_cluster.this.name
  node_group_name = "octest-ng"
  node_role_arn   = data.aws_iam_role.eks_node.arn
  subnet_ids      = data.aws_subnets.eks.ids
  instance_types  = [var.eks_node_instance_type]

  scaling_config {
    desired_size = var.eks_node_desired_size
    min_size     = var.eks_node_min_size
    max_size     = var.eks_node_max_size
  }
}
