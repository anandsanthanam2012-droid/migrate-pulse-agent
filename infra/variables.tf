variable "project_id" {
  description = "GCP project ID for deployment."
  type        = string
}

variable "region" {
  description = "GCP region for Cloud Run."
  type        = string
  default     = "us-central1"
}

variable "service_name" {
  description = "Cloud Run service name."
  type        = string
  default     = "migrate-pulse-agent"
}

variable "container_image" {
  description = "Artifact Registry image URI for the built agent container."
  type        = string
}

variable "gemini_secret_id" {
  description = "Secret Manager secret ID holding the Gemini API key."
  type        = string
  default     = "GOOGLE_API_KEY"
}

variable "gemini_fast_model" {
  description = "Lightweight model for structured extraction sub-agents."
  type        = string
  default     = "gemini-2.5-flash-lite"
}

variable "gemini_reasoning_model" {
  description = "Reasoning model for RAID analysis and executive synthesis."
  type        = string
  default     = "gemini-2.5-flash"
}
