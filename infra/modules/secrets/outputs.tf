output "github_token" {
  description = "GitHub token that publishes the Actions secrets"
  value       = data.doppler_secrets.this.map["GITHUB_TOKEN"]
  sensitive   = true
}

output "sonar_token" {
  description = "SonarQube analysis token published as the SONAR_TOKEN Actions secret"
  value       = data.doppler_secrets.this.map["SONARQUBE_TOKEN"]
  sensitive   = true
}

output "doppler_token" {
  description = "Doppler token the pipelines read secrets with, published as the DOPPLER_TOKEN Actions secret"
  value       = data.doppler_secrets.this.map["DOPPLER_TOKEN"]
  sensitive   = true
}

output "tf_api_token" {
  description = "HCP Terraform team token published as the TF_API_TOKEN Actions secret"
  value       = data.doppler_secrets.this.map["TERRAFORM_TOKEN"]
  sensitive   = true
}

output "doppler_infra_token" {
  description = "Doppler token that reads the infra config, published as the DOPPLER_INFRA_TOKEN secret of the Ansible environments"
  value       = data.doppler_secrets.this.map["DOPPLER_INFRA_TOKEN"]
  sensitive   = true
}

output "doppler_release_token" {
  description = "Doppler token that reads the release config, published as the DOPPLER_RELEASE_TOKEN secret of the mobile-release environment; null until it is in the config"
  value       = lookup(data.doppler_secrets.this.map, "DOPPLER_RELEASE_TOKEN", null)
  sensitive   = true
}

output "cloudflare_api_token" {
  description = "Cloudflare token that edits DNS and the tunnel of the zone"
  value       = data.doppler_secrets.this.map["CLOUDFLARE_API_TOKEN"]
  sensitive   = true
}

output "brevo_api_key" {
  description = "Brevo API key that adds and authenticates the sending domain; empty until Brevo is set up"
  value       = lookup(data.doppler_secrets.this.map, "BREVO_API_KEY", "")
  sensitive   = true
}

output "mqtt_addresses" {
  description = "Public IPv4 addresses of the data sites whose EMQX the environment monitors connect to; empty until the broker is set up"
  value       = nonsensitive(compact(split(",", replace(lookup(data.doppler_secrets.this.map, "MQTT_ADDRESSES", ""), " ", ""))))
}

output "argocd_auth_token" {
  description = "Token of the Argo CD release account, published as the ARGOCD_AUTH_TOKEN Actions secret"
  value       = data.doppler_secrets.this.map["ARGOCD_AUTH_TOKEN"]
  sensitive   = true
}

output "release_app_id" {
  description = "ID of the GitHub App that cd-core releases and rolls back with, published as the RELEASE_APP_ID Actions secret"
  value       = data.doppler_secrets.this.map["RELEASE_APP_ID"]
  sensitive   = true
}

output "release_app_private_key" {
  description = "Private key of the release GitHub App, published as the RELEASE_APP_PRIVATE_KEY Actions secret"
  value       = data.doppler_secrets.this.map["RELEASE_APP_PRIVATE_KEY"]
  sensitive   = true
}
