# ---------------------------------------------------------------------------
# IAM
# ---------------------------------------------------------------------------
# AWS Academy Learner Lab DOES NOT allow creating IAM roles/policies, so the
# live node attaches the lab-managed "LabInstanceProfile" (see
# var.iam_instance_profile, used in compute.tf).
#
# The block below is what you WOULD write in a real account: a dedicated role
# the node assumes, scoped to pull from ECR and read/write the project's S3
# buckets. It is commented out so `terraform plan` stays clean in Learner Lab.
# To use it: uncomment, then set `iam_instance_profile = aws_iam_instance_profile.k3s[0].name`.
#
# data "aws_iam_policy_document" "ec2_assume" {
#   statement {
#     actions = ["sts:AssumeRole"]
#     principals {
#       type        = "Service"
#       identifiers = ["ec2.amazonaws.com"]
#     }
#   }
# }
#
# resource "aws_iam_role" "k3s" {
#   name               = "${var.project}-k3s-node"
#   assume_role_policy = data.aws_iam_policy_document.ec2_assume.json
# }
#
# data "aws_iam_policy_document" "node" {
#   statement {
#     sid       = "EcrPull"
#     actions   = [
#       "ecr:GetAuthorizationToken",
#       "ecr:BatchGetImage",
#       "ecr:GetDownloadUrlForLayer",
#       "ecr:BatchCheckLayerAvailability",
#     ]
#     resources = ["*"]
#   }
#   statement {
#     sid     = "S3ProjectBuckets"
#     actions = ["s3:GetObject", "s3:PutObject", "s3:ListBucket", "s3:DeleteObject"]
#     resources = flatten([
#       for b in aws_s3_bucket.this : [b.arn, "${b.arn}/*"]
#     ])
#   }
# }
#
# resource "aws_iam_role_policy" "node" {
#   name   = "${var.project}-k3s-node"
#   role   = aws_iam_role.k3s.id
#   policy = data.aws_iam_policy_document.node.json
# }
#
# resource "aws_iam_instance_profile" "k3s" {
#   name = "${var.project}-k3s-node"
#   role = aws_iam_role.k3s.name
# }
