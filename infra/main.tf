# Everything around the service at Google: who may release, what is watched, and who is told.
# The service itself isn't here. deploy/cloud-run.sh makes it, and every release changes it.
#
# deploy/setup.sh runs this. By hand, in this folder: terraform plan, with the variables below.

terraform {
  required_version = ">= 1.7"
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12"
    }
  }
  # What Terraform made is written down in a bucket, not on one computer. setup.sh names the bucket.
  backend "gcs" {
    prefix = "infra"
  }
}

provider "google" {
  project = var.project
  region  = var.region
  # A budget belongs to the billing account, and Google still wants to know which project is asking.
  billing_project       = var.project
  user_project_override = true
}

locals {
  name = "governed-news-rag" # as in deploy/common.sh
}

# cloud-run.sh switches on what the service needs. This is what comes on top.
resource "google_project_service" "needed" {
  for_each = toset([
    "billingbudgets.googleapis.com",
    "iamcredentials.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "sts.googleapis.com",
  ])
  service = each.key
  # Something else in the project may use them too.
  disable_on_destroy = false
}

# cloud-run.sh made the store for the images, so Terraform takes it over instead of making a second.
import {
  to = google_artifact_registry_repository.images
  id = "projects/${var.project}/locations/${var.region}/repositories/${local.name}"
}

resource "google_artifact_registry_repository" "images" {
  repository_id = local.name
  location      = var.region
  format        = "DOCKER"
  lifecycle {
    prevent_destroy = true # a rollback needs the old images
  }
}

data "google_cloud_run_v2_service" "demo" {
  name     = local.name
  location = var.region
}
