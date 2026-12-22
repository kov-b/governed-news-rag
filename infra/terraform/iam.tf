# Dedicated runtime & CI/CD service accounts. Zero project-wide owner/editor roles.

resource "google_service_account" "api" {
  project      = var.project_id
  account_id   = "${var.name_prefix}-api-sa"
  display_name = "GDELT Intel API Gateway Cloud Run SA"
}

resource "google_service_account" "mcp" {
  project      = var.project_id
  account_id   = "${var.name_prefix}-mcp-sa"
  display_name = "GDELT Intel MCP Tool Server Cloud Run SA"
}

resource "google_service_account" "ingest" {
  project      = var.project_id
  account_id   = "${var.name_prefix}-ingest-sa"
  display_name = "GDELT Intel Ingestion & Migration Job SA"
}

resource "google_service_account" "deployer" {
  project      = var.project_id
  account_id   = "${var.name_prefix}-deployer-sa"
  display_name = "GDELT Intel GitHub WIF Deployer SA"
}

# Narrow telemetry emission roles (never project owner/editor).
resource "google_project_iam_member" "runtime_log_writer" {
  for_each = toset([
    google_service_account.api.email,
    google_service_account.mcp.email,
    google_service_account.ingest.email,
  ])
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${each.value}"
}

resource "google_project_iam_member" "runtime_metric_writer" {
  for_each = toset([
    google_service_account.api.email,
    google_service_account.mcp.email,
    google_service_account.ingest.email,
  ])
  project = var.project_id
  role    = "roles/monitoring.metricWriter"
  member  = "serviceAccount:${each.value}"
}

resource "google_project_iam_member" "runtime_trace_agent" {
  for_each = toset([
    google_service_account.api.email,
    google_service_account.mcp.email,
  ])
  project = var.project_id
  role    = "roles/cloudtrace.agent"
  member  = "serviceAccount:${each.value}"
}

# Deployer SA may deploy Cloud Run revisions using the runtime SAs (scoped serviceAccountUser per SA).
resource "google_service_account_iam_member" "deployer_act_as_runtime" {
  for_each = toset([
    google_service_account.api.name,
    google_service_account.mcp.name,
    google_service_account.ingest.name,
  ])
  service_account_id = each.value
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.deployer.email}"
}

# Scheduler OIDC caller permission scoped specifically to ingest-sa acting as itself.
resource "google_service_account_iam_member" "ingest_self_user" {
  service_account_id = google_service_account.ingest.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.ingest.email}"
}
