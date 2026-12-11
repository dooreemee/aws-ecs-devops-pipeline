# Stage 11b: automatic S3 -> Google Cloud Storage copy, authenticated through Entra ID.
# A new object under export/ in the assets bucket triggers a Lambda that gets an Entra
# token, exchanges it with Google (workload identity federation) and uploads the object.

data "aws_s3_bucket" "assets_for_copy" {
  bucket = "mahmoud-assets-200810848308"
}

# Empty secret: the value is typed once from the command line, so it never enters
# the code, Git or the Terraform state.
resource "aws_secretsmanager_secret" "entra_client_secret" {
  name                    = "entra-gcp-federation-client-secret"
  description             = "Client secret of the GCP Federation Client app in Entra ID"
  recovery_window_in_days = 0
}

data "archive_file" "s3_to_gcs" {
  type        = "zip"
  source_file = "${path.module}/lambda/s3_to_gcs.py"
  output_path = "${path.module}/lambda/s3_to_gcs.zip"
}

resource "aws_cloudwatch_log_group" "s3_to_gcs" {
  name              = "/aws/lambda/s3-to-gcs-copy"
  retention_in_days = 7
}

resource "aws_iam_role" "s3_to_gcs" {
  name = "s3-to-gcs-lambda-role"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "s3_to_gcs" {
  name = "s3-to-gcs-lambda-policy"
  role = aws_iam_role.s3_to_gcs.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "${aws_cloudwatch_log_group.s3_to_gcs.arn}:*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject"]
        Resource = "${data.aws_s3_bucket.assets_for_copy.arn}/export/*"
      },
      {
        Effect   = "Allow"
        Action   = ["secretsmanager:GetSecretValue"]
        Resource = aws_secretsmanager_secret.entra_client_secret.arn
      }
    ]
  })
}

resource "aws_lambda_function" "s3_to_gcs" {
  function_name    = "s3-to-gcs-copy"
  role             = aws_iam_role.s3_to_gcs.arn
  runtime          = "python3.12"
  handler          = "s3_to_gcs.handler"
  filename         = data.archive_file.s3_to_gcs.output_path
  source_code_hash = data.archive_file.s3_to_gcs.output_base64sha256
  timeout          = 60
  memory_size      = 256

  environment {
    variables = {
      ENTRA_TENANT_ID     = "45a71139-5970-4044-9e49-291caf327920"
      ENTRA_CLIENT_ID     = "43675fe0-8c21-46cf-8781-42d2ee752c73"
      SECRET_ID           = aws_secretsmanager_secret.entra_client_secret.name
      GCP_AUDIENCE        = "//iam.googleapis.com/projects/873908513496/locations/global/workloadIdentityPools/entra-pool/providers/entra-provider"
      GCP_SERVICE_ACCOUNT = "s3-copy-sa@project-609ef01e-970c-41c3-957.iam.gserviceaccount.com"
      GCS_BUCKET          = "mahmoud-gcs-backup-200810"
    }
  }

  depends_on = [aws_cloudwatch_log_group.s3_to_gcs, aws_iam_role_policy.s3_to_gcs]
}

resource "aws_lambda_permission" "allow_s3" {
  statement_id  = "AllowExecutionFromS3"
  action        = "lambda:InvokeFunction"
  function_name = aws_lambda_function.s3_to_gcs.function_name
  principal     = "s3.amazonaws.com"
  source_arn    = data.aws_s3_bucket.assets_for_copy.arn
}

# Only objects under export/ trigger the copy, so files the services use do not.
resource "aws_s3_bucket_notification" "export_to_gcs" {
  bucket = data.aws_s3_bucket.assets_for_copy.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.s3_to_gcs.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "export/"
  }

  depends_on = [aws_lambda_permission.allow_s3]
}