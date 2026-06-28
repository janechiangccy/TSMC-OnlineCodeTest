output "account_id" {
  description = "AWS account the config targets."
  value       = data.aws_caller_identity.current.account_id
}

# k3s node outputs — RETIRED in Phase 3 (resources commented out in compute.tf/network.tf).
/*
output "instance_id" {
  value = aws_instance.k3s.id
}

output "public_ip" {
  description = "Elastic IP of the k3s node (SSH: ssh -i ~/.ssh/k3s-key.pem ubuntu@<ip>)."
  value       = aws_eip.k3s.public_ip
}

output "security_group_id" {
  value = aws_security_group.k3s.id
}
*/

output "ecr_repository_urls" {
  description = "Push targets for the build/CD pipeline."
  value       = { for name, r in aws_ecr_repository.repos : name => r.repository_url }
}

output "s3_buckets" {
  value = { for k, b in aws_s3_bucket.this : k => b.bucket }
}
