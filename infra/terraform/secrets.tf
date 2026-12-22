# Secret containers ONLY. Secret values must NEVER exist in HCL or Terraform state;
# populate versions out-of-band using `gcloud secrets versions add`.

locals {
  secret_ids = toset([
    "database-url-reader",
    "database-url-writer",
    "database-url-owner",
    "database-url-checkpoint",
    "database-url-auditor",
    "database-url-maint",
    "redis-url",
    "gemini-api-key",
    "jwt-private-key",
    "jwt-jwks",
  ])

  api_secret_ids = toset([
    "database-url-reader",
    "database-url-writer",
    "database-url-checkpoint",
    "redis-url",
    "gemini-api-key",
    "jwt-private-key",
    "jwt-jwks",
  ])

  mcp_secret_ids = toset([
    "database-url-reader",
    "database-url-writer",
    "redis-url",
    "jwt-jwks",
  ])

  ingest_secret_ids = toset([
    "database-url-reader",
    "database-url-writer",
    "database-url-owner",
    "database-url-maint",
    "redis-url",
  ])
}

resource "google_secret_manager_secret" "app" {
  for_each  = local.secret_ids
  project   = var.project_id
  secret_id = "${var.name_prefix}-${each.value}"

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "api_access" {
  for_each  = local.api_secret_ids
  project   = var.project_id
  secret_id = google_secret_manager_secret.app[each.value].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.api.email}"
}

resource "google_secret_manager_secret_iam_member" "mcp_access" {
  for_each  = local.mcp_secret_ids
  project   = var.project_id
  secret_id = google_secret_manager_secret.app[each.value].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.mcp.email}"
}

resource "google_secret_manager_secret_iam_member" "ingest_access" {
  for_each  = local.ingest_secret_ids
  project   = var.project_id
  secret_id = google_secret_manager_secret.app[each.value].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.ingest.email}"
}
