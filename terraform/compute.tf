# Single-node k3s server — RETIRED in Phase 3 (k3s -> EKS).
# Commented out, not deleted: kept as historical record. It was never imported
# into state (Phase 3 keeps ECR/S3 under Terraform but leaves the soon-retired
# compute unmanaged), so removing it from config does NOT destroy the live node.
/*
resource "aws_instance" "k3s" {
  ami                    = data.aws_ami.ubuntu.id
  instance_type          = var.instance_type
  key_name               = var.key_name
  subnet_id              = local.subnet_id
  vpc_security_group_ids = [aws_security_group.k3s.id]
  iam_instance_profile   = var.iam_instance_profile

  # Greenfield provisioning: install k3s on first boot. The live node was built
  # by hand, so this only runs if you apply into a fresh account.
  user_data = file("${path.module}/user_data.sh")

  root_block_device {
    volume_size           = var.root_volume_gb
    volume_type           = "gp3"
    delete_on_termination = true
  }

  tags = {
    Name = "k3s-server"
  }

  # Cheap insurance against an accidental `terraform destroy` taking down the
  # demo node. Remove deliberately if you ever really want to tear it down.
  lifecycle {
    prevent_destroy = true
  }
}
*/
