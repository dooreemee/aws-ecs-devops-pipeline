provider "google" {
  project = "project-609ef01e-970c-41c3-957"
  region  = "australia-southeast1"
}

locals {
  gcp_apis = [
    "storage.googleapis.com",
    "iam.googleapis.com",
    "iamcredentials.googleapis.com",
    "sts.googleapis.com",
    "cloudresourcemanager.googleapis.com",
  ]
}

# Turn on the Google APIs this project needs
resource "google_project_service" "apis" {
  for_each           = toset(local.gcp_apis)
  service            = each.key
  disable_on_destroy = false
}

# Cloud Storage bucket that receives the copy of the AWS S3 assets
resource "google_storage_bucket" "backup" {
  name                        = "mahmoud-gcs-backup-200810"
  location                    = "australia-southeast1"
  uniform_bucket_level_access = true
  force_destroy               = true

  versioning {
    enabled = true
  }

  depends_on = [google_project_service.apis]
}

output "gcs_backup_bucket" {
  value = google_storage_bucket.backup.name
}