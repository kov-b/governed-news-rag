resource "google_cloud_run_v2_service" "mcp" {
  project             = var.project_id
  name                = "${var.name_prefix}-mcp"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  deletion_protection = false

  template {
    service_account = google_service_account.mcp.email
    timeout         = "60s"

    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }

    dynamic "vpc_access" {
      for_each = var.enable_direct_vpc_egress ? [1] : []
      content {
        network_interfaces {
          network    = google_compute_network.main[0].name
          subnetwork = google_compute_subnetwork.run[0].name
        }
        egress = "PRIVATE_RANGES_ONLY"
      }
    }

    volumes {
      name = "jwt-jwks-vol"
      secret {
        secret = google_secret_manager_secret.app["jwt-jwks"].secret_id
        items {
          version = "latest"
          path    = "jwks.json"
          mode    = 256
        }
      }
    }

    containers {
      image = var.image_uri
      args  = ["mcp"]

      ports {
        container_port = 8081
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "2Gi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      startup_probe {
        http_get {
          path = "/health"
          port = 8081
        }
        initial_delay_seconds = 5
        period_seconds        = 5
        failure_threshold     = 12
      }

      liveness_probe {
        http_get {
          path = "/health"
          port = 8081
        }
        period_seconds = 30
      }

      volume_mounts {
        name       = "jwt-jwks-vol"
        mount_path = "/app/.secrets"
      }

      env {
        name  = "APP_ENV"
        value = "prod"
      }
      env {
        name  = "FASTEMBED_CACHE_DIR"
        value = "/opt/fastembed_cache"
      }
      env {
        name  = "HF_HUB_OFFLINE"
        value = "1"
      }
      env {
        name  = "AUTH_JWKS_PATH"
        value = "/app/.secrets/jwks.json"
      }
      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["database-url-reader"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "DATABASE_URL_WRITER"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["database-url-writer"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "REDIS_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["redis-url"].secret_id
            version = "latest"
          }
        }
      }
    }
  }
}

# Only api-sa is permitted to invoke the internal MCP Cloud Run service.
resource "google_cloud_run_v2_service_iam_member" "mcp_invoker_api" {
  project  = google_cloud_run_v2_service.mcp.project
  location = google_cloud_run_v2_service.mcp.location
  name     = google_cloud_run_v2_service.mcp.name
  role     = "roles/run.invoker"
  member   = "serviceAccount:${google_service_account.api.email}"
}

resource "google_cloud_run_v2_service" "api" {
  project             = var.project_id
  name                = "${var.name_prefix}-api"
  location            = var.region
  ingress             = "INGRESS_TRAFFIC_ALL"
  deletion_protection = false

  template {
    service_account                  = google_service_account.api.email
    max_instance_request_concurrency = var.api_concurrency
    timeout                          = "120s"

    scaling {
      min_instance_count = 0
      max_instance_count = 3
    }

    dynamic "vpc_access" {
      for_each = var.enable_direct_vpc_egress ? [1] : []
      content {
        network_interfaces {
          network    = google_compute_network.main[0].name
          subnetwork = google_compute_subnetwork.run[0].name
        }
        egress = "ALL_TRAFFIC"
      }
    }

    volumes {
      name = "jwt-key-vol"
      secret {
        secret = google_secret_manager_secret.app["jwt-private-key"].secret_id
        items {
          version = "latest"
          path    = "signing_key.pem"
          mode    = 256
        }
      }
    }

    volumes {
      name = "jwt-jwks-vol"
      secret {
        secret = google_secret_manager_secret.app["jwt-jwks"].secret_id
        items {
          version = "latest"
          path    = "jwks.json"
          mode    = 256
        }
      }
    }

    containers {
      image = var.image_uri
      args  = ["api"]

      ports {
        container_port = 8080
      }

      resources {
        limits = {
          cpu    = "2"
          memory = "4Gi"
        }
        cpu_idle          = true
        startup_cpu_boost = true
      }

      startup_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        initial_delay_seconds = 5
        period_seconds        = 5
        failure_threshold     = 12
      }

      liveness_probe {
        http_get {
          path = "/health"
          port = 8080
        }
        period_seconds = 30
      }

      volume_mounts {
        name       = "jwt-key-vol"
        mount_path = "/app/.secrets/key"
      }
      volume_mounts {
        name       = "jwt-jwks-vol"
        mount_path = "/app/.secrets/jwks"
      }

      env {
        name  = "APP_ENV"
        value = "prod"
      }
      env {
        name  = "FASTEMBED_CACHE_DIR"
        value = "/opt/fastembed_cache"
      }
      env {
        name  = "HF_HUB_OFFLINE"
        value = "1"
      }
      env {
        name  = "MCP_SERVER_URL"
        value = "${google_cloud_run_v2_service.mcp.uri}/mcp"
      }
      env {
        name  = "MCP_USE_GOOGLE_ID_TOKEN"
        value = "true"
      }
      env {
        name  = "LLM_PROVIDER"
        value = "gemini"
      }
      env {
        name  = "LLM_MODEL"
        value = var.llm_model
      }
      env {
        name  = "ABSTAIN_RERANK_THRESHOLD"
        value = var.abstain_rerank_threshold
      }
      env {
        name  = "SEMANTIC_CACHE_ENABLED"
        value = var.cache_provider != "none" ? "true" : "false"
      }
      env {
        name  = "SEMANTIC_CACHE_THRESHOLD"
        value = var.semantic_cache_threshold
      }
      env {
        name  = "AUTH_PRIVATE_KEY_PATH"
        value = "/app/.secrets/key/signing_key.pem"
      }
      env {
        name  = "AUTH_JWKS_PATH"
        value = "/app/.secrets/jwks/jwks.json"
      }
      env {
        name = "GEMINI_API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["gemini-api-key"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["database-url-reader"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "DATABASE_URL_WRITER"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["database-url-writer"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "CHECKPOINT_DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["database-url-checkpoint"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "REDIS_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.app["redis-url"].secret_id
            version = "latest"
          }
        }
      }
    }
  }
}

