# Cluster

What Argo CD deploys from `infra/cluster/` onto the cluster in [Architecture](architecture.md), once Ansible has installed k3s and Argo CD; see [Provisioning](provisioning.md).

## Layout

`infra/cluster/` is the path of the `medilab` root application. Its `kustomization.yaml` lists one Argo CD `Application` per component, in `infra/cluster/applications/`:

| Application           | Deploys                                                                    | Source                               | Namespace          | Wave |
| --------------------- | -------------------------------------------------------------------------- | ------------------------------------ | ------------------ | ---- |
| `cert-manager`        | cert-manager, which issues the TLS certificates of the Barman Cloud plugin | `cert-manager` chart                 | `cert-manager`     | -3   |
| `external-secrets`    | External Secrets Operator                                                  | `external-secrets` chart             | `external-secrets` | -3   |
| `secret-store`        | The `doppler` `ClusterSecretStore`                                         | `infra/cluster/secret-store`         | `external-secrets` | -2   |
| `cloudnative-pg`      | The CloudNativePG operator                                                 | `cloudnative-pg` chart               | `cnpg-system`      | -2   |
| `plugin-barman-cloud` | The Barman Cloud plugin of CloudNativePG                                   | `plugin-barman-cloud` chart          | `cnpg-system`      | -1   |
| `database`            | The Postgres `Cluster`, its object store and its scheduled backup          | `infra/cluster/database`             | `medilab`          | 0    |
| `cloudflared`         | The Cloudflare Tunnel connector                                            | `infra/cluster/cloudflared`          | `medilab`          | 1    |
| `mailpit`             | Mailpit, which catches the e-mail Odoo sends                               | `infra/cluster/mailpit`              | `medilab`          | 1    |
| `cloudbeaver`         | CloudBeaver, connected to the `medilab` database                           | `infra/cluster/cloudbeaver`          | `medilab`          | 1    |
| `odoo`                | Odoo, the pre-sync backup and the upgrade Job                              | `infra/cluster/onlyoffice-demo-odoo` | `medilab`          | 1    |
| `loki`                | Loki, which stores the logs of every pod                                   | `loki` chart                         | `monitoring`       | 1    |
| `alloy`               | Alloy, which sends the logs of every pod to Loki                           | `alloy` chart                        | `monitoring`       | 2    |
| `grafana`             | Grafana, which shows the logs in Loki                                      | `grafana` chart                      | `monitoring`       | 2    |
| `grafana-dashboards`  | The Grafana dashboards                                                     | `infra/cluster/grafana-dashboards`   | `monitoring`       | 1    |

- The root application syncs applications wave by wave and waits for automatically synced applications to become healthy before the next wave. Argo CD has no health check for an `Application` by default; the `argocd` role adds one. The manually synced `onlyoffice` and `onlyoffice-monitor` applications skip the root's wave health wait and aggregate health check, so they can remain unsynced until the operator activates them.
- Applications other than `onlyoffice` and `onlyoffice-monitor` sync automatically, prune what was removed from Git and revert changes made by hand. Every automatically synced application except `odoo` retries a failed sync five times, so the first install settles while operators and their CRDs come up. `odoo` sets a retry limit of 0, as Argo CD otherwise retries an automated sync five times on its own: a failed release is rolled back by `cd-core`, not synced again.
- The `database` application never prunes or deletes the `Cluster`, even when it is removed from Git.

## Versions

Every chart and image is pinned and upgraded by changing it in `infra/cluster/`:

