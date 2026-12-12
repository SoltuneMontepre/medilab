# C4 model

The C4 model of MediLab down to the Component level: the system context, the containers and the components of the Odoo server. It covers Laboratory, E-commerce, Onboarding, Assistant, Medilab Theme, Medilab Sync and Medilab Mobile; Inventory is left out. The functional documents, the specs and the [architecture](../../infrastructure/architecture.md) are its source. It is written in the Structurizr DSL, not Mermaid, because one model then draws all three levels.

## System context

The people who use MediLab and the systems it depends on.

![MediLab system context diagram](medilab-c1-context.png)

## Containers

The applications and data stores of MediLab, with the people and systems each connects to.

![MediLab container diagram](medilab-c2-container.png)

## Components of the Odoo server

One component per Odoo module, with the containers and systems each connects to.

![Component diagram of the Odoo server](medilab-c3-odoo-components.png)

## Files

- [workspace.dsl](workspace.dsl): the model, its three views and their styles
- [medilab-c1-context.png](medilab-c1-context.png), [medilab-c2-container.png](medilab-c2-container.png) and [medilab-c3-odoo-components.png](medilab-c3-odoo-components.png): the views as pictures

## Changing the diagrams

Edit `workspace.dsl`, then open it in Structurizr from the repository root:

```bash
docker run -d --name structurizr -p 8080:8080 -v "$PWD/docs/reports/c4-model:/usr/local/structurizr" structurizr/structurizr local
```

`http://localhost:8080` shows the views and reads the file again on every refresh. Export each view as PNG from its export button and save it under the names above. Structurizr writes `workspace.json` and `.structurizr/` next to the model; Git ignores both.

## Reading the diagrams

- Blue is MediLab, grey is outside it. A dashed box is the boundary of the system or of the container.
- An arrow points from the element that starts the interaction, and its label says what it does; the line under the label is the technology.
- People are roles, as the functional documents name them. Outside systems are named by what they do, with the provider in their description.

## People

Customer, Sales, Head of Sales, Accountant, Sample Delivery Staff, Tester, Head of Department, Lab Head, Administrator and Subcontractor, as in the [context diagram](../context-diagram/readme.md#entities-and-flows). Everyone uses the web application; Sample Delivery Staff, Tester, Head of Department and Lab Head also use Medilab Mobile, and Tester Medilab Sync.

## External systems

| System                     | Provider                 | Used for                                         | Source                                                                                                                      |
| -------------------------- | ------------------------ | ------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| Payment Gateway            | PayOS                    | Payment links and payment notifications          | [PayOS](../../functional/shared.md#2-payos-payments), [PayOS spec](../../specs/payos.md)                                    |
| Email Service              | Brevo                    | Outgoing e-mail and its delivery status          | [Brevo](../../functional/shared.md#1-brevo-email), [Brevo spec](../../specs/brevo.md)                                       |
| Digital Signature Provider | Viettel Sign             | Signing PDFs with the laboratory's certificate   | [Viettel Sign](../../functional/shared.md#3-viettel-sign-digital-signature), [Digital signing](../../specs/digital-signing.md) |
| Push Service               | Firebase Cloud Messaging | Pushes to Medilab Mobile                         | [Firebase](../../functional/shared.md#4-firebase-cloud-messaging-mobile-push)                                               |
| Language Model             | Claude on Amazon Bedrock | Language of the assistant                        | [Amazon Bedrock](../../functional/shared.md#6-amazon-bedrock-assistant), [Assistant](../../specs/assistant.md)              |
| Trusted Sources            | Public registries        | Master data staged by Onboarding                 | [Trusted sources](../../functional/shared.md#5-trusted-sources-master-data), [Onboarding crawler](../../specs/onboarding-crawler.md) |

## Containers of MediLab

| Container       | Technology                           | Responsibility                                                                  | Source                                                                             |
| --------------- | ------------------------------------ | ------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Web Application | Odoo 20 web client, JavaScript, OWL  | The back office of the staff and the portal of customers and subcontractors     | [Overview](../../functional/index.md)                                              |
| Medilab Sync    | Tauri 2, Rust, React                 | Keeps folders on the laboratory's computers in step with the laboratory files   | [Medilab Sync](../../functional/laboratory_module/applications/medilab-sync.md)    |
| Medilab Mobile  | React Native, Expo, TypeScript       | Tasks, scanning, photos, handover signatures, results and signing on the phone  | [Medilab Mobile](../../functional/laboratory_module/applications/medilab-mobile.md) |
| Odoo Server     | Odoo 20 Community, Python            | Business logic, the REST API under `/medilab/api/v1`, webhooks and scheduled jobs | [Laboratory files](../../specs/laboratory-files.md), [Scheduled jobs](../../specs/scheduled-jobs.md) |
| Database        | PostgreSQL 18                        | Business data of every module                                                   | [Architecture](../../infrastructure/architecture.md#database)                      |
| Filestore Bucket | S3 object storage                   | Content of laboratory files and attachments                                     | [Laboratory files](../../specs/laboratory-files.md#filestore)                      |
| Release Bucket  | S3 object storage                    | Signed releases of Medilab Mobile and their catalog                             | [Medilab Mobile](../../specs/medilab-mobile.md#updates)                            |
| Document Editor | ONLYOFFICE Document Server           | Edits test report drafts and templates in the browser                           | [Test reports](../../specs/test-reports.md), [ONLYOFFICE](../../infrastructure/onlyoffice.md) |

The container diagram shows no deployment: Cloudflare, `cloudflared`, Traefik, database replication, Mailpit, CloudBeaver, Grafana, Loki, Alloy and Argo CD are in [Architecture](../../infrastructure/architecture.md) and [Cluster](../../infrastructure/cluster.md).

## Components of the Odoo server

| Component     | Odoo module      | Responsibility                                                                                                                                              | Connects to                                                                                   |
| ------------- | ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------- |
| Laboratory    | `sol_laboratory` | Master data, sample collection, testing, signing, test reports, laboratory files, tasks, notifications, permissions, audit trail, scheduled jobs, REST API | Digital Signature Provider, Push Service, Email Service, the buckets and the Document Editor |
| E-commerce    | `sol_commerce`   | Customers, quotations, orders, prices, invoices, payments, support and the customer portal                                                                  | Laboratory, Payment Gateway                                                                   |
| Onboarding    | `sol_onboarding` | Reads trusted sources and stages master data for an administrator to review                                                                                 | Laboratory, Trusted Sources                                                                   |
| Assistant     | `sol_assistant`  | Answers people about their work and acts for them through declared operations                                                                               | Laboratory, Language Model                                                                    |
| Medilab Theme | `sol_theme`      | Colours, navigation, icons and login page of the back office and the portal                                                                                 | Web Application                                                                               |
| Odoo Platform | Odoo's own apps  | ORM, web, mail, portal, employees, calendar, sales, invoicing and payments, which the modules extend                                                        | Database, Email Service                                                                       |

## Related documents

- [Reports](../readme.md)
- [Context diagram](../context-diagram/readme.md)
- [Package diagram](../package-diagram/readme.md)
- [Functional documents](../../functional/index.md)
- [Shared requirements](../../functional/shared.md)
- [Architecture](../../infrastructure/architecture.md)
