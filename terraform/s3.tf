# Two buckets, mirroring the live ones. Names carry a random suffix (S3 names are
# global); the live suffixes are pinned via variables so this config maps 1:1 to
# what already exists.
#
#   - submissions: candidate source uploads (no versioning)
#   - pg-backups:  Postgres dumps from the backup CronJob (versioning ON)

variable "submissions_bucket" {
  description = "Submissions bucket name (globally unique)."
  type        = string
  default     = "octest-submissions-69rwn8g7"
}

variable "pg_backups_bucket" {
  description = "Postgres backups bucket name (globally unique)."
  type        = string
  default     = "octest-pg-backups-hpi4bad6"
}

locals {
  buckets = {
    submissions = {
      name       = var.submissions_bucket
      versioning = false
    }
    pg_backups = {
      name       = var.pg_backups_bucket
      versioning = true
    }
  }
}

resource "aws_s3_bucket" "this" {
  for_each = local.buckets
  bucket   = each.value.name

  tags = {
    Name = each.value.name
  }
}

resource "aws_s3_bucket_versioning" "this" {
  for_each = local.buckets
  bucket   = aws_s3_bucket.this[each.key].id

  versioning_configuration {
    status = each.value.versioning ? "Enabled" : "Suspended"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = local.buckets
  bucket   = aws_s3_bucket.this[each.key].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Both buckets are private; nothing is served publicly (downloads go through the
# backend with presigned URLs).
resource "aws_s3_bucket_public_access_block" "this" {
  for_each = local.buckets
  bucket   = aws_s3_bucket.this[each.key].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}
