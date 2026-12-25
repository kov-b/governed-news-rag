# Who may put a new version online: one workflow, in one repository, on its main branch.
# GitHub vouches for the workflow each time, so there is no key that could be stolen or run out.

resource "google_service_account" "release" {
  account_id   = "${local.name}-release"
  display_name = "Puts new versions online, from GitHub."
}

# It may add images to this one store,
resource "google_artifact_registry_repository_iam_member" "release_pushes" {
  repository = google_artifact_registry_repository.images.name
  location   = var.region
  role       = "roles/artifactregistry.writer"
  member     = google_service_account.release.member
}

# change this one service,
resource "google_cloud_run_v2_service_iam_member" "release_deploys" {
  name     = data.google_cloud_run_v2_service.demo.name
  location = var.region
  role     = "roles/run.developer"
  member   = google_service_account.release.member
}

# and start it as the account it always runs as. It can't read the Claude key itself, but a version
# it puts online can. That is true for everyone who may release.
resource "google_service_account_iam_member" "release_starts_it" {
  service_account_id = "projects/${var.project}/serviceAccounts/${local.name}-run@${var.project}.iam.gserviceaccount.com"
  role               = "roles/iam.serviceAccountUser"
  member             = google_service_account.release.member
}

resource "google_iam_workload_identity_pool" "github" {
  # Google keeps the name of a deleted pool for 30 days, so it can't be made again at once.
  workload_identity_pool_id = "${local.name}-github"
  display_name              = "GitHub Actions"
  depends_on                = [google_project_service.needed]
}

resource "google_iam_workload_identity_pool_provider" "github" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  display_name                       = "GitHub"
  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
  }
  # Everybody on GitHub gets badges from this issuer. Without this line, all of them could sign in.
  # The file is named as well, so that no other workflow on main has the right to release.
  attribute_condition = join(" && ", [
    "assertion.repository == '${var.github_repository}'",
    "assertion.ref == 'refs/heads/main'",
    "assertion.workflow_ref == '${var.github_repository}/.github/workflows/deploy.yml@refs/heads/main'",
  ])
  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account_iam_member" "github_is_release" {
  service_account_id = google_service_account.release.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github.name}/attribute.repository/${var.github_repository}"
}
