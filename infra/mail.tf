# Brevo's sending domain notify.<zone>: Terraform adds it to Brevo, creates the records Brevo returns for it and asks Brevo
# to authenticate it. Nothing is created while BREVO_API_KEY is empty.
locals {
  mail_subdomain    = "notify"
  mail_domain       = "${local.mail_subdomain}.${var.cloudflare_zone_name}"
  brevo_domains_api = "https://api.brevo.com/v3/senders/domains"
  brevo_enabled     = nonsensitive(module.secrets.brevo_api_key != "")

  # Every record in Brevo's answer, by its name in it, such as brevo_code, dkim1Record and dmarc_record. Brevo leaves the
  # kinds of record it does not use for the domain null. Before Brevo has the domain there is no answer and no record.
  brevo_answer  = local.brevo_enabled ? data.http.brevo_domain[0] : null
  brevo_records = try(local.brevo_answer.status_code == 200 ? jsondecode(local.brevo_answer.response_body).dns_records : {}, {})

  brevo_hosts = {
    for key, record in local.brevo_records : key => trimsuffix(record.host_name, ".") if record != null
  }

  # Brevo names a record relative to the zone when it ends with the subdomain, such as _dmarc.notify, and otherwise
  # relative to the domain, such as brevo1._domainkey, with "@" or nothing for the domain itself.
  mail_dns_records = {
    for key, host in local.brevo_hosts : key => {
      name = (
        contains(["", "@"], host) ? local.mail_domain :
        endswith(host, var.cloudflare_zone_name) ? host :
        host == local.mail_subdomain || endswith(host, ".${local.mail_subdomain}") ? "${host}.${var.cloudflare_zone_name}" :
        "${host}.${local.mail_domain}"
      )
      type    = local.brevo_records[key].type
      content = local.brevo_records[key].value
    }
  }
}

# Adds the domain to Brevo when Brevo does not have it yet. Its records are created by the next apply.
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

  lifecycle {
    postcondition {
      condition     = contains([200, 404], self.status_code)
      error_message = "Brevo answered ${self.status_code} for the sending domain ${local.mail_domain}."
    }
  }
}

# Asks Brevo to check the records after they are created or changed. Until Brevo reports the domain as authenticated the
# apply fails, and the next apply asks again.
resource "terraform_data" "brevo_authentication" {
  count            = length(local.mail_dns_records) > 0 ? 1 : 0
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
