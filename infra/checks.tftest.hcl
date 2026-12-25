# terraform test: what must hold here, tried without Google. The provider only pretends.

mock_provider "google" {
  mock_data "google_cloud_run_v2_service" {
    defaults = { uri = "https://demo.example.com" }
  }
  mock_resource "google_service_account" {
    defaults = {
      name   = "projects/some-project/serviceAccounts/release@example.com"
      member = "serviceAccount:release@example.com"
    }
  }
  override_resource { # what is only taken over has to be described here
    target = google_artifact_registry_repository.images
  }
}

variables {
  project           = "some-project"
  github_repository = "somebody/something"
  alert_email       = "somebody@example.com"
  billing_account   = "000000-000000-000000"
}

run "only_this_repository_and_its_main_branch_may_release" {
  assert {
    condition = google_iam_workload_identity_pool_provider.github.attribute_condition == join(" && ", [
      "assertion.repository == 'somebody/something'",
      "assertion.ref == 'refs/heads/main'",
      "assertion.workflow_ref == 'somebody/something/.github/workflows/deploy.yml@refs/heads/main'",
    ])
    error_message = "Somebody else could sign in."
  }
  assert {
    condition     = endswith(google_service_account_iam_member.github_is_release.member, "/attribute.repository/somebody/something")
    error_message = "Another repository could act as the release account."
  }
}

run "every_alert_reaches_somebody_and_says_what_to_do" {
  assert {
    condition = alltrue([
      for alert in concat(values(google_monitoring_alert_policy.down), values(google_monitoring_alert_policy.service)) :
      alert.notification_channels == tolist([google_monitoring_notification_channel.email.name]) && length(alert.documentation[0].links) == 1
    ])
    error_message = "An alert that nobody gets, or that leaves them alone."
  }
}

run "one_site_unless_there_is_another" {
  assert {
    condition     = google_monitoring_uptime_check_config.site["demo"].http_check[0].path == "/health" && length(google_monitoring_uptime_check_config.site) == 1
    error_message = "The demo is watched at /health, and nothing else is."
  }
}

run "another_site_without_a_path" {
  variables {
    other_site = "https://other.example.com"
  }
  assert {
    condition = (
      google_monitoring_uptime_check_config.site["other"].monitored_resource[0].labels.host == "other.example.com" &&
      google_monitoring_uptime_check_config.site["other"].http_check[0].path == "/" &&
      length(google_monitoring_alert_policy.down) == 2
    )
    error_message = "The other site isn't watched as it should be."
  }
}

run "an_address_without_encryption_is_refused" {
  command = plan
  variables {
    other_site = "http://other.example.com"
  }
  expect_failures = [var.other_site]
}
