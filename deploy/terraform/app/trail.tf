# The audit trail (var.audit_trail; design: Retention and audit, Tamper resistance): a CloudTrail trail of the BMU's
# own that records every write to the audit table and to audit/ in the staging bucket (data events), into a bucket of
# its own that the task roles can't reach. Control Tower's organisation trail records management events only, so
# without this a change to an audit entry or file made outside the app leaves no record. This trail records data
# events only: management events are already in the organisation trail, and a second copy would be charged.
#
# The ARNs are built from names, not taken from the resources, so the trail's selectors and the bucket's policy are
# known at plan time (and in terraform test).

locals {
  audit_trail_name   = "${local.name}-audit"
  audit_trail_arn    = "arn:${local.partition}:cloudtrail:${var.region}:${local.account_id}:trail/${local.audit_trail_name}"
  audit_trail_bucket = "${local.name}-audit-trail-${local.account_id}-${var.region}"
  audit_files_prefix = "arn:${local.partition}:s3:::${local.staging_bucket}/audit/"
  audit_table_arn    = "arn:${local.partition}:dynamodb:${var.region}:${local.account_id}:table/${local.name}-audit"
  # How long the trail's log files are kept: longer than the audit entries and files they describe (365 days).
  audit_trail_days = 730
}

resource "aws_s3_bucket" "audit_trail" {
  count         = var.audit_trail ? 1 : 0
  bucket        = local.audit_trail_bucket
  force_destroy = !var.protect_data
}

resource "aws_s3_bucket_ownership_controls" "audit_trail" {
  count  = var.audit_trail ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "audit_trail" {
  count  = var.audit_trail ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "audit_trail" {
  count  = var.audit_trail ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256" # SSE-S3; SSE-KMS would need a key whose policy lets CloudTrail use it
    }
  }
}

resource "aws_s3_bucket_versioning" "audit_trail" {
  count  = var.audit_trail ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id

  versioning_configuration {
    status = "Enabled"
  }
}

# With audit_object_lock (production), every log file is locked for a year in governance mode, as the audit files
# are: here a default retention is right, since the bucket holds nothing else. Turned on in place, as for the staging
# bucket (s3.tf), so turning audit_object_lock on later doesn't replace the bucket.
resource "aws_s3_bucket_object_lock_configuration" "audit_trail" {
  count  = var.audit_trail && var.audit_object_lock ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id

  object_lock_enabled = "Enabled"

  rule {
    default_retention {
      mode = "GOVERNANCE"
      days = 365
    }
  }

  depends_on = [aws_s3_bucket_versioning.audit_trail]
}

resource "aws_s3_bucket_lifecycle_configuration" "audit_trail" {
  count  = var.audit_trail ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id

  rule {
    id     = "expire-trail-logs"
    status = "Enabled"

    filter {}

    expiration {
      days = local.audit_trail_days
    }

    noncurrent_version_expiration {
      noncurrent_days = 1
    }
  }

  depends_on = [aws_s3_bucket_versioning.audit_trail]
}

data "aws_iam_policy_document" "audit_trail_bucket" {
  count = var.audit_trail ? 1 : 0

  # The two statements CloudTrail needs, limited to this trail.
  statement {
    sid       = "CloudTrailAclCheck"
    actions   = ["s3:GetBucketAcl"]
    resources = [aws_s3_bucket.audit_trail[0].arn]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.audit_trail_arn]
    }
  }

  statement {
    sid       = "CloudTrailWrite"
    actions   = ["s3:PutObject"]
    resources = ["${aws_s3_bucket.audit_trail[0].arn}/AWSLogs/${local.account_id}/*"]

    principals {
      type        = "Service"
      identifiers = ["cloudtrail.amazonaws.com"]
    }

    condition {
      test     = "StringEquals"
      variable = "aws:SourceArn"
      values   = [local.audit_trail_arn]
    }

    condition {
      test     = "StringEquals"
      variable = "s3:x-amz-acl"
      values   = ["bucket-owner-full-control"]
    }
  }

  # The web app and the worker are the audit log's only writers, so they must never reach its record of writes.
  # Their policies grant nothing here anyway (iam.tf); this Deny holds even if one ever did.
  statement {
    sid       = "NotTheTaskRoles"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.audit_trail[0].arn, "${aws_s3_bucket.audit_trail[0].arn}/*"]

    principals {
      type        = "AWS"
      identifiers = [aws_iam_role.web.arn, aws_iam_role.worker.arn]
    }
  }

  statement {
    sid       = "TlsOnly"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.audit_trail[0].arn, "${aws_s3_bucket.audit_trail[0].arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "audit_trail" {
  count  = var.audit_trail ? 1 : 0
  bucket = aws_s3_bucket.audit_trail[0].id
  policy = data.aws_iam_policy_document.audit_trail_bucket[0].json

  depends_on = [aws_s3_bucket_public_access_block.audit_trail]
}

resource "aws_cloudtrail" "audit" {
  count          = var.audit_trail ? 1 : 0
  name           = local.audit_trail_name
  s3_bucket_name = aws_s3_bucket.audit_trail[0].id

  # The audit table and bucket are in one region; IAM and the other global services' events are management events,
  # which the organisation trail already has.
  is_multi_region_trail         = false
  include_global_service_events = false
  enable_log_file_validation    = true # digest files show whether a log file was changed or removed
  enable_logging                = true

  # Writes only (readOnly false): PutObject, DeleteObject, PutObjectRetention… on audit files, and PutItem,
  # UpdateItem, DeleteItem, BatchWriteItem… on the audit table. The app's own writes are recorded too, so a change by
  # anyone else stands out by who made it. Nobody reads the audit files, and reads change nothing.
  advanced_event_selector {
    name = "Writes to the audit files"

    field_selector {
      field  = "eventCategory"
      equals = ["Data"]
    }

    field_selector {
      field  = "resources.type"
      equals = ["AWS::S3::Object"]
    }

    field_selector {
      field       = "resources.ARN"
      starts_with = [local.audit_files_prefix]
    }

    field_selector {
      field  = "readOnly"
      equals = ["false"]
    }
  }

  advanced_event_selector {
    name = "Writes to the audit table"

    field_selector {
      field  = "eventCategory"
      equals = ["Data"]
    }

    field_selector {
      field  = "resources.type"
      equals = ["AWS::DynamoDB::Table"]
    }

    field_selector {
      field  = "resources.ARN"
      equals = [local.audit_table_arn]
    }

    field_selector {
      field  = "readOnly"
      equals = ["false"]
    }
  }

  # CloudTrail checks the bucket's policy when the trail is created.
  depends_on = [aws_s3_bucket_policy.audit_trail]
}
