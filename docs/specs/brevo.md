# Brevo

Stories: SH-11, [Brevo (email)](../functional/shared.md#1-brevo-email)

## Goal

Production sends its e-mail to customers and staff through Brevo's SMTP relay, from a domain Brevo authenticates, and records what Brevo reports about each e-mail. Every other environment, and production until Brevo is switched on, sends to Mailpit. Switching Brevo on is filling its secrets and restarting Odoo; switching it off is clearing one secret and restarting.

## Design

### Which server sends

An e-mail leaves through the first of:

1. An outgoing mail server stored in Odoo, chosen by Odoo for the sender.
2. Brevo, when `BREVO_SMTP_HOST` is set in Odoo's environment: `BREVO_SMTP_PORT`, 587 when empty, with STARTTLS, or 465 with SSL, and `BREVO_SMTP_USER` and `BREVO_SMTP_PASSWORD`. A port that is not a number is refused.
3. The `odoo.conf` server: Mailpit on port 1025 in production, locally and in CI.

- `ir.mail_server._connect__` reads the `BREVO_*` settings when it opens a connection. They are never stored on a mail server, written into `odoo.conf` or the process configuration, or logged; the log says only that the Brevo host is configured.
- An empty or missing Brevo setting never stops Odoo or a business action: e-mail then goes to Mailpit.
- Only production's Odoo container gets the settings, from the `brevo` Secret; see [Cluster](../infrastructure/cluster.md#odoo). The local compose file forwards no `BREVO_*` to Odoo, and a test fails if one is added, so a local Odoo, CI and a cloud session never reach Brevo. Odoo's tests never send.
- Odoo reads its environment when it starts, so a change of the `brevo` Secret applies after Odoo restarts.

### Sender

- Production's `odoo.conf` sets `email_from = Medilab <no-reply@notify.soltunemontepre.tech>` and `from_filter = notify.soltunemontepre.tech`. Brevo authenticates `notify.soltunemontepre.tech`, a subdomain that keeps its sending reputation apart from the main domain.
- An e-mail whose author is outside that domain, such as a staff member's own address or the company's address on another domain, leaves from `no-reply@notify.soltunemontepre.tech` with the author's name, as Odoo does for a `from_filter`. Its Reply-To is kept, so a reply to a notice still reaches the responsible person.
- A `mail.alias.domain`, or a company linked to one, replaces `email_from` with its own notifications address. Production is installed without one. An administrator who adds one gives it the domain `notify.soltunemontepre.tech`; on another domain, e-mail leaves from `no-reply@notify.soltunemontepre.tech` without its author's name.
- The domain has no MX record and Odoo receives no e-mail.

### Allowed recipients

- `BREVO_ALLOWED_RECIPIENTS` lists addresses and `@domain` entries, separated by commas, such as `@soltunemontepre.tech, owner@example.com`. While it is set, an e-mail goes through Brevo only when every one of its To, Cc and Bcc recipients matches an entry.
- Any other e-mail goes to the `odoo.conf` server, Mailpit, and an `integration` audit entry on its document says it was held back from Brevo. Each such e-mail opens its own connection to Mailpit.
- When it is empty, every e-mail goes through Brevo.
- `ir.mail_server.send_email` decides for each e-mail, since Odoo opens one connection for a batch of e-mails.
- While production holds the demo data, the list names only the team's addresses.

### Webhook

- Each e-mail Odoo sends to a notified partner carries `X-Mailin-custom: notification:<id>`, the id of that partner's notification. `mail.mail._prepare_outgoing_list` sets it for MediLab's notices and for Odoo's own e-mail, such as a quotation sent from the composer.
- Brevo returns the header in its events, and `/medilab/brevo/webhook` records the event on that notification as `brevo_status`; see [Brevo (email)](../functional/shared.md#1-brevo-email). Without the header the event is matched by the message id and the recipient's address.
- The webhook is accepted only with `Authorization: Bearer` equal to `BREVO_WEBHOOK_TOKEN`. Traefik limits its rate; see [Cluster](../infrastructure/cluster.md#ingress).
- `task brevo:webhook` creates the transactional webhook, or updates the one that already has its URL, through Brevo's API with `BREVO_API_KEY`: `https://lims.soltunemontepre.tech/medilab/brevo/webhook`, bearer `BREVO_WEBHOOK_TOKEN`, and the events `request`, `delivered`, `opened`, `softBounce`, `hardBounce`, `invalid`, `blocked`, `deferred` and `spam`. It runs through Doppler's `infra` config and refuses to run while either key is empty.

### Limits

- The team's Brevo account is on the free plan, 300 e-mails a day, until real customers use production.
- Odoo uses the SMTP relay, not Brevo's HTTP API, so Odoo's mail queue, retries and bounce handling stay as they are. Templates stay Odoo `mail.template`.
- Inbound e-mail, marketing e-mail and Brevo contact lists are not used.

## Setting up

Brevo stays off until these steps are done. Every `BREVO_*` exists in Doppler's `infra` config, empty, so the `brevo` ExternalSecret stays healthy.

1. **Account.** Create the team's Brevo account. Under SMTP & API, create an SMTP key and an API key.
2. **Domain.** Under Senders, Domains & Dedicated IPs, add `notify.soltunemontepre.tech` and choose to authenticate it yourself. Brevo shows a `brevo-code` TXT record, a DKIM record (two `brevo1._domainkey` and `brevo2._domainkey` CNAMEs, or one TXT) and a `_dmarc` TXT record.
3. **DNS.** Put those records in `mail_dns_records` in `infra/variables.tf`, with the DMARC record `v=DMARC1; p=none; rua=mailto:rua@dmarc.brevo.com`, and merge the change. `ci-infra`'s plan lists the new records and `cd-infra` creates them unproxied; see [Terraform](../infrastructure/terraform.md#cloudflare). Then press Authenticate in Brevo until the domain shows as authenticated.
4. **Doppler.** In `infra`, fill:
   - `BREVO_SMTP_HOST` with `smtp-relay.brevo.com`, `BREVO_SMTP_PORT` with `587`;
   - `BREVO_SMTP_USER` with the login shown next to the SMTP key, `BREVO_SMTP_PASSWORD` with the SMTP key;
   - `BREVO_WEBHOOK_TOKEN` with a new random token, such as `openssl rand -hex 32`;
   - `BREVO_ALLOWED_RECIPIENTS` with the team's addresses or domain;
   - `BREVO_API_KEY` with the API key.
5. **Cluster.** Refresh the Secret and restart Odoo, with the kubeconfig that `task ansible:kubeconfig` fetches:

   ```sh
   export KUBECONFIG=infra/ansible/kubeconfig.yml
   kubectl -n medilab annotate externalsecret brevo force-sync="$(date +%s)" --overwrite
   kubectl -n medilab get secret brevo -o jsonpath='{.data}' | grep -c BREVO_SMTP_HOST
   kubectl -n medilab rollout restart deployment/odoo
   kubectl -n medilab rollout status deployment/odoo
   ```

6. **Webhook.** Run `task brevo:webhook`.

### Live check

Run once after setting up, and after any change of the account, the domain or the keys:

1. From the Odoo pod, Brevo's relay answers on 587 with STARTTLS:

   ```sh
   kubectl -n medilab exec deployment/odoo -c odoo -- openssl s_client -starttls smtp -connect smtp-relay.brevo.com:587 -brief </dev/null
   ```

2. Send a notice or a quotation to an allowed address. Brevo's transactional logs show it as Delivered, and the received e-mail's headers show `dkim=pass` and `dmarc=pass` for `notify.soltunemontepre.tech`.
3. The document's history has an "Email sent" audit entry, and the recipient's notification has `brevo_status` `delivered`.
4. Send one to an address that is not allowed. It appears in Mailpit, and an audit entry says it was held back from Brevo.

### Rollback

1. Empty `BREVO_SMTP_HOST` in Doppler's `infra` config. Leave the other keys.
2. Refresh the Secret and restart Odoo as in step 5 of Setting up.
3. The next e-mail appears in Mailpit. E-mail already queued is sent there by the next run of the mail queue.

## Related documents

- [Brevo (email)](../functional/shared.md#1-brevo-email)
- [Cluster](../infrastructure/cluster.md#odoo)
- [Secrets](../infrastructure/secrets.md)
- [Terraform](../infrastructure/terraform.md#cloudflare)
- [Audit trail](audit-trail.md)
- [PayOS](payos.md#setting-up)
