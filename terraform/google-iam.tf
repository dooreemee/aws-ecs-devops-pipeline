# DevOps engineer: can manage Cloud Storage and view the project
resource "google_project_iam_member" "devops_storage" {
  project = "project-609ef01e-970c-41c3-957"
  role    = "roles/storage.admin"
  member  = "user:devops.user@hasnaa.shop"
}

resource "google_project_iam_member" "devops_viewer" {
  project = "project-609ef01e-970c-41c3-957"
  role    = "roles/viewer"
  member  = "user:devops.user@hasnaa.shop"
}

# Auditor: read-only
resource "google_project_iam_member" "auditor_viewer" {
  project = "project-609ef01e-970c-41c3-957"
  role    = "roles/viewer"
  member  = "user:auditor.user@hasnaa.shop"
}

resource "google_project_iam_member" "auditor_objects" {
  project = "project-609ef01e-970c-41c3-957"
  role    = "roles/storage.objectViewer"
  member  = "user:auditor.user@hasnaa.shop"
}