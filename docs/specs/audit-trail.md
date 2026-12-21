# Audit trail

Stories: SH-05

## Goal

Every action on a document is recorded once, with who did it, when, from where, and each changed field's old and new value, without code in each feature. This spec states how entries are written, how they are protected, how a document's history is gathered and how the trail is searched and reported.

## Design

### The audit mixin

`medilab.audit.mixin` is inherited by every document model of every MediLab module, in the same way as the permission mixin, including the Odoo models MediLab extends, such as `hr.employee`, `res.partner`, `sale.order` and its lines, `payment.transaction` and `ir.attachment`. Records the trail already describes are left out: signatures, which write their own entries on the document, and the signing processes their first signature starts; digital signatures, which the integration entry on their document describes, and the signings waiting for the certificate holder in the VNPT SmartCA app, which the integration and error entries on their document describe; the items and runs of scheduled jobs and the pushes of a notification, which the job's entries describe; document locks, whose release by an administrator is an `unlock` entry on the document; the changes of [laboratory files](laboratory-files.md), each the new current version that the version's own entry describes; the stored content of laboratory files, which the versions and uploads that hold it describe; and messages, their notifications and their emails, which the integration entries describe. So are the Odoo models MediLab only adds behavior to: users, whose personal data their contact records and whose access comes from their person's roles; API keys, whose removal is recorded as the sign-out of their [laboratory computer](laboratory-files.md#computers); views, menus, assets, window actions and reports, which installing a module sets; the accesses permissions generate, which the permissions' entries describe; groups, whose users come from people's roles and permissions, which their entries describe; the outgoing mail server, which comes from the environment; and currencies, which only write their amounts in words. So are models read from a query, such as the finance reports, which hold no records of their own. So are the conversations, messages and daily use of the [assistant](assistant.md), which are not documents: its actions and the requests for more of its daily limit are audited, and each change an action makes is an entry on the document it changes. So are the sources, sectors, organisations and page snapshots of [Onboarding](onboarding-crawler.md), which are not documents: the module ships the sources and sectors, a job copies the organisations from the sources, and a snapshot is a fetched page that its run's log names. A test fails when any other model a MediLab module defines or extends does not inherit the mixin. The audit trail is kept apart from Odoo's field tracking, which shows changes in a document's chatter. It writes one `AuditEntry` per record for each call that changes it, in the same transaction, so an action that is rolled back leaves no entry:

| Call     | Action                                          | Changes                                                           |
| -------- | ----------------------------------------------- | ----------------------------------------------------------------- |
| `create` | `create`                                        | One `AuditChange` per stored field given a value, old value empty |
| `write`  | `edit`, or `archive` when only `active` changes | One `AuditChange` per stored field whose value changed            |
| `unlink` | `delete`                                        | None; the entry's note keeps the record's display name            |

- Only stored fields are recorded; computed fields that are not stored, binary fields and Odoo's bookkeeping fields (`create_uid`, `create_date`, `write_uid`, `write_date`, `__last_update`) are left out. A model can leave out more fields with `_audit_exclude`, such as the time a mobile device last refreshed its token, or the source of an onboarding staged record, which only the developers see.
- The fields a document keeps on another record, delegated with `_inherits` or as writable related fields, such as a job's schedule kept on its cron, are recorded as the document's own. When that record is audited itself, it records them: a person's employee details are recorded on the employee and a subcontractor's contact details on its contact, and the person's and the subcontractor's histories include them.
- An entry on a part of a document, a record under it through `_audit_children` or a file attached to it, names that document in `parent_model` and `parent_id`, so the document's history keeps the part once it is deleted.
- A model records only some of its records when it overrides `_audit_scope`. Files are recorded only when they are attached to an audited document, such as a sample's photo; Odoo's own files, such as web assets and the stored values of image fields, are not. Ratings are recorded only when they are a customer's feedback on an order; the ratings of other Odoo apps are not. A file attached to a document after it was uploaded is recorded as created then. Its content is not recorded; its checksum and size show that it changed.
- A call that changes no recorded field writes no entry. A document edited together with the documents under it, such as a regulation and its limits, writes no entry for the list itself: each document under it writes its own.
- Values are written as text: a relation as the display name and id of the record, a selection as its value, a date in ISO format. A relation changes when it points to other records, not when a record it points to is renamed.
- Values are shown as each reader reads them, in the History panel, the entry's form and the report: a selection by its label and a yes or no in the reader's language, a date and a time in the reader's format, a time in their time zone, and a record by its name without its id. A masked value, and a value of a field that no longer exists, are shown as written.
- A note the system writes, such as that of a sent email, is kept in every installed language, so each reader reads their own; the archive file keeps it in each language.
- Masked values are never written in full, in the entries written from now on and, when a module is upgraded, in those written before. A secret is written as `***`: the token that opens a document without signing in, such as an order's portal link, a mobile device's push token, Odoo's database secret, and the credentials of a payment provider. Personal data keeps only enough to tell values apart: the first letter and the domain of an email, such as `a***@example.com`, and the last three characters of other text, such as `***567` for a phone; a value that is not text, or text of six characters or fewer, is written as `***`. Personal data is a contact's email, phone, address and tax ID, the same details of the party a document is made out to, a customer's citizen ID, an employee's work email and phones and the details Odoo shows only to HR, such as a private phone, and the payer's email, phone and address on a payment transaction. A field is masked with `audit_mask=MASK_SECRET` or `audit_mask=MASK_PERSONAL`, or by its model's `_audit_mask`.
- Entries are written with full rights, so a person who cannot read the audit trail still produces entries.

