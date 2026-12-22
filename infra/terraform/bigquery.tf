resource "google_bigquery_dataset" "gdelt" {
  count                      = var.enable_bigquery ? 1 : 0
  project                    = var.project_id
  dataset_id                 = "gdelt_intel"
  friendly_name              = "GDELT Event Analytics"
  location                   = var.region
  delete_contents_on_destroy = false
}

resource "google_bigquery_table" "events" {
  count               = var.enable_bigquery ? 1 : 0
  project             = var.project_id
  dataset_id          = google_bigquery_dataset.gdelt[0].dataset_id
  table_id            = "events"
  deletion_protection = false

  time_partitioning {
    type          = "DAY"
    field         = "event_date"
    expiration_ms = 2592000000 # 30 days matching local retention window
  }

  clustering = ["country_iso2", "cameo_root"]

  schema = jsonencode([
    { name = "event_id", type = "STRING", mode = "REQUIRED" },
    { name = "event_date", type = "DATE", mode = "REQUIRED" },
    { name = "date_added", type = "TIMESTAMP", mode = "NULLABLE" },
    { name = "country_iso2", type = "STRING", mode = "NULLABLE" },
    { name = "cameo_root", type = "STRING", mode = "NULLABLE" },
    { name = "goldstein", type = "FLOAT64", mode = "NULLABLE" },
    { name = "avg_tone", type = "FLOAT64", mode = "NULLABLE" },
    { name = "source_url", type = "STRING", mode = "NULLABLE" },
  ])
}

resource "google_bigquery_dataset_iam_member" "ingest_editor" {
  count      = var.enable_bigquery ? 1 : 0
  project    = var.project_id
  dataset_id = google_bigquery_dataset.gdelt[0].dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.ingest.email}"
}
