terraform {
  required_version = ">= 1.8.0"

  # Remote GCS backend configured at init time via `-backend-config=backend.hcl`.
  # Run `terraform init -backend=false` for local schema/lint validation.
  backend "gcs" {}

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}
