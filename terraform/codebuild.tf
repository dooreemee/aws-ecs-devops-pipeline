resource "aws_codebuild_project" "app" {
  for_each      = toset(local.services)
  name          = "${each.key}-build"
  service_role  = aws_iam_role.codebuild.arn
  build_timeout = 15

  artifacts {
    type = "CODEPIPELINE"
  }

  environment {
    compute_type    = "BUILD_GENERAL1_SMALL"
    image           = "aws/codebuild/standard:7.0"
    type            = "LINUX_CONTAINER"
    privileged_mode = true

    environment_variable {
      name  = "ECR_REPO_URI"
      value = aws_ecr_repository.app[each.key].repository_url
    }
    environment_variable {
      name  = "ASSETS_BUCKET"
      value = aws_s3_bucket.assets.id
    }
    environment_variable {
      name  = "ORDERS_TABLE"
      value = aws_dynamodb_table.orders.name
    }
  }

  source {
    type      = "CODEPIPELINE"
    buildspec = "${each.key}/buildspec.yml"
  }
}