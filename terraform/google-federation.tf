locals {
  entra_tenant_id = "45a71139-5970-4044-9e49-291caf327920"
  entra_client_id = "43675fe0-8c21-46cf-8781-42d2ee752c73"
}

# Pool that holds the outside (Entra) identities
resource "google_iam_workload_identity_pool" "entra" {
  workload_identity_pool_id = "entra-pool"
  display_name              = "Entra ID pool"
  depends_on                = [google_project_service.apis]
}

# Tells Google to trust tokens issued by your Entra tenant
resource "google_iam_workload_identity_pool_provider" "entra" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.entra.workload_identity_pool_id
  workload_identity_pool_provider_id = "entra-provider"
  display_name                       = "Entra ID tenant"

  attribute_mapping = {
    "google.subject" = "assertion.sub"
  }

  oidc {
    issuer_uri        = "https://login.microsoftonline.com/${local.entra_tenant_id}/v2.0"
    allowed_audiences = [local.entra_client_id, "api://${local.entra_client_id}"]
  }
}

# The Google identity that actually writes to the bucket
resource "google_service_account" "copy" {
  account_id   = "s3-copy-sa"
  display_name = "S3 to GCS copy"
  depends_on   = [google_project_service.apis]
}

resource "google_storage_bucket_iam_member" "copy_writer" {
  bucket = google_storage_bucket.backup.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.copy.email}"
}

# Lets identities from the Entra pool act as that service account
resource "google_service_account_iam_member" "entra_impersonation" {
  service_account_id = google_service_account.copy.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.entra.name}/*"
}

output "gcp_wif_provider" {
  value = google_iam_workload_identity_pool_provider.entra.name
}

output "gcp_service_account_email" {
  value = google_service_account.copy.email
}