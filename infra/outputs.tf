output "cloud_run_uri" {
  description = "Deployed Cloud Run service URI."
  value       = google_cloud_run_v2_service.agent_service.uri
}

output "service_account_email" {
  description = "Runtime least-privilege service account email."
  value       = google_service_account.agent_sa.email
}

output "secret_name" {
  description = "Secret Manager resource name for the Gemini API key."
  value       = google_secret_manager_secret.gemini_api_key.name
}