Other actions are written by the feature that owns them through `_audit(action, note=None)` on the mixin, on the document they act on. An action without a document, such as a webhook refused before it names one, is an entry without a document; an action on a document that is not audited names the document in its note.

| Action        | Written when                                                                                                                                                                          | Note                                   |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| `sign`        | A person signs a level of the document's chain                                                                                                                                        | The level                              |
| `approve`     | The last signature approves the document, after its `sign`                                                                                                                            | The chain                              |
| `reject`      | A person rejects the document                                                                                                                                                         | The level and the reason               |
| `withdraw`    | A person withdraws their signature                                                                                                                                                    | The level                              |
| `signing_code` | A person enters a good or a wrong code of their [signing authenticator](signatures.md#signing-confirmation), or codes are refused after too many wrong ones, on the person         | What happened, never the code          |
| `download`    | A person downloads a printed report or a file of the document, see below                                                                                                              | The report or the file                 |
| `unlock`      | An administrator releases a stuck [document lock](document-locking.md)                                                                                                                | The holder of the lock                 |
| `job`         | A job run ends, on its scheduled job                                                                                                                                                  | The run's result and its items counted |
| `integration` | MediLab calls another system or another system calls MediLab: each call to PayOS, email sent, Firebase push, PayOS transfer, Brevo email event, PDF VNPT SmartCA signed and reading of its certificates, and a test report issued with the Lab Head's signature in MediLab because VNPT SmartCA could not sign it, with VNPT SmartCA's error | The system and what it did             |
| `error`       | An item fails for good, on its scheduled job, or an integration fails: an email the mail server refuses, a token Firebase rejects, a webhook refused for its token, signature or body, a PDF VNPT SmartCA did not sign; a mandatory customer notice that reaches a contact with no portal account and no usable email address; or [reconciliation](laboratory-files.md#stored-content) finds the laboratory files bucket and its stored content disagree | The item, or the system, and the error |

- A download is recorded where a printed report or a file is served: the report routes Odoo's print button uses, a PDF opened or downloaded from the portal, an invoice's documents from the portal or Odoo's Download action, a payment receipt, a quotation's stored PDF, a file downloaded through Odoo's content routes, recorded on the file, and a version of a laboratory file downloaded from the bucket, through the laboratory files API or the version's form, recorded on its file with the version's number. A report shown as HTML and a file shown in the browser are pages, not downloads.
- Emails are recorded on the document of their message when Odoo's mail queue sends them, so every email through Brevo is recorded, whichever feature sent it. An email that `BREVO_ALLOWED_RECIPIENTS` holds back from Brevo also gets an entry saying so; see [Brevo](brevo.md#allowed-recipients). Brevo's events are recorded only for emails MediLab sent; an event that matches none of them is not.
- The webhook routes, `/payment/payos/webhook` and `/medilab/brevo/webhook`, are public, and each refused call writes an error entry that stays until the retention period. They are rate limited in front of Odoo, so refused calls cannot grow the trail without bound.
- An integration entry is written in the same transaction as the work it is part of. A call whose work is rolled back, such as a job item that fails, leaves no entry; the item's error is recorded when it fails for good.

### Source and user

| Source   | When                                                                                  |
| -------- | ------------------------------------------------------------------------------------- |
| `job`    | The call runs inside a job run, and the entry links the run, or in another Odoo cron. |
| `assistant` | The call is an action of the [assistant](assistant.md), and the entry links the action. It wins over `api` and `screen`. |
| `api`    | The call comes through Odoo's external API, a route of the mobile app or a webhook.   |
| `system` | A module is installed or upgraded, such as the permissions it ships.                  |
| `screen` | Any other call from a signed-in user.                                                 |

An entry names the record that caused it by its model and id, which the module of that record sets, so the Laboratory module does not depend on it: the Assistant module sets the source `assistant` and names the action. The entry's form, the lists of entries and the History button show the source in the reader's language and the action, which opens.

The user is the signed-in Odoo user, also when Odoo acts as the superuser for them, as the portal does to read a customer's invoice; none for a webhook or a visitor who is not signed in; for a job, the user who ran it by hand, or none for a scheduled run.

### Settings

Signing in to and out of Odoo is not recorded: the trail holds what is done to documents. A computer signing in to the laboratory folders, signing out and being revoked are recorded, as the creation and edits of its [laboratory device](laboratory-files.md#computers). Settings are audited by auditing writes to Odoo's system parameter table, so each changed setting records its key and its old and new value; a setting that holds a secret is written as `***`, both values.

### Protection

Nobody edits or deletes an audit entry or change, administrators included: the models have no `edit` or `delete` permission, and their `write` and `unlink` refuse every call. Only the cleanup job (SH-09) removes entries, through a method the job calls with its own context, once they are older than the audit retention period and written to an archive file.

### History of a document

Every audited form has a **History** button in its button box, shown to those who can read the trail, that opens the entries of the document, of the documents under it and of the files attached to them, newest first; a form without a sheet gets the button box below its header. A model names the relations of the documents under it in `_audit_children`, such as `sample_ids` on a test request, `test_ids` on a sample, `result_ids` on a sample test and `order_line` on an order, and the history follows them recursively. Parts and files deleted since still show, found by the document their entries name.

### Log of a form

The forms of a task, a test request and a support request have an **Audit Log** tab, shown to those who can read the trail, that lists the same entries as the History button, newest first, with each entry's date, user, action, document type, changes and note. The forms of a sample and a sample test show the same entries as an **Audit Log** panel beside the sheet on wide screens and below it on narrow ones, instead of a tab. The panel is a feed like the chatter's: each entry shows its user's avatar and name, or its source when no user acted, its date, action and document type, then each change on its own line as `Field: old → new`, then its note. Beside the sheet it resizes and collapses as the chatter does ([UX and UI](../conventions/ux-ui.md#user-flow)).

The panel on the form of a [sample test](../functional/laboratory_module/features/tester.md#1-planning-us-t01-to-us-t04-us-t19-to-us-t21-us-t31) is for whoever reads sample tests, not only those who read the trail. It lists the entries of the test, its bookings, its results and its testing tasks; an entry of a testing task names the test as its document. The change of the reason a testing task was moved is left out, as the reason is free text: the sample test's form shows it to the people of the task's department and to whoever reads the task. The panel reads them with the `sample_test.read.all` permission, which gives read access to the entries and changes about sample tests and to no others, and not to the Audit Trail app. The panel on the form of a sample is the same for whoever reads samples: the `sample.read.all` permission gives read access to the entries and changes about samples and the documents directly under them, and to no others.

### Search and reports

- The **Audit Trail** app holds the trail and the report.
- An **Audit trail** screen lists entries, searched by document type, document, user, period, action, source and assistant action, with the changes of each entry.
- Once a document is deleted, its entries are named, and found, by the name its delete entry keeps.
- An **Audit report** for a period, filtered the same way, prints as PDF or exports to a spreadsheet, one row per change; an entry without changes is one row.
- The retention period, in days, is set in the Laboratory block of [Settings](settings.md) and kept in the system parameter `sol_laboratory.audit_retention_days`. It is empty by default, and empty or 0 keeps entries for ever. Once it is set, the [cleanup job](scheduled-jobs.md#cleanup) writes each calendar month older than the period to an archive file, which administrators list and download under Audit Trail, and then removes the month's entries.

### Document types of this feature

| Document type | Actions | Scopes |
| ------------- | ------- | ------ |
| Audit entry   | read    | all    |

The administrator holds it like every permission; it can be given to an auditor role. The changes of an entry are read with it.

## Related documents

- [Shared technical features](../functional/shared.md): SH-05, SH-09
- [Permissions](permissions.md)
- [Approval and signing chain](../business/approval-and-signing-chain.md)
- [Database diagram](../infrastructure/database/laboratory/laboratory.prisma)
