# S3 bucket for the RAG index, shared by every task
resource "aws_s3_bucket" "index" {
  bucket = "runbook-assistant-index-sebas-avl"

  tags = {
    Name = "runbook-assistant-index"
  }
}

# Block every form of public access to the index bucket
resource "aws_s3_bucket_public_access_block" "index" {
  bucket = aws_s3_bucket.index.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

# Encrypt every object at rest with S3-managed keys
resource "aws_s3_bucket_server_side_encryption_configuration" "index" {
  bucket = aws_s3_bucket.index.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}