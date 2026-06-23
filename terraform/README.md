# Terraform — Online Code Test (Phase 1 infra as code)

Infrastructure-as-code for the Phase 1 cloud deployment: a single-node **k3s on
EC2** plus the supporting ECR repos and S3 buckets.

## ⚠️ This config is NOT applied to the live demo

The running demo was built **by hand** in an AWS Academy Learner Lab. This code
**describes the same infrastructure** for portfolio/reproducibility and is meant
to be `validate`d and `plan`ned — **do not `apply` it against the live account**.
Applying would try to *create a second copy* of everything (the live resources
are not in Terraform state, and they are deliberately not `import`ed).

Why not apply / import?
- Zero risk to the running demo (an `apply`/`destroy` mistake can't touch it).
- Learner Lab blocks some actions (e.g. creating IAM roles) and uses temporary,
  expiring STS credentials — not a stable target for managed state.
- The value here is a reviewable, greenfield-deployable description of the infra.

`aws_instance.k3s` also has `prevent_destroy = true` as a second guardrail.

## What it describes

| File          | Resources |
|---------------|-----------|
| `compute.tf`  | EC2 `k3s-server` (t3.large, Ubuntu 24.04, 30 GB gp3) + `user_data.sh` k3s install |
| `network.tf`  | Security group (`k3s-sg`, SSH-only — app is served via Cloudflare Tunnel) + Elastic IP |
| `ecr.tf`      | 5 ECR repos: octest-backend, judge-worker, sandbox-python, sandbox-cpp, pg-backup |
| `s3.tf`       | Submissions bucket + Postgres-backups bucket (versioned), both private + AES256 |
| `iam.tf`      | Uses lab-managed `LabInstanceProfile`; real-account role/policy shown (commented) |
| `data.tf`     | Ubuntu AMI lookup, default VPC/subnet |

## Usage

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # adjust if needed (gitignored)

terraform init       # downloads the AWS provider
terraform fmt -check  # formatting
terraform validate    # static validation (no AWS calls)
terraform plan        # shows what WOULD be created — review only, do NOT apply
```

State is **local and gitignored** (`*.tfstate`, `.terraform/`). Real variable
values go in `terraform.tfvars` (also gitignored); commit only the `.example`.