resource "google_cloud_run_v2_job" "ingest" {
  project             = var.project_id
  name                = "${var.name_prefix}-ingest"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = google_service_account.ingest.email
      timeout         = "600s"
      max_retries     = 1

      containers {
        image = var.image_uri
        args  = ["ingest", "run-once"]

        resources {
          limits = {
            cpu    = "1"
            memory = "2Gi"
          }
        }

        env {
          name  = "APP_ENV"
          value = "prod"
        }
        env {
          name  = "FASTEMBED_CACHE_DIR"
          value = "/opt/fastembed_cache"
        }
        env {
          name  = "HF_HUB_OFFLINE"
          value = "1"
        }
        env {
          name = "DATABASE_URL"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.app["database-url-reader"].secret_id
              version = "latest"
            }
          }
        }
        env {
          name = "DATABASE_URL_WRITER"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.app["database-url-writer"].secret_id
              version = "latest"
            }
          }
        }
        env {
          name = "DATABASE_URL_MAINT"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.app["database-url-maint"].secret_id
              version = "latest"
            }
          }
        }
        env {
          name = "REDIS_URL"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.app["redis-url"].secret_id
              version = "latest"
            }
          }
        }
      }
    }
  }
}

resource "google_cloud_run_v2_job" "migrate" {
  project             = var.project_id
  name                = "${var.name_prefix}-migrate"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = google_service_account.ingest.email
      timeout         = "300s"
      max_retries     = 0

      containers {
        image = var.image_uri
        args  = ["migrate", "--target", "live"]

        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }

        env {
          name  = "APP_ENV"
          value = "prod"
        }
        env {
          name = "DATABASE_URL_OWNER"
          value_source {
            secret_key_ref {
              secret  = google_secret_manager_secret.app["database-url-owner"].secret_id
              version = "latest"
            }
          }
        }
      }
    }
  }
}

# Resource-level deployment permissions on Cloud Run services & jobs only (no roles/owner/editor).
resource "google_cloud_run_v2_service_iam_member" "deployer_services" {
  for_each = {
    api = google_cloud_run_v2_service.api.name
    mcp = google_cloud_run_v2_service.mcp.name
  }
  project  = var.project_id
  location = var.region
  name     = each.value
  role     = "roles/run.developer"
  member   = "serviceAccount:${google_service_account.deployer.email}"
}

resource "google_cloud_run_v2_job_iam_member" "deployer_jobs" {
  for_each = {
    ingest  = google_cloud_run_v2_job.ingest.name
    migrate = google_cloud_run_v2_job.migrate.name
  }
  project  = var.project_id
  location = var.region
  name     = each.value
  role     = "roles/run.developer"
  member   = "serviceAccount:${google_service_account.deployer.email}"
}
