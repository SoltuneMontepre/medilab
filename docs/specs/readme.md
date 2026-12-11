# Specs

Technical specifications of parts of the system: their design, data and behaviour.

## Writing a spec

- A feature has a spec when building it needs technical design that the functional documents do not give, such as how permissions are enforced or how the scheduler picks a slot. Features that only maintain records described by the diagram need none.
- One spec per part of the system, named after it: `<topic>.md`, such as `permissions.md`.
- A spec starts with the user story IDs it covers, then states the goal and the design. It ends with **Related documents**.

```markdown
# <Topic>

Stories: US-AD13, US-AD15

## Goal

## Design

## Related documents
```

## Specs

- [Assistant](assistant.md): how the assistant reaches MediLab only through declared operations as the signed-in person, how its modes, confirmations and signing dialog are enforced, how actions are recorded and audited, and how it calls Claude on Amazon Bedrock
- [Audit trail](audit-trail.md): how actions on documents are recorded, protected, gathered into a document's history and reported
- [Brevo](brevo.md): which server sends Odoo's e-mail, from which address and to which recipients, how Brevo's events find their notification, and how Brevo is set up, checked and switched off
- [Digital signing](digital-signing.md): how Viettel Sign signs the PDF of a fully signed document, how the laboratory's certificate is read and watched, how outages are retried and how a signed PDF is verified
- [Document templates](document-templates.md): how one template mechanism prints more than one kind of document, which documents have templates, and how a quotation picks and fills its template
- [Document locking](document-locking.md): how a document is locked while one user edits it or a long operation runs, how others see it, are told when it is free, and how locks are released
- [Invoices](invoices.md): how advance, final and adjustment invoices use Odoo customer invoices, posted when money is collected, what is still owed, and who can post or correct them
- [Laboratory files](laboratory-files.md): which permission opens the laboratory folders, what a person may do with a folder and its files, the names and paths that are never computer paths, how versions are stored and numbered when saves come at once, how content is stored and verified in its bucket, how the API under `/medilab/api/v1` authenticates and answers, and how computers sign in with their own key
- [Medilab Mobile](medilab-mobile.md): how phones sign in as devices of the API, which routes each feature of the app calls, what a push carries and hides, how conversations refresh and how mandatory signed updates are answered
- [Odoo intelligence](odoo-intelligence.md): shared Odoo model and field navigation for editors and coding agents, with isolated worktree tooling
- [Onboarding crawler](onboarding-crawler.md): how trusted sources are read safely through adapters and one fetcher, how runs queue their pages, and how staged records are matched, accepted and traced
- [Payment requests](payment-requests.md): how advance and balance payment requests ask for money without an invoice, how verified payments accept a quotation and post its invoices, and what revisions, pending payments and expiry do
- [Payments](payments.md): how cash, bank transfer and PayOS payments are confirmed, rejected, receipted and reconciled by day
- [PayOS](payos.md): how the PayOS provider, its signed webhook, its jobs and its payment links behave
- [Permissions](permissions.md): how permission, role and person records become Odoo groups and accesses, and how the own-department scope is applied
- [Scheduled jobs](scheduled-jobs.md): how jobs, their item queues and runs work: handlers, claiming, retries, running by hand, the no-overlap rule, and the cleanup job with its archive files
- [Scheduling](scheduling.md): how bookings of sample tests are planned, share a machine and free it, how priority and internal due dates order the plan, how plan revisions are approved without breaking an expected return date, the tables that hold it and how today's bookings are upgraded
- [Testing dashboard](testing-dashboard.md): the period every figure, chart and table of the testing dashboard follows, which date each figure counts on, and how its details open over the page
- [Signatures](signatures.md): how a person keeps their signature image, how an authenticator code, asked at web login, confirms signing for a working day, what a signature keeps and how signed documents print their signatures
- [Settings](settings.md): how a module declares a system parameter with its default, how features read it, who changes settings and how modules install and uninstall independently
- [Stock costing and charges](stock-costing.md): how moves are costed, stock is valued and charged to cost centres, budgets are used up and charges are exported
- [Test reports](test-reports.md): versioned ONLYOFFICE templates, controlled DOCX drafts, protected business data and the saved PDF that approval and digital signing bind
- [Sync updates](sync-updates.md): public signed-artifact discovery, legacy refusals and separate current/legacy trust catalogs

## Related documents

- [Documentation conventions](../conventions/documentation.md)
