resource "google_cloud_run_v2_job_iam_member" "ingest_scheduler_invoker" {
  project  = google_cloud_run_v2_job.ingest.project
  location = google_cloud_run_v2_job.ingest.location
  name     = google_cloud_run_v2_job.ingest.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.ingest.email}"
}

resource "google_cloud_scheduler_job" "ingest_15m" {
  project          = var.project_id
  region           = var.region
  name             = "${var.name_prefix}-ingest-15m"
  description      = "Trigger GDELT v2 15-minute slot ingestion Cloud Run Job"
  schedule         = "*/15 * * * *"
  time_zone        = "Etc/UTC"
  attempt_deadline = "320s"

  http_target {
    http_method = "POST"
    uri         = "https://${var.region}-run.googleapis.com/apis/run.googleapis.com/v1/namespaces/${var.project_id}/jobs/${google_cloud_run_v2_job.ingest.name}:run"

    oauth_token {
      service_account_email = google_service_account.ingest.email
    }
  }
}
