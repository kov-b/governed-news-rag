variable "project_id" {
  description = "GCP Project ID hosting gdelt-intel-rag."
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run, Artifact Registry, Secret Manager, and VPC."
  type        = string
  default     = "us-central1"
}

variable "name_prefix" {
  description = "Resource prefix applied to Cloud Run services, jobs, and service accounts."
  type        = string
  default     = "gdelt-intel"
}

variable "github_repository" {
  description = "GitHub repository allowed to impersonate deployer-sa via WIF (owner/repo)."
  type        = string
}

variable "image_uri" {
  description = "Immutable container image URI (tag or @sha256 digest) built from the repo Dockerfile."
  type        = string
}

variable "db_provider" {
  description = "PostgreSQL provider mode: 'external' (free-tier Neon/Supabase + Secret Manager) or 'cloudsql'."
  type        = string
  default     = "external"

  validation {
    condition     = contains(["external", "cloudsql"], var.db_provider)
    error_message = "db_provider must be 'external' or 'cloudsql'."
  }
}

variable "cache_provider" {
  description = "Redis cache mode: 'none', 'external' (Upstash via Secret Manager), or 'memorystore'."
  type        = string
  default     = "external"

  validation {
    condition     = contains(["none", "external", "memorystore"], var.cache_provider)
    error_message = "cache_provider must be 'none', 'external', or 'memorystore'."
  }
}

variable "enable_bigquery" {
  description = "Provision optional partitioned/clustered BigQuery dataset & table."
  type        = bool
  default     = false
}

variable "enable_direct_vpc_egress" {
  description = "Attach Direct VPC egress to api and mcp Cloud Run services."
  type        = bool
  default     = true
}

variable "llm_model" {
  description = "Primary Gemini generation model ID."
  type        = string
  default     = "gemini-3.5-flash-lite"
}

variable "abstain_rerank_threshold" {
  description = "Deterministic cross-encoder abstention probability threshold from Phase 5 tuning."
  type        = string
  default     = "0.002"
}

variable "semantic_cache_threshold" {
  description = "Semantic cache float16 cosine similarity cutoff from Phase 6 tuning."
  type        = string
  default     = "0.98"
}

variable "api_concurrency" {
  description = "Maximum concurrent requests per Cloud Run api container (sized from Phase 6 load tests)."
  type        = number
  default     = 10
}

variable "monthly_budget_usd" {
  description = "Monthly GCP billing budget cap in USD."
  type        = number
  default     = 15
}

variable "billing_account_id" {
  description = "Optional GCP Billing Account ID (creates budget alert when non-empty)."
  type        = string
  default     = ""
}

variable "alert_notification_channels" {
  description = "List of Cloud Monitoring notification channel resource names."
  type        = list(string)
  default     = []
}
