output "api_service_url" {
  description = "Public Cloud Run URL for gdelt-intel API Gateway."
  value       = google_cloud_run_v2_service.api.uri
}

output "mcp_internal_url" {
  description = "Internal-only Cloud Run URL for gdelt-intel MCP server (IAM + internal ingress)."
  value       = google_cloud_run_v2_service.mcp.uri
}

output "artifact_registry_repository" {
  description = "Artifact Registry repository URI for Docker images."
  value       = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.app.repository_id}"
}

output "workload_identity_provider" {
  description = "WIF provider resource name for GitHub Actions deploy.yml (`WIF_PROVIDER`)."
  value       = google_iam_workload_identity_pool_provider.github_oidc.name
}

output "deployer_service_account" {
  description = "Deployer service account email for GitHub Actions (`WIF_SERVICE_ACCOUNT`)."
  value       = google_service_account.deployer.email
}
