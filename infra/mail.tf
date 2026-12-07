# Brevo's sending domain notify.<zone>: Terraform adds it to Brevo, creates the records Brevo returns for it and asks Brevo
# to authenticate it. Nothing is created while BREVO_API_KEY is empty.
locals {
  mail_domain       = "notify.${var.cloudflare_zone_name}"
  brevo_domains_api = "https://api.brevo.com/v3/senders/domains"
  brevo_enabled     = nonsensitive(module.secrets.brevo_api_key != "")

  # The records in Brevo's answer, by their name in it.
  brevo_record_keys = ["brevo_code", "dkim_record", "dmarc_record"]
  brevo_records     = try(jsondecode(data.http.brevo_domain[0].response_body).dns_records, {})

  # Brevo names a record relative to the domain, with "@" or nothing for the domain itself.
  brevo_hosts = {
    for key in local.brevo_record_keys : key => trimsuffix(local.brevo_records[key].host_name, ".") if local.brevo_enabled
  }
  mail_dns_records = {
    for key, host in local.brevo_hosts : key => {
      name = (
        contains(["", "@"], host) ? local.mail_domain :
        endswith(host, local.mail_domain) ? host : "${host}.${local.mail_domain}"
      )
      type    = local.brevo_records[key].type
      content = local.brevo_records[key].value
    }
  }
}

# Adds the domain to Brevo when Brevo does not have it yet.
resource "terraform_data" "brevo_domain" {
  count = local.brevo_enabled ? 1 : 0
  input = local.mail_domain

  provisioner "local-exec" {
    interpreter = ["sh", "-c"]
    command     = <<-EOT
      set -eu
      status=$(curl -sS -o /dev/null -w '%%{http_code}' "${local.brevo_domains_api}/$DOMAIN" -H "api-key: $BREVO_API_KEY")
      if [ "$status" = 404 ]; then
        curl -sSf -o /dev/null -X POST "${local.brevo_domains_api}" -H "api-key: $BREVO_API_KEY" \
          -H "content-type: application/json" -d "{\"name\":\"$DOMAIN\"}"
      elif [ "$status" != 200 ]; then
        echo "Brevo answered $status for $DOMAIN." >&2
        exit 1
      fi
    EOT
    environment = {
      BREVO_API_KEY = module.secrets.brevo_api_key
      DOMAIN        = self.input
    }
  }
}

data "http" "brevo_domain" {
  count = local.brevo_enabled ? 1 : 0
  url   = "${local.brevo_domains_api}/${local.mail_domain}"

  request_headers = {
    accept    = "application/json"
    "api-key" = module.secrets.brevo_api_key
  }

  depends_on = [terraform_data.brevo_domain]

  lifecycle {
    postcondition {
      condition     = self.status_code == 200
      error_message = "Brevo has no sending domain ${local.mail_domain}; replace terraform_data.brevo_domain to add it again."
    }
  }
}

# Asks Brevo to check the records after they are created or changed. Until Brevo reports the domain as authenticated the
# apply fails, and the next apply asks again.
resource "terraform_data" "brevo_authentication" {
  count            = local.brevo_enabled ? 1 : 0
  triggers_replace = local.mail_dns_records

  provisioner "local-exec" {
    interpreter = ["sh", "-c"]
    command     = <<-EOT
      set -u
      for attempt in 1 2 3 4 5 6; do
        curl -sS -o /dev/null -X PUT "${local.brevo_domains_api}/$DOMAIN/authenticate" -H "api-key: $BREVO_API_KEY" || true
        if curl -sSf "${local.brevo_domains_api}/$DOMAIN" -H "api-key: $BREVO_API_KEY" | grep -q '"authenticated": *true'; then
          exit 0
        fi
        sleep 20
      done
      echo "Brevo has not authenticated $DOMAIN yet." >&2
      exit 1
    EOT
    environment = {
      BREVO_API_KEY = module.secrets.brevo_api_key
      DOMAIN        = local.mail_domain
    }
  }

  depends_on = [module.dns]
}
