variable "project_id" {
  description = "GCP Project ID hosting gdelt-intel-rag infrastructure."
  type        = string
}

variable "region" {
  description = "Primary GCP region for Terraform state bucket and regional APIs."
  type        = string
  default     = "us-central1"
}

variable "state_bucket_name" {
  description = "Globally unique GCS bucket name for Terraform remote state."
  type        = string
}

variable "enable_sql_api" {
  description = "Enable Cloud SQL Admin API when db_provider == 'cloudsql'."
  type        = bool
  default     = false
}

variable "enable_redis_api" {
  description = "Enable Memorystore for Redis API when cache_provider == 'memorystore'."
  type        = bool
  default     = false
}

variable "enable_bigquery_api" {
  description = "Enable BigQuery API when analytical exports are enabled."
  type        = bool
  default     = false
}
