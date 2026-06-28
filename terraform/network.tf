# k3s node networking (SG + EIP) — RETIRED in Phase 3 (k3s -> EKS).
# Commented out, not deleted; never imported into state, so removing it does not
# touch the live SG/EIP. EKS gets its own SG (managed by aws_eks_cluster) and
# needs no EIP (nodes use auto-assigned public IPs in the public subnets).
/*
# Security group for the k3s node. The live SG ("k3s-sg") only opens SSH:
# the app is reached over an outbound Cloudflare Tunnel, so no 80/443 ingress
# is needed. NodePorts are reached by SSH-tunneling, not by opening them here.
resource "aws_security_group" "k3s" {
  name        = "${var.project}-k3s-sg"
  description = "k3s ssh access"
  vpc_id      = data.aws_vpc.default.id

  ingress {
    description = "SSH"
    from_port   = 22
    to_port     = 22
    protocol    = "tcp"
    cidr_blocks = var.ssh_ingress_cidrs
  }

  egress {
    description = "All outbound (k3s pulls images, Cloudflare Tunnel, S3, ECR)"
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }

  tags = {
    Name = "${var.project}-k3s-sg"
  }
}

# Elastic IP so the node keeps a stable public address across stop/start.
resource "aws_eip" "k3s" {
  domain = "vpc"

  tags = {
    Name = "${var.project}-k3s-eip"
  }
}

resource "aws_eip_association" "k3s" {
  instance_id   = aws_instance.k3s.id
  allocation_id = aws_eip.k3s.id
}
*/
