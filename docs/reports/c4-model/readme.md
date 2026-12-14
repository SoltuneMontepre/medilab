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
- [workspace.json](workspace.json): the hand-made layout of the views in Structurizr
- [medilab-c4.drawio](medilab-c4.drawio): the three views as draw.io pages, drawn from the model in Structurizr's notation
- [medilab-c1-context.png](medilab-c1-context.png), [medilab-c2-container.png](medilab-c2-container.png) and [medilab-c3-odoo-components.png](medilab-c3-odoo-components.png): the draw.io pages as pictures
- [medilab-c4-compact.drawio](medilab-c4-compact.drawio) and its pictures [medilab-c1-context-compact.png](medilab-c1-context-compact.png), [medilab-c2-container-compact.png](medilab-c2-container-compact.png) and [medilab-c3-odoo-components-compact.png](medilab-c3-odoo-components-compact.png): the same views with narrower elements, each shape as tall as its longest text needs, and smaller text, closer together
- [tools/](tools/): the scripts that draw `medilab-c4.drawio` from the model and export its pictures
- [Relationships in the system context diagram](relationships.md): what its lines mean, how they differ from the flows of the context diagram and why none runs back to a person, with the passages of c4model.com that say so in `evidence/`

## Changing the diagrams

Edit `workspace.dsl`, then open it in Structurizr from the repository root:

```bash
docker run -d --name structurizr -p 8080:8080 -v "$PWD/docs/reports/c4-model:/usr/local/structurizr" structurizr/structurizr local
```

`http://localhost:8080` shows the views and reads the file again on every refresh. Their layout is placed by hand and saved in `workspace.json`; Git ignores the `.structurizr/` folder Structurizr writes next to it.

Then draw the draw.io pages again and export them, from `tools/` with Docker running and the Tahoma font installed:

```bash
npm install
npm run build
npm run export
```

`npm run build` exports the model to JSON with the Structurizr image and lays out each view with ELK's layered algorithm on every CPU thread. It samples layouts with different options and input orders, then keeps swapping the order of nodes and edges from the best ones, and writes the best layout of each view to `medilab-c4.drawio`. A layout is measured in this order: no line through a box, no label on a box, a line or another label, no line ending beside a person's head, no element inside a boundary it does not belong to, and no line leaving and re-entering its boundary, running along its border or over its name; then the fewest crossings; then the smallest page; then the shortest lines with the fewest bends. People stand in the first layer and external systems in the last. `--tries` and `--steps` set how many layouts it samples and how many swaps it tries from each.

`npm run export` writes the PNG files from `medilab-c4.drawio` as it is, so hand edits made in draw.io stay; `npm run build` overwrites them. `npm run build:compact` and `npm run export:compact` do the same for `medilab-c4-compact.drawio`: elements 0.6 times as wide, element text 0.75 times and labels 0.75 times as large, and 0.6 times the room between elements. It also counts bends right after crossings, before the size of the page, and routes the lines of the best four layouts of each thread again from scratch. Each end of a line takes a side of its box, and the ends on one side sit evenly spread along it, a single end in the middle, ordered by where their lines lead. Each line then takes the cheapest path through a grid of the free space, where a bend costs far more than length and a crossing costs two bends, so a line never bends more often than it must and goes round another line only when that saves more than two bends. Lines stay within the boxes and boundaries of the view: none goes round its outside, above its top row. Lines are then routed again with the others in place, an end of a line that bends twice or more tries the sides of its box that face the other end, and neighbouring ends on a side swap places, each change kept while it lowers the total cost. Each label sits where no other line runs within 16 pixels of it, so it is plain which line it names.

## Reading the diagrams

- Blue is MediLab, grey is outside it. A box drawn around elements, named in its bottom-left corner, is the boundary of the system or of the container.
- Lines cross with a small arc, and each line meets a box at its own point.
- An arrow points from the element that starts the interaction, and its label says what it does; the line under the label is the technology. [Relationships in the system context diagram](relationships.md) gives the reasons.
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
- [Relationships in the system context diagram](relationships.md)
- [Context diagram](../context-diagram/readme.md)
- [Package diagram](../package-diagram/readme.md)
- [Functional documents](../../functional/index.md)
- [Shared requirements](../../functional/shared.md)
- [Architecture](../../infrastructure/architecture.md)