| What                      | Version  | Where                                   |
| ------------------------- | -------- | --------------------------------------- |
| cert-manager chart        | v1.21.2  | `applications/cert-manager.yaml`        |
| External Secrets chart    | 2.13.0   | `applications/external-secrets.yaml`    |
| CloudNativePG chart       | 0.29.1   | `applications/cloudnative-pg.yaml`      |
| Barman Cloud plugin chart | 0.8.1    | `applications/plugin-barman-cloud.yaml` |
| Postgres image            | 18.4     | `imageName` in `database/cluster.yaml`  |
| `cloudflared` image       | 2026.9.3 | `cloudflared/deployment.yaml`           |
| Mailpit image             | v1.31.6  | `mailpit/deployment.yaml`               |
| CloudBeaver image         | 26.2.2   | `cloudbeaver/deployment.yaml`           |
| Loki chart                | 7.5.0    | `applications/loki.yaml`                |
| Alloy chart               | 1.14.3   | `applications/alloy.yaml`               |
| Grafana chart             | 14.0.1   | `applications/grafana.yaml`             |
| MediLab image             | released | `newTag` in `odoo/kustomization.yaml`   |

`cd-core` releases the MediLab image by committing its tag to `newTag`; see [Pipelines](pipelines.md#cd-core).

## Secrets

External Secrets reads the Doppler `infra` config through the `doppler` `ClusterSecretStore`, with the service token that Ansible stores in the `doppler-token` Secret of the `external-secrets` namespace. Each component gets its own Secret, refreshed every hour:

| Secret               | Doppler secrets                                                                                                                   | Used by                    |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------- | -------------------------- |
| `backup-bucket`      | `BUCKET_ADDRESS`, `BUCKET_BACKUP_ACCESS_KEY`, `BUCKET_BACKUP_SECRET_KEY`                                                          | The `backups` object store |
| `filestore-bucket`   | `BUCKET_ADDRESS`, `BUCKET_MAIN_ACCESS_KEY`, `BUCKET_MAIN_SECRET_KEY`                                                              | Odoo and the upgrade Job   |
| `method-texts`       | Every `METHOD_TEXTS_*` secret                                                                                                     | The upgrade Job            |
| `payos`              | `PAYOS_CLIENT_ID`, `PAYOS_API_KEY`, `PAYOS_CHECKSUM_KEY`                                                                          | Odoo                       |
| `firebase`           | `FIREBASE_CREDENTIALS`, `FIREBASE_PROJECT_ID`                                                                                     | Odoo                       |
| `brevo`              | `BREVO_SMTP_HOST`, `BREVO_SMTP_PORT`, `BREVO_SMTP_USER`, `BREVO_SMTP_PASSWORD`, `BREVO_WEBHOOK_TOKEN`, `BREVO_ALLOWED_RECIPIENTS` | Odoo                       |
| `bedrock`            | `BEDROCK_API_KEY`, `BEDROCK_REGION`                                                                                               | Odoo                       |
| `vnpt-smartca`       | Every `VNPT_SMARTCA_*` secret                                                                                                     | Odoo                       |
| `release-catalog`    | `RELEASE_BUCKET_PUBLIC_ADDRESS`                                                                                                   | Odoo's `release-catalog`   |
| `cloudflared-tunnel` | `CLOUDFLARE_TUNNEL_TOKEN`                                                                                                         | `cloudflared`              |
| `odoo-config`        | `ODOO_ADMIN_PASSWORD`, written into `odoo.conf`                                                                                   | Odoo and the upgrade Job   |
| `mailpit-ui-auth`    | `MAILPIT_UI_AUTH`                                                                                                                 | Mailpit                    |
| `cloudbeaver-admin`  | `CLOUDBEAVER_ADMIN_NAME`, `CLOUDBEAVER_ADMIN_PASSWORD`                                                                            | CloudBeaver                |
| `grafana-admin`      | `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`                                                                                    | Grafana                    |

`BUCKET_ADDRESS` gets `https://` in front when Doppler holds it without a scheme. The database password is not in Doppler: CloudNativePG creates it in the `medilab-db-app` Secret.

## Database

- The `medilab-db` `Cluster` runs one instance on the `local-path` storage of its node, with 20 GiB, and creates the `medilab` database owned by the `medilab` user.
- The instance requests one core and 3 GiB, with its memory limit equal to the request. Its parameters are sized for that memory on SSD storage: `shared_buffers` 768 MB, `effective_cache_size` 2 GB, `work_mem` 8 MB, `maintenance_work_mem` 256 MB, `random_page_cost` 1.1, `effective_io_concurrency` 200 and `max_wal_size` 2 GB, with 200 connections.
- The `backups` `ObjectStore` writes the WAL archive and the base backups to `s3://medilab-backups/postgres`, compressed, and keeps them for 30 days. The bucket endpoint reaches the plugin's sidecar as `AWS_ENDPOINT_URL`, since the object store can only take it as plain text. The sidecar sets `AWS_REQUEST_CHECKSUM_CALCULATION` and `AWS_RESPONSE_CHECKSUM_VALIDATION` to `when_required`, since the object storage refuses the checksums boto3 adds to multipart uploads by default.
- The `medilab-db-daily` `ScheduledBackup` takes a base backup every day at 02:00 Asia/Ho_Chi_Minh, written as `0 0 19 * * *` because the operator reads the schedule in UTC.

## Odoo

- `odoo.conf` comes from the `odoo-config` Secret, not the image: six workers, one cron thread, `proxy_mode`, no database manager and only the `medilab` database. Odoo reaches the database through the `medilab-db-rw` service with the user in `medilab-db-app`, with at most 8 connections per process.
- Odoo and the database together get 8 GiB: the Odoo pod requests three cores and 4 GiB with a 5 GiB limit, and each worker is recycled above 576 MiB and killed above 896 MiB, so every process fits the limit at its soft memory limit. A worker is also recycled after 8192 requests. The pod has no CPU limit, so it uses the node's idle cores.
- The upgrade Job requests three cores and 2 GiB with a 4 GiB limit, on top of those 8 GiB while it runs.
- With no outgoing mail server stored in Odoo and `BREVO_SMTP_HOST` empty, Odoo sends every e-mail to Mailpit on port 1025, without TLS. `odoo.conf` sets the sender `Medilab <no-reply@notify.soltunemontepre.tech>` and `from_filter = notify.soltunemontepre.tech`, so an e-mail whose author is on another domain leaves from that address with the author's name.
- Odoo gets the Brevo relay, webhook token and allowed recipients from the `brevo` Secret; see [Brevo](../specs/brevo.md). Doppler must hold all six keys, empty until Brevo is switched on: without them the `brevo` ExternalSecret is degraded and Argo CD fails the sync. The pod's reference to the Secret is optional, so Odoo still starts and sends to Mailpit while the Secret is missing. The upgrade Job does not get them, so e-mail it queues is sent later by the cron through the same switch. `task brevo:webhook` creates Brevo's webhook; see [Setting up Brevo](../specs/brevo.md#setting-up).
- Odoo and the upgrade Job get the `medilab-filestore` bucket credentials and endpoint from the `filestore-bucket` Secret as `BUCKET_LABORATORY_*`, with `BUCKET_LABORATORY_NAME=medilab-filestore`, `BUCKET_LABORATORY_REGION=us-east-1` and `BUCKET_FILESTORE=1`. Attachments are kept in the bucket and cached in the pod's `/var/lib/odoo` `emptyDir` alongside the sessions; see [Laboratory files](../specs/laboratory-files.md#filestore).
- Odoo and the upgrade Job set `MEDILAB_PUBLIC_URL=https://lims.soltunemontepre.tech`, the address the QR code of a printed test report opens; see [Digital signing](../specs/digital-signing.md).
- The upgrade Job gets the private store of the demo methods' paid standard texts from the `method-texts` Secret as `METHOD_TEXTS_*`, so the demo install of `cd-reset` attaches them; see [Adding a method text](../workflows/adding-method-text.md). Doppler must hold all four keys: without them the `method-texts` ExternalSecret is degraded and Argo CD fails the sync. The Job's reference to the Secret is optional, so the install still runs, with only the bundled method texts, while the Secret is missing. Odoo's replicas do not get them.
- Odoo gets the [assistant](../specs/assistant.md#calling-bedrock)'s Amazon Bedrock API key and region from the `bedrock` Secret as `BEDROCK_API_KEY` and `BEDROCK_REGION`; see [Secrets](secrets.md). The pod's reference to the Secret is optional, so Odoo still starts, with the assistant off, while the Secret is missing. The upgrade Job does not get them.
- Odoo gets the VNPT SmartCA integration account, subscriber and URL from the `vnpt-smartca` Secret, which holds every `VNPT_SMARTCA_*` secret of `infra`, so the optional password and authenticator key join it once Doppler holds them; see [Digital signing](../specs/digital-signing.md#vnpt-smartca). The pod's reference to the Secret is optional, so Odoo still starts, and digital signing fails and is retried, while the Secret is missing. The upgrade Job does not get them.
- Odoo gets the PayOS client id, API key and checksum key from the `payos` Secret as `PAYOS_CLIENT_ID`, `PAYOS_API_KEY` and `PAYOS_CHECKSUM_KEY`; see [PayOS](../specs/payos.md). The upgrade Job runs no cron and does not get them. `task payos:webhook` registers Odoo's webhook URL on that channel; see [Setting up PayOS](../specs/payos.md#setting-up).
- Odoo gets the Firebase service-account JSON and project id from the `firebase` Secret as `FIREBASE_CREDENTIALS` and `FIREBASE_PROJECT_ID`, with which the push job sends pushes to Medilab Mobile; see [Firebase](../functional/shared.md#4-firebase-cloud-messaging-mobile-push). Doppler must hold both: without them the `firebase` ExternalSecret is degraded and Argo CD fails the sync. The pod's reference to the Secret is optional, so Odoo still starts while the Secret is missing, and the push job only defers pushes. The upgrade Job does not get them.
- The pod's `release-catalog` container, on the MediLab image, downloads `mobile/catalog.json` from the address in the `release-catalog` Secret every minute, over HTTPS and up to 1 MiB, and moves it over `/mnt/releases/mobile-catalog.json` only when the download is complete. Odoo reads that file, mounted read-only from an `emptyDir`, through `MEDILAB_MOBILE_RELEASES_FILE`; a failed download keeps the last copy, and until the first release Odoo answers `update_unavailable`. See [Medilab Mobile](../specs/medilab-mobile.md#updates).
- Traefik routes `lims.soltunemontepre.tech` and `staging.soltunemontepre.tech` to the same Odoo, and `/websocket` of each to its websocket port, and tells Odoo the request came over HTTPS. Each host has its own routes and its own middleware fixing `X-Forwarded-Host`, `odoo-host` and `odoo-staging-host`, so Odoo builds its addresses on the host that was opened.
- Each route of a host sets its Traefik `priority`, since Traefik otherwise prefers the route with the longest rule. The `/websocket` route and the rate-limited paths have priority 100, above the catch-all route of the host at 10, so an overlay that lengthens the catch-all, as `onlyoffice-integration` does, cannot take them. The `cluster` job of `ci-infra` renders every Application and checks this order; see [Pipelines](pipelines.md#ci-infra-and-cd-infra).
- Every sync of the `odoo` application runs, in order:
  1. A `PreSync` hook: the `medilab-db-pre-sync` on-demand `Backup`, which must complete.
  2. A `Sync` hook: the `odoo-upgrade` Job, which installs `sol_laboratory`, `sol_commerce`, `sol_inventory`, `sol_theme`, `sol_assistant` and `sol_demo` when missing and upgrades every installed module. `MEDILAB_DEMO_PASSWORD` is not set, so the `demo.<role>` users keep the password `demo`. It runs without workers: with them, Odoo opens its HTTP port but starts no worker before it stops, so a report the demo data renders would wait forever for its styles; without them, the report is rendered unstyled. It does not retry; a failure fails the sync.
  3. The update of the `odoo` Deployment with a `progressDeadlineSeconds` of 10 minutes. The base configuration uses `maxSurge: 1` and `maxUnavailable: 0`; the active editor demo overlay uses `maxSurge: 0` and `maxUnavailable: 1` to fit Server A, with a brief interruption during replacement.
- Each hook is replaced at the next sync, so the last backup and Job stay readable until then.

## Mailpit

- Mailpit receives every e-mail Odoo sends over SMTP while Brevo is off, and every e-mail that `BREVO_ALLOWED_RECIPIENTS` holds back from Brevo, and delivers none. It is the rollback target when Brevo is switched off. It keeps the latest 5000 messages in a database on a 2 GiB `local-path` volume, and accepts any SMTP login.
- Traefik routes `mail.soltunemontepre.tech` to its web UI, which asks for the users in `MAILPIT_UI_AUTH`.

## CloudBeaver

- CloudBeaver 26.2.2 keeps the entire `/opt/cloudbeaver/workspace` on the existing 1 GiB `cloudbeaver-workspace` PVC: H2 at `.data/cb.h2v2.dat.mv.db`, runtime settings at `.data/.cloudbeaver.runtime.conf`, encryption material, accounts, projects and connections. Both H2 and completed runtime settings must survive. `local-path` remains tied to its node and needs an encrypted off-node workspace backup; PostgreSQL backups do not contain it.
- One replica and `Recreate` reduce overlap. Both preparation and application startup also acquire a nonblocking `flock` on `.medilab.lock`; the application retains the lock through the image's launcher and UID switch. A competing guarded writer stops before provisioning or opening H2. RWO alone does not exclude two Pods on the same node, and this cooperative lock cannot protect against an old or manually launched unguarded writer.
- On a pristine workspace, `bootstrap/start.sh` durably records a bootstrap attempt before launching CloudBeaver with `cloudbeaver-admin`. The normalized identifier must differ from built-in teams `admin` and `user`. Only known connection seed paths may precede initialization; unknown project or credential data requires recovery. Anonymous access defaults to off. CloudBeaver writes completed runtime settings after security setup succeeds. Interrupted setup is never retried automatically.
- Nonempty H2 plus parseable runtime settings containing a nonempty `server.serverName` permit a **configured candidate** to launch with bootstrap variables removed. This preserves installations predating the guard and prevents upstream setup from resetting existing passwords or memberships. These files alone do not establish usable administrator access; readiness verifies that separately. Git never supplies a fabricated runtime name.
- Missing, corrupt or incomplete runtime settings alongside H2, `.data`, `.metadata`, unknown data or an attempt marker require the reviewed [recovery procedure](../workflows/cloudbeaver-recovery.md). The marker cannot distinguish interrupted setup from later loss of completed settings. Runtime settings without H2 also block startup. Changing an identifier in a Secret does not authorize setup against existing data.
- The init container compiles helpers using the image's shipped JDK and Gson. Generated ConfigMap hashes change the Pod template when helpers change. Classes, the private readiness cookie and an authentication-failure latch live in `emptyDir`; installation state and the lock live on the PVC. The Pod does not mount a Kubernetes service-account token; application/bootstrap do not call the Kubernetes API. The image starts as root to adjust workspace ownership and then runs Java as UID/GID 8978; do not impose a different UID or a read-only workspace without testing its launcher.
- The management JDBC URL retains the same embedded H2 file and credential material, with `WRITE_DELAY=0`. This supported H2 setting flushes acknowledged commits synchronously, addressing reproduced account loss on abrupt process termination. It does not replace a backup or guarantee survival of faulty storage or power loss. The setting persists in H2; reverting Git alone does not undo it. Never open live H2 directly.
- Provisioning scans all `GlobalConfiguration/.dbeaver/data-sources*.json` files and adds `medilab-postgres` only if absent everywhere. Existing definitions, folders, unknown JSON properties (including explicit nulls) and credential files take precedence. Duplicate keys, duplicate IDs, symlinks and malformed files block provisioning without replacement. Changed JSON gets a private backup and an atomic, flushed `0600` write. Native credentials use Gson-escaped `userName` and `userPassword` from `medilab-db-app`. Existing credentials are neither rotated nor repaired on restart.
- The connection seed can remain plaintext after connection. Restrict workspace access and encrypt backup destinations; do not assume automatic credential-store migration. Repairing an obsolete existing connection or migrating its credentials requires a reviewed authenticated operation and backup. Never delete credential files to force provisioning.
- Readiness requires persisted completion, HTTP 200 GraphQL with boolean `configurationMode=false`, a non-anonymous session for the expected administrator, an enabled persistent administrator record and a readable GlobalConfiguration connection registry. It uses `CB_VERIFY_NAME`/`CB_VERIFY_PASSWORD`, initially references to the administrator Secret. Validate those references against the existing account on a backup clone; a stale bootstrap Secret is not permission to reset that account. Verification variables are removed from the application process. Probe authentication uses the supported local protocol and a private cached session; it never configures users. A failed authentication attempt is latched until application restart to prevent repeated bad-password attempts. Transient failures of protected health queries fail readiness and can recover using the cached session without another login. A fully verified cached session clears an uncertain-login latch only after protected checks succeed; a rejected login is never retried by subsequent probes.
- TCP startup/liveness probes check process availability separately. The Service does not publish unready endpoints, and Traefik uses only that Service. Fresh, blocked and accountless installations must have no usable public backend. Readiness is not a firewall: Pod IPs, diagnostic port forwarding and existing connections require normal network/RBAC controls. Neither `/status` nor `/` establishes initialization readiness. The local-login wire protocol and upstream MD5 credential-storage limitation are assessed in [Security and peer review](../reports/cloudbeaver-security-review.md#three-md5-findings).
- The PVC's live Argo CD annotations must contain `Prune=false,Delete=false`. Adding them to an existing bound claim must retain its UID; new claims receive them at creation. They protect Argo-managed prune/application deletion only after application, not manual/namespace deletion, storage loss, force/replace or unrelated controllers. Verify the installed Argo version and actual live annotations; keep independent backups.
- `main` is watched by auto-sync with prune/self-heal, so merging is a deployment action. Use the reviewed Git reconciliation hold, cold backup, clone validation and staged rollout in [CloudBeaver recovery](../workflows/cloudbeaver-recovery.md) before merging the application change. Keep the claim name, class, mount and image version unchanged. Recovery Jobs do not belong in the normal application Kustomization.

## ONLYOFFICE

The root registers manual `applications/onlyoffice.yaml` and `applications/onlyoffice-monitor.yaml` and automatically reconciles `onlyoffice-edge.yaml`. `onlyoffice/` pins 9.4.0.1 by digest with a protected 40 GiB claim and restrictive policies. The editor application targets `onlyoffice-demo/` for seed data, with HTTPS egress limited to the demo bucket address and a 1500m CPU request so the 3-core Odoo upgrade job can run on Server A. `onlyoffice-production/` retains default-deny bucket egress; a reviewed endpoint or host-restricting proxy is required before it can save real documents. Odoo uses `onlyoffice-demo-odoo/`, deriving `onlyoffice-integration/` with a rollout that creates no surge pod; it owns the JWT ExternalSecret and certificates of `onlyoffice-prerequisites/` and syncs them before its rollout. `onlyoffice-edge/` defines the internal callback boundary. Follow [ONLYOFFICE deployment and recovery](onlyoffice.md) for bootstrap order, manual sync and the gates before using real data; Odoo readiness stays independent.

## Logs

- Alloy reads the logs of every pod through the Kubernetes API and sends them to Loki, labelled with `namespace`, `pod`, `container` and `app`. Odoo's lines also get their `level`, such as `INFO`, `WARNING` or `ERROR`, and its `/web/health` requests, which the probes make every few seconds, are dropped.
- Loki runs as one process and keeps the logs for 14 days on a 10 GiB `local-path` volume.
- Grafana has Loki as its data source and keeps its dashboards in a 1 GiB `local-path` volume. It asks for the administrator in the `grafana-admin` Secret; sign-up and anonymous access are off.
- Grafana loads the dashboards of the `grafana-dashboards` ConfigMap into the `MediLab` folder and does not let them be deleted or edited. Each dashboard is a JSON file in `infra/cluster/grafana-dashboards/`, listed in its `kustomization.yaml`.
- The **Odoo** dashboard reads the logs of `{app="odoo"}`, and `{app="odoo-upgrade"}` for the upgrade Job. It shows the requests by status, the log lines by level, the time of a request in Python and in the database, the queries per request, the busiest and slowest endpoints, the loggers behind the warnings and errors, the workers that reached a limit or timed out, and the logs, which a search box filters. It has no CPU, memory or restart panels, since the cluster keeps no metrics.
- Traefik routes `grafana.soltunemontepre.tech` to Grafana. Odoo's logs are under **Explore** with `{app="odoo"}`, and its errors with `{app="odoo", level="ERROR"}`.

## Ingress

`cloudflared` connects the remotely managed tunnel of `CLOUDFLARE_TUNNEL_TOKEN`. Terraform creates the tunnel and its public hostnames, which send every request to `http://traefik.kube-system.svc.cluster.local:80`.

- Only Cloudflare reaches the origin, so the `Cf-Connecting-IP` header Cloudflare sets is the client's address. Traefik binds no host port, the network policy `traefik-from-cloudflared` (Ansible's k3s role) lets only the `cloudflared` pods reach Traefik's web entry point, and `odoo-from-traefik` (`infra/cluster/odoo/network-policy.yaml`) lets only Traefik reach Odoo's web and websocket ports. k3s's network policy controller enforces both.
- Odoo, in proxy mode, takes the client address from the last entry of `X-Forwarded-For`, which Cloudflare sets to the client's address. Traefik's web entry point trusts the forwarded headers of the pod network, `k3s_pod_network` (`10.42.0.0/16`) in Ansible's k3s role, which only the `cloudflared` pods reach it from, and appends no hop with `notAppendXForwardedFor`, so that entry reaches Odoo unchanged. From any other address Traefik drops the forwarded headers, and Odoo sees the address of the hop.
- Trusting `cloudflared` also passes on a client's own `X-Forwarded-Host`, so the routes of Odoo, CloudBeaver, Mailpit and ONLYOFFICE fix it to their host with a middleware, such as `odoo-host`. Grafana and Argo CD build their addresses from their configured domain.
- The `odoo-rate-limit` middleware limits each client address, by `Cf-Connecting-IP`, on signing in to the laboratory files API (`/medilab/api/v1/sign-in`) and on the Brevo and PayOS webhooks: 30 requests a minute, with bursts of 30, then Traefik answers 429. Odoo also slows signing in per login; see [Laboratory files](../specs/laboratory-files.md#limits-on-signing-in).
- `tools/scripts/check_origin_isolation.sh` waits for the Odoo and Traefik rollouts to be healthy, then checks that a probe with the `cloudflared` label reaches Odoo's `/web/health` through Traefik, and that one with Traefik's label reaches Odoo directly. It then checks that a pod with neither label times out on both paths with forged `Cf-Connecting-IP` and `X-Forwarded-For` headers. A Job owns each probe pod so application ReplicaSets cannot adopt it. The check removes its Jobs on exit and gives them a deadline and an expiry in case it is interrupted. An unavailable origin, a DNS error or a probe that cannot run fails the check.

## Related documents

- [Architecture](architecture.md)
- [Provisioning](provisioning.md)
- [Pipelines](pipelines.md)
- [Secrets](secrets.md)
