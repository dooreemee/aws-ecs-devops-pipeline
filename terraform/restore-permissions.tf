# service2 restore button: lets the service2 task start a restore of the orders
# backup into a NEW table (orders-restored), watch the job, and read the copy.
# It cannot delete anything and cannot write to the live table through this policy.

data "aws_iam_policy_document" "service2_restore" {
  statement {
    sid       = "ListOrdersRecoveryPoints"
    actions   = ["backup:ListRecoveryPointsByBackupVault"]
    resources = ["arn:aws:backup:*:*:backup-vault:devops-backup-vault"]
  }

  # These AWS Backup restore actions do not scope reliably to a single resource.
  statement {
    sid = "StartAndWatchRestore"
    actions = [
      "backup:GetRecoveryPointRestoreMetadata",
      "backup:StartRestoreJob",
      "backup:DescribeRestoreJob",
    ]
    resources = ["*"]
  }

  # The task may hand only the backup role to the AWS Backup service.
  statement {
    sid       = "PassBackupRoleToBackup"
    actions   = ["iam:PassRole"]
    resources = ["arn:aws:iam::*:role/devops-backup-role"]
    condition {
      test     = "StringEquals"
      variable = "iam:PassedToService"
      values   = ["backup.amazonaws.com"]
    }
  }

  # Read-only access to the restored copy.
  statement {
    sid       = "ReadRestoredTable"
    actions   = ["dynamodb:DescribeTable", "dynamodb:Scan"]
    resources = [replace(aws_dynamodb_table.orders.arn, "/orders$/", "orders-restored")]
  }
}

resource "aws_iam_role_policy" "service2_restore" {
  name   = "service2-restore"
  role   = "service2-task-role"
  policy = data.aws_iam_policy_document.service2_restore.json
}
