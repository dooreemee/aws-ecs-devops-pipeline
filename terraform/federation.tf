# ---------- SAML identity provider (trusts Microsoft Entra ID) ----------
resource "aws_iam_saml_provider" "entra" {
  name                   = "EntraID"
  saml_metadata_document = file("${path.module}/entra-metadata.xml")
}

# ---------- Trust policy: only SAML logins from Entra may assume the roles ----------
data "aws_iam_policy_document" "saml_trust" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithSAML"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_saml_provider.entra.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "SAML:aud"
      values   = ["https://signin.aws.amazon.com/saml"]
    }
  }
}

# ---------- Role 1: maps to the Entra group DevOpsEngineer ----------
resource "aws_iam_role" "entra_devops_engineer" {
  name                 = "Entra-DevOpsEngineer"
  assume_role_policy   = data.aws_iam_policy_document.saml_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "entra_devops_engineer" {
  role       = aws_iam_role.entra_devops_engineer.name
  policy_arn = "arn:aws:iam::aws:policy/PowerUserAccess"
}

# ---------- Role 2: maps to the Entra group ReadOnlyAuditor ----------
resource "aws_iam_role" "entra_read_only_auditor" {
  name                 = "Entra-ReadOnlyAuditor"
  assume_role_policy   = data.aws_iam_policy_document.saml_trust.json
  max_session_duration = 3600
}

resource "aws_iam_role_policy_attachment" "entra_read_only_auditor" {
  role       = aws_iam_role.entra_read_only_auditor.name
  policy_arn = "arn:aws:iam::aws:policy/ReadOnlyAccess"
}

# ---------- Values needed for the Entra role claim in step 4 ----------
output "saml_provider_arn" {
  value = aws_iam_saml_provider.entra.arn
}

output "devops_engineer_role_arn" {
  value = aws_iam_role.entra_devops_engineer.arn
}

output "read_only_auditor_role_arn" {
  value = aws_iam_role.entra_read_only_auditor.arn
}