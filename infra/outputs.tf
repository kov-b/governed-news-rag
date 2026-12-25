# deploy/setup.sh prints the first two, and offers the others as the answers when it runs again.

output "github_variables" {
  description = "Where GitHub finds the service. No secrets: signing in takes a badge that only GitHub can issue."
  value = join("\n", [for name, value in {
    GOOGLE_PROJECT         = var.project
    GOOGLE_REGION          = var.region
    GOOGLE_RELEASE_ACCOUNT = google_service_account.release.email
    GOOGLE_SIGN_IN         = google_iam_workload_identity_pool_provider.github.name
  } : "gh variable set ${name} --repo ${var.github_repository} --body ${value}"])
}

output "dashboard" {
  value = "https://console.cloud.google.com/monitoring/dashboards/builder/${basename(google_monitoring_dashboard.service.id)}?project=${var.project}"
}

output "alert_email" {
  value = var.alert_email
}

output "github_repository" {
  value = var.github_repository
}

output "other_site" {
  value = var.other_site
}

output "monthly_budget" {
  value = var.monthly_budget
}
