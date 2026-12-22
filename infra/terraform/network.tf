locals {
  use_vpc = var.enable_direct_vpc_egress || var.db_provider == "cloudsql" || var.cache_provider == "memorystore"
}

resource "google_compute_network" "main" {
  count                   = local.use_vpc ? 1 : 0
  project                 = var.project_id
  name                    = "${var.name_prefix}-vpc"
  auto_create_subnetworks = false
}

resource "google_compute_subnetwork" "run" {
  count                    = local.use_vpc ? 1 : 0
  project                  = var.project_id
  name                     = "${var.name_prefix}-run-subnet"
  ip_cidr_range            = "10.20.0.0/24"
  region                   = var.region
  network                  = google_compute_network.main[0].id
  private_ip_google_access = true

  log_config {
    aggregation_interval = "INTERVAL_10_MIN"
    flow_sampling        = 0.5
    metadata             = "INCLUDE_ALL_METADATA"
  }
}

resource "google_compute_global_address" "private_service_range" {
  count         = (var.db_provider == "cloudsql" || var.cache_provider == "memorystore") ? 1 : 0
  project       = var.project_id
  name          = "${var.name_prefix}-psa-range"
  purpose       = "VPC_PEERING"
  address_type  = "INTERNAL"
  prefix_length = 20
  network       = google_compute_network.main[0].id
}

resource "google_service_networking_connection" "private_vpc_connection" {
  count                   = (var.db_provider == "cloudsql" || var.cache_provider == "memorystore") ? 1 : 0
  network                 = google_compute_network.main[0].id
  service                 = "servicenetworking.googleapis.com"
  reserved_peering_ranges = [google_compute_global_address.private_service_range[0].name]
}
