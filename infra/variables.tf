# deploy/setup.sh asks for these. None of them is a secret, and none is written into a file here.

variable "project" {
  description = "The Google Cloud project that the service is in"
  type        = string
}

variable "region" {
  description = "Where the service is"
  type        = string
  default     = "us-west1"
}

variable "github_repository" {
  description = "The one repository that may release, spelled exactly as on GitHub: owner/name"
  type        = string
  validation {
    condition     = can(regex("^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$", var.github_repository))
    error_message = "Write it as owner/name."
  }
}

variable "alert_email" {
  description = "Who is told when something is wrong"
  type        = string
  validation {
    condition     = can(regex("^[^@ ]+@[^@ ]+\\.[^@ ]+$", var.alert_email))
    error_message = "That is no e-mail address."
  }
}

variable "other_site" {
  description = "Another site to watch, with https://. Empty: none"
  type        = string
  default     = ""
  validation {
    condition     = var.other_site == "" || can(regex("^https://[^/ ]+(/[^ ]*)?$", var.other_site))
    error_message = "It has to begin with https://."
  }
}

variable "billing_account" {
  description = "Who pays Google, such as 000000-000000-000000"
  type        = string
}

variable "monthly_budget" {
  description = "Say so when a month at Google costs more, in the currency of the billing account. 0: never"
  type        = number
  default     = 50
}
