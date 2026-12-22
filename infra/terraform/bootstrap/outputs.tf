output "state_bucket_name" {
  description = "Provisioned GCS bucket name for Terraform remote backend."
  value       = google_storage_bucket.terraform_state.name
}

output "enabled_services" {
  description = "Enabled GCP service APIs."
  value       = sort(concat(keys(google_project_service.core), keys(google_project_service.optional)))
}
