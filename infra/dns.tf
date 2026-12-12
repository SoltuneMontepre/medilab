locals {
  web_hostnames = {
    lims        = "lims.${var.cloudflare_zone_name}"
    argocd      = "argocd.${var.cloudflare_zone_name}"
    mail        = "mail.${var.cloudflare_zone_name}"
    cloudbeaver = "cloudbeaver.${var.cloudflare_zone_name}"
    grafana     = "grafana.${var.cloudflare_zone_name}"
    office      = "office.${var.cloudflare_zone_name}"
    emqx        = "emqx.${var.cloudflare_zone_name}"
  }

  # The environment monitors reach the broker on each data site's own address; Cloudflare only answers for the name.
  mqtt_records = {
    for index, address in module.secrets.mqtt_addresses : "mqtt_${index}" => {
      name    = "mqtt.${var.cloudflare_zone_name}"
      type    = "A"
      content = address
      proxied = false
    }
  }
}

module "tunnel" {
  source = "./modules/tunnel"

  account_id = module.dns.account_id
  name       = "medilab"
  origin     = "http://traefik.kube-system.svc.cluster.local:80"
  hostnames  = toset(values(local.web_hostnames))
}

module "dns" {
  source = "./modules/dns"

  zone_name = var.cloudflare_zone_name

  records = merge(
    {
      for key, hostname in local.web_hostnames : key => {
        name    = hostname
        type    = "CNAME"
        content = module.tunnel.cname_target
        proxied = true
      }
    },
    {
      for key, record in local.mail_dns_records : "brevo_${key}" => merge(record, { proxied = false })
    },
    local.mqtt_records,
  )
}
