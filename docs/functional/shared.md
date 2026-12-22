# Shared technical implementations

This document describes the technical capabilities shared by every module (E-commerce, Inventory and Laboratory). They are not specific to any actor: users meet them as behaviour of the whole system, and developers and system administrators build and configure them once. It is a reference for developers and system administrators.

Each requirement has an ID (`SH-nn`) so that module documents can refer to it.

## I. Business requirements

### 1. Platform

#### SH-01 Modular installation and integration

The system consists of three modules (E-commerce, Inventory, Laboratory) that can be installed independently and work together when installed together.

- E-commerce and Inventory depend on Laboratory; Laboratory depends on neither.
- Installing a module never requires installing a module that depends on it.
- When two modules are installed, the integration between them is active without extra configuration. Features that need a module that is not installed are hidden, not broken.
- Each module can be upgraded without losing the data of the others.
- Uninstalling E-commerce warns first; test requests keep the number of their order as text.
- The MediLab look is the optional Medilab Theme module (`sol_theme`), which depends on no other MediLab module and that no MediLab module depends on. Installing or removing it changes only how the system looks and whether the user can resize and collapse the chatter beside a form.
- The Onboarding module (`sol_onboarding`) is optional: it depends on Laboratory and only the demo data module (`sol_demo`) depends on it. Uninstalling it leaves the master data it created.
- The Assistant module (`sol_assistant`) is optional: it depends on Laboratory, and no MediLab module depends on it. Uninstalling it removes the assistant and its conversations and leaves every document it changed.
- Each module builds on Odoo Community apps and installs them with itself, as listed in [Module boundaries](../business/module-boundaries.md#odoo-apps). No module needs Odoo Enterprise.

Acceptance criteria:

- Laboratory installs and runs alone, and looks like standard Odoo without the theme.
- The theme installs on an Odoo database without any MediLab module.
- Every module installs on Odoo Community without any Enterprise app.
- E-commerce and Inventory each install on top of Laboratory without the other being present.
- Uninstalling E-commerce or Inventory leaves Laboratory data intact.
- Uninstalling E-commerce shows a warning before it runs, and afterwards every test request created from an order still shows that order's number.
- Uninstalling Onboarding leaves the master data accepted from it intact.

#### SH-02 Simple installation and configuration

Anyone with Odoo 20 experience can install and configure the system without developer help.

- Installation follows the standard Odoo way: add the module, update the app list, install.
- Everything a laboratory needs to adapt (company details, numbering, deadlines, e-mail, payment and signing providers, languages) is available in the settings screens, not in code.
- A fresh installation has working defaults and, optionally, demo data to try the system.
- A setup guide lists the steps in order and what to check after each.

Acceptance criteria:

- A new installation can run the full order-to-result flow after following the setup guide, without editing any code.

#### SH-03 Configuration through settings and system parameters

The system's behaviour is driven by configuration, not by hard-coded values.

- **System parameters** hold values such as the quotation payment deadline, reminder intervals, upload size limits and numbering formats.
- **Configuration files** (environment variables) hold deployment settings and secrets, such as provider credentials. Secrets never appear in the database, logs or documents.
- Settings are changed from the settings screens by administrators; every change is audited (SH-05).
- A new option is added by declaring it with a default, so existing installations keep working after an upgrade.
- Each system parameter is a settings field declared by its module, with a type, a default and a help text in each language, and stored in Odoo's system parameter table.
- Settings that change behaviour of existing documents apply to future documents only.

Acceptance criteria:

- Changing the payment deadline setting changes the deadline of the next quotation, not of those already sent.
- A missing optional setting falls back to its documented default.

### 2. Trust and traceability

#### SH-04 Signatures and digital signing

**Approving a document is signing it.** There is one concept: a user with the right role signs a document in the system, and that signature is the approval. There is no separate approval step and no separate signing step.

| Item             | Rule                                                                                                                                                                                                                     |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Who signs | The role required by the document's approval chain, for example the Head of Sales for a quotation above the approval thresholds, the Head of Department for a test result and the Lab Head for a test report. Chains can have several levels, each signing in turn. The Head of Department may approve results they entered; the Lab Head reviews the approved results and signs the report before issue. |
| One level each | A person signs at most one level of a document version. The only exception is a Head of Department approving a result they entered. |
| Chain levels | A document keeps the chain levels it had when its signing process started; a changed chain applies only to signing processes started afterwards. The signing process of a document version starts with its first signature or rejection. |
| Absent signers | A level can be signed by any holder of its role, or by a holder of a higher level's role in the same chain, in their own name; that person then signs no other level of the document version. When no holder of the top level is available, an administrator gives its role to a backup for a limited time, recorded in the audit trail. Overdue signing tasks remind their assignees. |
| What is recorded | For every signature: the signer, their role and level, the time, the document version signed, with the hash of its content for a document whose content has one, such as a laboratory file version, and a copy of the signer's signature image. The signer is the logged-in user; signing needs a deliberate action (and confirmation), not just opening the document. |
| Signature image | Each person keeps their handwritten signature in their account, drawn on the screen or uploaded, and only they set it. A person without one cannot sign. Printed documents show the image each signature copied when it was given. |
| Confirmation | Signing is confirmed with a code from the person's authenticator app, set up for signing only; it does not change how anyone signs in. A good code lets them sign again on the same browser or phone for a few minutes, 10 by default, without another code. The Lab Head's signature of a test report while digital signing is on asks for no code: VNPT SmartCA digitally signing the report confirms it, and a code is asked only when VNPT SmartCA fails. |
| Rejection        | A signer can reject with a reason instead of signing. The reason is kept and the requester is notified.                                                                                                                  |
| Documents        | Quotations, test results and any other document type that has an approval chain. Invoices have none.                                                                                                              |

**Digital signing follows completion of the approval chain.** The system has the signature provider (see VNPT SmartCA below) digitally sign the PDF with the laboratory's certificate and stores the signed file. For a test report, it signs the prepared PDF after the final approval and stores it before issuing the report. Printing or exporting returns the stored PDF and can retry pending signing. Users do not sign certificates by hand.

- One laboratory certificate signs every digitally signed document, whoever signed the approval chain.
- The test report is the document type that is digitally signed. Another document type joins by naming the report it prints; the rules below then apply to it.
- The signed PDF is stored with the document, together with the signature details and the time, so the same file is returned every time it is downloaded.
- Only documents that have been fully signed (final level approved) are eligible for digital signing. Approval-chain completion does not mean the PDF has a digital signature or that the report is issued. A document still under approval prints as a draft, clearly marked, without a digital signature.
- Every signed PDF can be verified: it shows who approved it (from the signature records), that the digital signature is valid, and that the content has not changed. Verification is a public page, open to the customer without logging in: they upload the PDF and see the result. Each signed PDF prints the page's address.
- Signed PDFs carry no timestamp or long-term validation data. A signature records who authorized the document and is responsible for it; the verification page checks a PDF against its stored record, also after the certificate has expired.
- If the provider is unavailable, the approvals stand, the document is not printed as digitally signed, and the user is told and can retry; signing is also retried automatically. A test report stays unissued and pending digital signing, without customer delivery, download, release notification or replacement of the previous report. Nothing is shown as digitally signed unless the provider confirmed it.
- When the provider fails as the Lab Head signs a test report, the Lab Head confirms their signature with their authenticator code instead, and the report is issued at once with their signature, without a digital signature, as when digital signing is off; it is not digitally signed later. A report already pending digital signing is issued the same way by the Lab Head with their code. A signing the certificate holder refused in the provider's app is not issued this way.
- Digital signing can be turned off in Laboratory settings. A report then stores its approved prepared PDF without a digital signature and issues it. An issued PDF stays unchanged if the setting changes later.

Acceptance criteria:

- With digital signing on, printing a fully signed document returns a digitally signed PDF without any extra step from the user; an already issued report always returns its stored PDF.
- Printing a document that is still under approval returns an unsigned, marked draft.
- A signed PDF fails verification if any of its content is changed.
- A provider outage preserves the approvals and retries digital signing. A test report is issued only after its signed PDF is stored; retries cannot issue stale content or notify the customer twice.
- With digital signing off, a test report stores and issues its approved PDF without a digital signature.
- The signature record shows the signer, role, time and document version for every level.
- A person signs without drawing their signature again, and the printed document shows it; replacing it later leaves documents signed before unchanged.
- Signing without a signature image, without a signing authenticator or without a current authenticator code is refused; within the confirmation window on the same browser or phone, no code is asked again.
- With digital signing on, the Lab Head signs a test report without a code; when the provider fails, a code is asked and the report is issued without a digital signature, and the audit trail records the provider's error.
- What refuses a signature anyway, such as a result without a value, is refused before the code is asked.
- A person who signed one level of a document version cannot sign another level of it, except a Head of Department approving a result they entered.
- Changing a chain leaves the levels of a document whose signing has started unchanged.
- A holder of a higher level's role can sign a lower level in their own name, and then cannot sign their own level of that version.
- A role an administrator gives a backup for a limited time is removed when that time ends, and both changes are in the audit trail.
- A PDF signed while its certificate was valid still passes verification after the certificate expires.
- A signature record never changes once it is given, not even by an administrator; only its withdrawal is recorded, once.

#### SH-05 Audit trail

Every action in the system is recorded and can be reported on.

- **What is recorded:** user actions (create, edit, delete, approve, sign, download), system events (scheduled jobs, integrations, errors) and data changes with the old and the new value.
- **Each entry has:** who (user or system), when, what (document and field), the old and new value, and the source (screen, API, job, the assistant acting for the person, or the system installing or upgrading a module).
- Audit entries cannot be edited or deleted by any user, including administrators. Only the cleanup job removes them, once they are older than the audit retention period and written to an archive file (SH-09).
- The audit retention period is a system parameter. Until an administrator sets it, entries are kept for ever.
- Authorised users (administrators and auditors) can search the trail by document, user, period and action, and open the full history of one document. The history of a document includes the entries of the documents under it, such as the samples and sample tests of a test request, also once a sample is deleted.
- **Audit reports** can be generated for a period and exported for compliance purposes.
- Personal data in the trail is limited to what is needed to identify who acted. Personal data in a changed field, such as an email, a phone or an address, is masked so its value is never shown in full.
- A rejection records who rejected, at which level, the version of the document rejected and the reason.
- An entry records one action; an edit lists each changed field with its old and new value. An entry written by a scheduled job links to the job run. Signing in and out is not recorded.
- Odoo's field tracking shows the changes of a document in its chatter to everyone who reads it; the audit trail is the record that no one can edit or remove, kept apart from the chatter.

Acceptance criteria:

- Changing a price shows who changed it, when, and from what to what.
- An administrator cannot remove an entry from the trail.
- The history of a test request shows the changes to its samples and sample tests.
- A report for a given period lists every signature, approval and deletion in that period.

#### SH-06 Locking of documents in use

Two users cannot change the same document at the same time.

- When a user starts editing a document, the document is locked for others; they can still read it.
- Others who try to edit see who holds the lock and since when, and can ask to be notified when it is released.
- The lock is released on save, on cancel, when the user leaves, or automatically after a period of inactivity, so a closed browser does not block the document.
- An administrator can release a lock that is stuck; this is audited.
- Long operations, such as sending a quotation or confirming a payment, lock the document for their duration so they cannot run twice.
- A document has at most one active lock. The inactivity period is a system parameter (SH-03), 15 minutes by default.
- Others see a lock taken or released as it happens, without reloading, through Odoo's bus.

Acceptance criteria:

- A second user opening a locked document sees who is editing it and cannot save changes.
- A lock abandoned by a closed browser is released after the inactivity period.

#### SH-07 Signed documents are locked

Once a document is signed it cannot be modified. Because approving is signing (SH-04), this applies from the first signature of the approval chain.

- From the first signature the document is read-only for everyone, including administrators.
- **Until the document's process is completed**, a signer at any level, the final level included, may withdraw their own signature, even after losing the permission or the role of their level, once every signature given after theirs is withdrawn. This reopens the document for editing; every withdrawal is audited and the document must be signed again from that level.
- **After the document's process is completed**, such as a completed result or order or an issued report, it cannot be reopened. The one exception is the Lab Head's rejection of an unissued report, which withdraws the approvals of the results it names. A person allowed to edit that document type, or to deliver reports for a report, or the salesperson of the customer's support request about the report's order, raises a **change request** with the proposed changes and reason. This applies to results, reports, quotations and orders.
- The change request follows an approval chain defined per document type, for example the Head of Sales for a quotation or the Head of Department for a test result and the Lab Head for a test report.
- While it waits for a signature, the change request is a task of the role of the chain level that signs next, which moves to the next level's role after each signature and back when a signature is withdrawn ([Reports and change requests](laboratory_module/overview.md#reports-and-change-requests)).
- When the chain approves, create an unsigned **new version** linked to the unchanged signed one, and sign the new version again. Results mark the previous version replaced at correction. An issued report remains the issued version until its signed replacement is issued; [linked result and report corrections](laboratory_module/overview.md#reports-and-change-requests) wait for all required result approvals and use a fresh report signing task.
- Anyone concerned can follow the status of the change request: requested, approved, rejected, applied.
- A step recorded after the process, such as a report's delivery, is not a signature: the person who recorded it can revoke it until someone else acts on it, and revoking it leaves the signed document as it is ([Delivering reports](laboratory_module/features/sample-delivery-staff.md#4-delivering-reports-us-sd14-us-sd20)).
- A rejected request leaves the signed document untouched and records the reason.

Acceptance criteria:

- No screen or API changes a signed document.
- A signer can withdraw their signature while no signature given after theirs stands and the document's process is not completed, and the document is then editable again.
- A signer who has lost the permission or the role of their level can still withdraw.
- After the document's process is completed, no signature can be withdrawn, except the result approvals a Lab Head's rejection of an unissued report names.
- An approved change request produces a new version linked to the old one; the old one stays readable.
- The status of a change request is visible to the requester at every step.
- A change request waiting for a signature is a task in the to-do list or queue of the role whose level signs next; approving or rejecting the request closes the task.

### 3. Operations

#### SH-08 Multiple languages

All user-facing text can be translated, and users choose their language.

- Every label, message, e-mail template, document template and report can be translated.
- A user switches language from their profile at any time; the screen changes immediately and the choice is remembered.
- A visitor who is not signed in, such as on the login page, reads Vietnamese unless they choose another language; the browser's language does not choose it.
- Customers receive e-mails and documents in their own preferred language.
- A new language is added by installing it and translating the texts; no code change is needed.
- Fall back to the default language when a text is not translated yet.
- Dates, numbers and currency follow the language's format, the same on every page, e-mail and document: an amount a page updates as the user edits reads as the amounts the server shows, a day shown without its year keeps the language's order of day and month, and times show hours and minutes, without seconds.
- Times are shown in the user's time zone, on the pages the server renders as in the browser. A new user, such as a customer who signs up or is invited, starts in the company's time zone and takes the browser's at their first sign-in in a browser; a user without one reads times in the company's.
- An amount in words, such as an invoice's total, is written in the document's language. In Vietnamese it is written as Vietnamese invoices write it, with the hundreds and tens of every group after the first: 1,005,000 VND is "Một triệu không trăm lẻ năm nghìn đồng". Another currency keeps the name Odoo gives it in Vietnamese.
- Languages and translations are Odoo's own: a language is installed from the settings, and every text is translated through Odoo's translation files. English and Vietnamese are installed with the Laboratory module.
- E-mails, document templates and reports render in the recipient's language: the customer's contact language for customers, the user's language for staff.
- A check in CI fails, listing them, when a user-facing string of a MediLab module has no Vietnamese translation.

Acceptance criteria:

- A user who switches to another language sees no untranslated labels in the screens that have been translated.
- Adding a language does not affect users of other languages.
- A customer without a time zone of their own sees a support request's time in the company's time zone, the same in the Support list as in its conversation.
- An invoice of 1,005,000 VND shows "Một triệu không trăm lẻ năm nghìn đồng" to a Vietnamese customer and "One Million Five Thousand Dong" to an English one, on the portal, printed and in its email.

#### SH-09 Scheduled tasks

Recurring work runs by itself, and its health is visible.

Typical jobs: payment reminders, quotation expiry, retention and expiry checks (Inventory), report generation, e-mail retries.

- Each job has a schedule (interval or fixed time) that an administrator can change.
- Administrators see every job with its last run, next run, result and duration, and can open the log of each run.
- A failed job is retried automatically a limited number of times with a growing delay; after that it is marked failed and an administrator is notified.
- An administrator can run a job by hand and retry a failed one.
- A job is safe to run twice: running it again never sends a duplicate reminder or creates a duplicate record.
- Jobs do not run on top of themselves: a second run waits or is skipped while the first is running.
- **Job and queue.** Each job has a unique key and is scheduled by an Odoo cron that administrators configure. A job works through a queue of items: each item is one unit of work, such as one reminder to send, with a key unique within the job, so the same work is never queued twice. An item is retried with a growing delay up to the job's number of attempts, then marked failed. A run claims the items it takes; an item claimed longer than the job's claim timeout, such as after a crash, goes back to the queue.
- Each run records when it started and ended, its result, its log, and who ran it by hand; how many items were done and remain comes from Odoo's cron progress.
- **Cleanup job.** A cleanup job removes housekeeping records older than their retention period: finished job items and job runs, released and expired locks, read notifications and their pushes, mobile devices turned off, and audit entries older than the audit retention period. Each retention period is a system parameter, 90 days by default; the audit retention period is empty by default, which keeps entries for ever. It never removes business records or signatures.
- **Archive files.** Only audit entries are archived; the other records are removed without one. Before it removes audit entries, the cleanup job writes them to a compressed archive file per period, stored as an Odoo attachment in object storage, checks the file, and only then removes the entries. Administrators can list and download archive files; an archive is never loaded back into the system.
- Backups of the whole database and file store belong to the hosting, not to the application.

Acceptance criteria:

- A job that fails shows its error in the run log and is retried.
- Running a payment-reminder job twice in a row sends each reminder once.

#### SH-10 Tasks and to-do list

Work waiting for someone is a task with a deadline, and every person sees their tasks in one to-do list.

- **Tasks are MediLab's own.** A task has its chatter and attachments. Tasks are internal: a task is assigned to one internal Odoo user, so everyone who does tasks has a login. Waiting work is never an Odoo activity: a person finds it in their to-do list and queues, and learns of it from notifications in the bell of the application's top bar.
- **Task types.** Each kind of task, such as sample collection, testing a parameter or signing a document, is a task type. Task types come with the modules that create their tasks; administrators neither create nor remove them. A task type says what creates its tasks (an event, or people by hand), where new tasks go (the queue of the department the event names, the holders of a role, the administrators, or the person the event names), and the deadline when the document gives none. Administrators choose where new tasks go and the default deadline.
- **Owner.** Every task belongs to a department, a role or the administrators, also while it is assigned to a person. When nobody there holds or claims it, it stays unassigned in that queue and administrators are notified. Archiving the last holder of a role that an active task type routes to shows a warning.
- **Created by the system or by people.** The system creates a task when its event happens, such as a sample being received. People can also create a task and assign it with a deadline, such as sales scheduling a sample collection on an order.
- **Waiting work.** Every step of a module that waits on a person is a task, so nothing waits where nobody sees it. Each module document names its task types: what creates the task, who receives it, when it is done or cancelled, and its default deadline.
- **Linked documents.** Only the system links a task to the document it opens and sets its type. Nobody changes a task's type or document afterwards. A task acts on its document, such as a testing task showing its method's steps or moving its test along as it is assigned, only while the system linked it. A task stored before this rule is trusted only when its audit trail shows it was created that way and never changed; an administrator reviews the others.
- **Department queue.** A task routed to a department waits in that department's queue until the head of department assigns it to a person or a person of the department claims it. Claiming a task shows a notice and opens My Tasks with the claimed task first; its document opens from the linked record or the line. When two people claim the same task at once, the second is told it is already claimed. A task routed to a role waits the same way until one of the role's holders claims it. The queue shows when each task was created.
- **Access.** Every person sees the tasks assigned to them and the queues they can claim from without any permission. Creating tasks by hand, assigning, reassigning and cancelling them, and seeing other tasks need the task permissions, such as those of the person's department for a head of department.
- **Reassigning.** Moving a task to another department, or an assigned task to another person, needs a reason, which is kept on the task and in the audit trail. An assignment that needs no reason, from the queue or by claiming, clears the reason of the last move. A testing task stays in the department of its test's way of testing and cannot move to another department; it goes only to a person of that department, or to a person who may claim the testing tasks of every department, such as the Lab Head.
- **Duration.** A task records when it was first assigned to a person, by claiming or by an assignment, and, once done, the minutes from then to its completion. Moving it to another person keeps the first time.
- **Assignment notice.** Assigning a task to a person, when creating it or when moving it, sends the `task.assigned` notification to them, unless they assigned it to themselves. The notice of a move gives its reason. Claiming a task notifies nobody.
- **Queue notice.** A task that starts waiting in a queue, when it is created there or moved to another department, sends the `task.queued` notification to the people who can claim it from that queue: the people of its department, the holders of its role or the administrators, except the person whose action put it there, so a new order or a payment to review reaches the people who can claim it. A testing task sends none: the department's own scan queues it and its plan books it.
- **To-do list.** A person's to-do list shows their open tasks, soonest deadline first and not grouped, each with how soon it is due and when it was created: a deadline before today is red and one today is yellow. Sorting by creation brings the newest tasks first. Clicking a task opens its document at the action to take, such as entering a result or signing.
- **Landing page.** An internal person who signs in opens the application on their to-do list, not on Discuss. A person whose home page was set otherwise keeps it.
- **Start page.** The Tasks app opens on the [operations board](../specs/scheduling.md#operations-board) for the people of the laboratory, which links to their open and overdue tasks, the tasks they can claim and what waits for their approval or signature: results to approve, laboratory file versions to sign, bookings to approve and change requests to approve, each opening the list of those records. Anyone else opens on their tasks. Their tasks, their finished tasks and all the tasks they can see open as a list, a calendar or a timeline. A task list shows the columns of a laboratory run, such as the planned and proposed start, end and machine, the samples in the run, where it moved from and the location, only when one of its tasks has a value there.
- **Tasks of a test request.** A task on a test request, or on a document of one, such as a sample, a sample test, a booking, a result, a report, a handover or a change request on a result or a report, belongs to that test request; tasks on quotations, orders and general tasks belong to none. The task lists can be searched and grouped by test request, so the Lab Head and the head of a department see the testers' tasks of one request together. Each request's group shows how many of its tasks are done out of those not cancelled, counting done tasks the filter hides, how soon the request is due by its expected return date, or else the date the customer wants, the date it was made, a link that opens the request for those who may read it, and how many of its tasks wait for the person: assigned to them and not finished, or in a queue they can claim. The Waiting for Me filter lists only those tasks. Each task's title adds what its document is about, the sample's name or type and the customer, when the person may read the document, so tasks of one type tell apart. A task list that is not grouped lists the tasks of a test request together under a row for the request, which folds like a group and indents its tasks, when it shows two or more of them; a request's only task in the list, and a task on no request, lists on its own. The list offers the order: newest first by each request's latest task, the default, most urgent first by the earliest deadline, or oldest first by each request's first task; the tasks under a request follow the same order. Sorting by a column lists the tasks in that order instead, until the person chooses one of these again. While grouped by test request, the same choice orders the groups: by the date the request was made, by its due date, or oldest first; tasks on no request come last. The choice is kept for the person's next visit.
- **Actions on a selection.** Claim, Start, Mark Done and Cancel on selected tasks show only when they suit at least one of them. They act on each task they suit and skip the others, then tell how many were done and why the first skipped ones were skipped, and the list reloads.
- **Lifecycle.** Every task goes through the same statuses: open, assigned, in progress, then done or cancelled. The state of the work itself, such as a sample or a result, belongs to that document.
- **Done.** A task created by the system is done when its work is done, such as when the result it asked for is submitted. A task created by hand is marked done by its assignee. Done tasks move to the person's completed list. A system task nobody claimed that is done by the action of a person who could have claimed it, such as an accountant confirming a payment straight from the queue, is given to that person, so it moves to their completed list.

Acceptance criteria:

- A task assigned to a person appears in their to-do list with its deadline.
- A task due before today shows its deadline in red in the to-do list.
- The to-do list is not grouped and shows when each task was created; by default the newest task comes first, with the other tasks of its test request under the request's row.
- A test request with a single task in the list shows that task as an ordinary row; once a second of its tasks is listed, both show under the request's row.
- Grouped by test request, a request with a task assigned to the person, or in a queue they can claim, shows how many tasks wait for them; an approval task such as signing a report sits under its request.
- Tasks whose queue was renamed in another language, before or after they were created, group under one name.
- A task another person assigns to someone notifies the assignee; a task claimed or assigned to oneself notifies nobody.
- A task that starts waiting in a role or department queue notifies the people who can claim it, but not the person who queued it; a testing task notifies nobody of its queue.
- Each step a module document lists as waiting on a person appears as a task in someone's to-do list or queue.
- A person can claim an unassigned task of their own department, not of another; a task already claimed cannot be claimed again.
- Claiming a selection of queued and assigned tasks claims the queued ones and names the skipped ones; Claim does not show when no selected task can be claimed.
- Grouping the task lists by test request lists every testing task of a request under it, whoever it is assigned to.
- A test request's group shows its done and total tasks, its due date and request date, and opens the request.
- Reassigning a task without a reason is refused.
- Moving a testing task out of the department of its way of testing, or giving it to a person of another department other than the Lab Head, is refused.
- A task created by hand that names a document, or a change to a task's type or document, is refused; a task changed that way before the rule never acts on its document.
- Clicking a task opens its document at its action.
- A testing task is done when its result is submitted, without anyone marking it.
- Changing where a task type's tasks go routes its new tasks there; existing tasks stay where they are.
- A task whose role nobody holds stays unassigned in that role's queue, and administrators are notified.
- A task the system creates in a role's queue notifies the role's other active holders.
- A queued task done by the action of someone who could claim it appears in that person's finished tasks.
- My Tasks, All Tasks and the department queue show no laboratory-run column when none of the listed tasks fills it.
- Archiving the last holder of a role an active task type routes to shows a warning.

#### SH-11 Schedules and reminders

Tasks with a planned time, bookings of sample tests and resource reservations appear on schedules, and people are reminded before they start. A booking schedules one sample test for one tester and one interval, on a machine only when its way of testing needs one, and reserves every bookable location its method's steps name; [Scheduling](../specs/scheduling.md) states how bookings are planned, accepted and moved.

| Schedule              | Shows                                                                                     |
| --------------------- | ----------------------------------------------------------------------------------------- |
| Personal schedule | A person's planned tasks, bookings including bookings without a machine, and independent location bookings |
| Machine schedule | A machine's bookings and downtime, and the slots the proposed plan gives it, shown as proposed |
| Location schedule | Independent bookings and the step intervals that bookings reserve in a bookable location |
| Test request schedule | The tasks, bookings and due dates of the samples of one test request                     |
| Outsourcing schedule  | Sample tests sent to subcontractors, with the date sent and the date results are expected |

- **Built on Odoo Calendar.** A planned task and a booking each have an Odoo calendar event (`calendar.event`) with the person who does the work as attendee, so the personal schedule is the person's Odoo calendar, next to their other events. Task and event stay in step both ways: planning or moving the task moves the event, and moving or deleting the event in the calendar replans or unplans the task; a booking's event can only move where its tester and every required resource are available. Working hours come from the person's working time (`resource.calendar`) and holidays from the HR calendar; approved leave comes from Odoo Time Off. A booking without a machine still has a personal event and any required location reservations.
- **Proposed slots.** A slot of the proposed plan reserves nothing and has no calendar event. It becomes a booking, with its event and reservations, once the plan reserves it for its tester or the head approves a slot the tester picked.
- **Shared machine intervals.** Bookings of the same testing method on one machine may share exactly the same interval, within the capacity of that machine and method, counted in samples. Each keeps its own event; the machine schedule shows them as one interval with the places they take. Nothing joins a machine once its interval has started.
- **Booking a location.** Anyone who works for the company can book a bookable [location](laboratory_module/features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45) for a time: the booking is an Odoo calendar event that names the location, with its organiser and attendees, so it shows on their calendars and on the location's schedule. Bookings of one location do not overlap or fall within its unavailable intervals; a location that is not bookable, or is archived, cannot be booked. Newly recorded unavailability replans affected not-started bookings and notifies their responsible people. The organiser moves or cancels an independent booking; an administrator can cancel an independent booking. Booking a location shows the free times of the locations under a chosen location, such as the rooms of a floor.
- **Booking reservations.** A location reservation of a booking cannot be moved or cancelled on its own, including from the calendar; it changes only through its booking, with the permissions that move bookings. Moving a not-started booking, by hand or through an approved plan revision, checks its tester, its machine when the way needs one and every required location before changing anything, then updates its event and all its reservations together; failure leaves every reservation unchanged. Cancelling a not-started booking removes its personal event and reservations and returns its sample test to the queue without cancelling it. Notify the responsible people and update reminders. Ordinary move or cancel actions are refused once the booking starts; disruptions and cancelling a sample test whose booking has started follow [Scheduling](../specs/scheduling.md).
- A reminder is sent before a planned task, a booking or a location booking starts, 15 minutes by default, configurable by an administrator. Use its calendar event and notify the task assignee or location organiser and attendees, without a second Odoo alarm. Moving a booking cancels its unsent old reminder and schedules a reminder for the new time. If the new time is already inside the reminder window, notify immediately. Deduplicate each schedule update; never retract a reminder already delivered.
- A reminder is shown in the application as a pop-up, sent by email through Brevo and pushed to the person's phones on Medilab Mobile, on each channel the person keeps on (Channel choices).
- **Event settings.** The administrator can turn an event off, so no notification of it is created, and edit its templates. Mandatory events cannot be turned off. Turning an event off does not stop the tasks the event creates.
- **Recipients.** For each event, the administrator chooses who is notified: the holders of one or more roles, the people of one or more departments, or both, on top of the person the event concerns directly, such as the assignee of a task.
- **Notifications.** Every notification belongs to an event, such as a booking reminder, and has a key, so the same notification is never created twice. It is delivered once on each channel the person keeps on for that event. Mandatory events, such as a password reset or a payment receipt, cannot be turned off.
- **Own actions.** Nobody is notified of their own action, such as claiming a task. Task notifications are for events that need attention, such as a task assigned to the person by someone else, a task waiting in a queue they can claim from or a task coming due; a person has at most one open notice per task and event type.
- **Mandatory notices to customers.** A notice of a mandatory event always stays in the customer portal, whatever happens to its email. It tracks three states: shown in the portal; its email, queued, sent, delivered, failed temporarily or bounced; and seen, from the first time the customer opens it in the portal. Whether the business it is about is done, such as an invoice paid or a report downloaded, stays the state of that document. Every delivery attempt and bounce is recorded in the audit trail. A notice is shown only to the contact it was sent to, in that contact's own portal; another contact or user of the same business does not see it. Seen belongs to each recipient, not to the business, and opening a notice again does not change when it was first seen. A contact without a portal account has nobody who can open the notice in the portal, and the failure to reach it is recorded in the audit trail.
- **Undelivered email.** An email that failed temporarily is sent again up to a number of times at an interval an administrator sets, 3 times 1 hour apart by default; when the last attempt fails, it is handled as a permanent bounce. A permanent bounce flags the address, and no automatic email goes to it until Sales corrects it. The salesperson of the order the notice is about, or otherwise the Sales queue, gets a task to contact the customer, done when the customer sees the notice or the salesperson records how they reached the customer. A corrected address receives a confirmation link; emails to it resume once the customer opens the link, and until then the customer gets notices in the portal only.
- **Built on Odoo Discuss.** A notification is an Odoo message (`mail.message`) on the document it is about, and an event is a message subtype (`mail.message.subtype`). In the application it is an Odoo inbox notification, sent as Odoo sends any inbox message: through the bus it joins the open inbox, raises its counter without a reload and pops up, and a browser the person allowed notifications in also gets Odoo's web push. A browser that cannot subscribe to web push, such as one without a push service, still gets inbox notifications and shows no error. By e-mail it goes through Odoo's mail queue, which retries it. When the e-mail of a notice that is also in the person's inbox fails, the notice stays delivered in the inbox and the failure is kept in the audit trail. On Medilab Mobile it is a push through Firebase Cloud Messaging, which the push job sends at once and retries.
- **Channel choices.** A person's choice of channels extends Odoo's own notification preference on their user: Odoo's choice, in the application or by e-mail, is their default for every event, and their preferences add a choice per event and supported channel. The laboratory's people receive notifications in the application unless they choose e-mail in their preferences, which they open from **Notification Preferences** in their user menu. Customers and subcontractors, who use the portal instead of the application, receive every event by e-mail and in the portal unless they turn a channel off for an event in their preferences, which list the events that reach them; a mandatory event cannot be turned off. A notice e-mailed to one of the laboratory's people counts as read in their inbox, as Odoo's own e-mails do. A push to Medilab Mobile is on for every event once the person has a signed-in phone, until they turn it off for the event; a mandatory event's push cannot be turned off.
- **Application bell.** The top bar of the application carries a bell beside the chat icon, with a badge counting the person's unread notices, hidden when there is none; chats stay in the chat icon. Opening it lists the 8 newest notices, each with its event and title in the reader's language, the number of the document it is about, its date and a mark when unread, then **Mark all as read** and **See all**, which opens the notifications of Discuss. Choosing a notice marks it read and opens its document. The count changes without a reload as notices arrive or are read. Notices are read only through the bell: the chat menu lists chats alone and its count leaves notices out.
- **Activities menu.** The activities menu of the top bar lists the person's open tasks as one group beside Odoo's own activities, counting the tasks late before today and due today, with those due later; choosing the group opens their tasks. Waiting work stays a task: the menu only shows it.
- **Portal bell.** Every page of a signed-in customer or subcontractor carries a bell in the portal header, with a badge counting their portal notices not yet read, hidden when there is none; a notice is read once the person has opened it or marked it read. It counts and lists only the notices sent to the person's own contact. Opening it lists the 8 newest, each with its title in the reader's language, the number of the document it is about, such as the order number, its date and a mark when unread, then **Mark all as read** and **See all**, which opens the list of every notice. Choosing a notice records it as seen and read and opens the portal page of the document it is about, such as the order, the invoice, the test reports or the dispatch; a notice whose document has no portal page opens the notice itself. A notice's own page links to its document's portal page. **Mark all as read** marks every notice read without recording it as seen, since seen is the first time the person opens it. The count is drawn when a page loads. Notices already more than 30 days old when the bell is installed start read. The bell shows notices only; activities are not shown. Visitors and the laboratory's people have no portal bell. The bell and the list of notices come with the Laboratory module, so a subcontractor has them without E-commerce, which adds the customer's preferences and events.
- **Email layout.** Every email the laboratory sends has one layout: a band in the theme's primary colour with the company's logo, or the MediLab mark when the company has none, and its name; the document above a title that names the event; the text; and a footer with the company's address and contacts. Its subject is the event, a dash and the document, such as "Quotation sent – 0037 26/BG-VTT". It comes from the company, by name, at the company's address.
- **Emails to customers.** An email to a customer greets them by name, sums up the document in a short table, such as an order's number, total and payment deadline, and is signed by the person in charge of the document, such as the order's salesperson, whom a reply reaches. Its button opens the document's page in the customer portal; the email of a quotation, a balance payment request or an invoice says Pay and opens the page where the customer pays. A customer without a portal account, or a document without a page there, gets no button and is told whom to contact instead. A customer's email has no unsubscribe link: its notices are mandatory.
- **Emails to staff.** An email to one of the laboratory's people holds the notification's text and a button that opens the document in the application; its footer says it follows their notification settings and links to them.
- **Language and dates.** Each recipient reads the email in their own language, with dates and times in their time zone and without seconds.
- **Calendar invitations.** A planned task, a machine booking and a location booking send no Odoo invitation or change email, since their notifications and reminders tell the people concerned. A meeting people make sends Odoo's invitation in the laboratory's email layout.

Acceptance criteria:

- A booking appears on its tester's personal schedule and on each required resource schedule; a booking without a machine needs no machine reservation.
- A slot of the proposed plan has no calendar event and reserves nothing until it is reserved for its tester.
- Two bookings share a machine interval only when they use the same testing method, have exactly that interval and the capacity has room; a booking cannot join an interval that has started.
- A location booking appears on the calendars of its organiser and attendees and on the location's schedule.
- Booking a location for a time that overlaps another of its bookings is refused with a message naming the existing booking.
- A location that is not bookable cannot be chosen for a booking.
- A reminder arrives 15 minutes before a booking starts, once on each selected channel.
- Moving a booking cancels only unsent old reminders, schedules the new one and sends immediately if already inside the reminder window. Reprocessing the same update creates no duplicate.
- A booking cannot be approved or moved into an unavailable interval of any required location.
- Moving a booking to a slot with a busy tester, machine or required location is refused without changing any reservation.
- A booking's location reservation cannot be dragged or deleted on its own; a permitted move of the booking updates its event and every reservation together.
- Cancelling a not-started booking releases all its reservations and returns its sample test to the queue without cancelling it; ordinary move and cancel actions on a started booking are refused.
- An event the administrator turned off notifies nobody; turning it on again notifies the next occurrence.
- Claiming a task sends no notification to the person who claimed it.
- A mandatory notice whose email bounced is still shown in the customer portal, and its email state shows the bounce.
- A notice in a person's inbox whose email failed shows no delivery failure in the chatter.
- An email that failed temporarily is sent again at most the set number of times, then handled as a permanent bounce.
- No automatic email goes to a bounced address until Sales corrects it and the customer opens the confirmation link.
- A permanent bounce gives the order's salesperson a task to contact the customer.
- The email of a sent quotation to a customer with a portal account says Pay and opens the order's page in the portal; without a portal account it has no button and names the salesperson to contact.
- Two recipients of the same notification each read its email in their own language and time zone, without seconds.
- A location booking with attendees sends them no calendar invitation email; a meeting without a location does, in the laboratory's email layout.
- A customer or subcontractor who has changed no preference receives a non-mandatory event both by e-mail and in the portal.
- The application bell counts and lists only the person's own notices, never their chat messages, and its count changes when a notice arrives without a reload.
- Choosing a notice in the application bell marks it read and opens its document; the chat menu shows no notifications and its count leaves them out.
- The activities menu counts a person's open tasks late before today and due today, and opens their tasks.
- The portal bell counts only the signed-in person's own unread notices; opening another contact's or another customer's notice is refused as not found.
- Choosing a notice in the bell opens its document's portal page, records when it was first seen once, and lowers the count.
- **Mark all as read** empties the badge and the Unread filter, clears unread marks in both the bell and the full list, and records no first-seen time.
- A visitor and the laboratory's people see no portal bell.

#### SH-12 Conversations

People of the laboratory write to each other in conversations, and about a document in its chatter, on the web and on [Medilab Mobile](laboratory_module/applications/medilab-mobile.md).

- **Built on Odoo Discuss.** A conversation is an Odoo Discuss channel (`discuss.channel`): a direct conversation between two people, or a group conversation with a name and members. Its messages are Odoo messages (`mail.message`), with their files and photos as attachments. On the web, conversations are in Odoo's Discuss app.
- **Internal.** Only people with an internal user take part in conversations. Customers and subcontractors never join one; a customer writes to sales through a support request.
- **Chatter.** Messages about a document, such as a task or a test request, are posted in its chatter, where everyone who can read the document reads them.
- **Mentions.** A message that mentions a person with @ notifies them on each channel they keep on (SH-11).
- **Pushes.** A new message in a conversation is pushed to the Medilab Mobile devices of its members, except its author and the members who muted the conversation.

Acceptance criteria:

- A message sent in a conversation on the web appears on the phones of its members, and a message sent from a phone appears on the web.
- A customer or a subcontractor cannot be added to a conversation.
- Mentioning a person in a test request's chatter notifies them on each channel they keep on.
- A message in a group conversation is pushed to every member except its author and those who muted it.
- A record discussion does not grant access to records the participant cannot read.

#### SH-13 Overview

The Reports app opens on the overview: first the work that is due, then each kind of document by status.

- **Sections.** Each installed module adds the sections of its documents.

| Section       | Module     | Total                              | Status bar                                                                                                                      | Beside the total                           | Deadline                                               |
| ------------- | ---------- | ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------ |
| Test requests | Laboratory | Every request that is not a draft  | Confirmed, sample received, testing, awaiting approval, completed, reported, sent to customer, cancelled                        | None                                       | Expected return date of requests not yet completed     |
| Samples       | Laboratory | Every sample                       | Expected, received, on hold, rejected, testing, awaiting approval, completed, reported, retained, disposed, returned, cancelled | None                                       | None                                                   |
| Sample tests  | Laboratory | Every sample test                  | Waiting, assigned, testing, outsourced, result entered, approved, cancelled                                                     | Rejected results                           | Due date of sample tests not approved or cancelled     |
| Handovers     | Laboratory | None                               | Samples expected, sample handovers on their way to a department, those a department received                                    | None                                       | None                                                   |
| Orders        | E-commerce | Every confirmed or completed order | Confirmed, completed                                                                                                            | None                                       | Expected return date of confirmed orders               |
| Invoices      | E-commerce | Every customer invoice             | Draft, not paid, partially paid, in payment, paid, reversed, blocked, cancelled                                                 | Posted invoices with an amount left to pay | Due date of posted invoices with an amount left to pay |

- **Work due first.** Three figures open the overview: what is overdue, due today and due in the next three days, by the person's own day, each totalled across the sections with a deadline and split into the count of each section. The counts are made when the overview opens, so they are right after midnight without anything being recalculated.
- **Status bar.** Each section shows its total and its records by status as one bar, each status a segment as long as its count, in the order the document moves through them. Below the bar each status is named with its count. A count that is not a status, such as rejected results, sits beside the total. Colours follow the meaning of the status: waiting is yellow, in progress blue, done green, cancelled, rejected or blocked red, draft or reversed grey.
- **Opening a count.** Every count opens the list of that document with the same records, in the document's own list: a total, a segment of the bar or its name below it, and each section's part of a deadline.
- **Access.** Every internal user opens the overview. A section shows to the people who can read its document and open its list, and counts only the records they can read, such as those of their department. A person who can read none of them sees that there is nothing to show.
- **Whole history.** Counts cover every record, with no period. A status with no record still shows its name and zero below the bar.
- **Refreshing.** The counts are read when the overview opens and when the person refreshes it.

Acceptance criteria:

- A person sees only the sections of the documents they can read, and each count equals the number of records in the list it opens.
- A head of department who reads only the sample tests of their department sees only those counted.
- A sample test whose due date passed yesterday counts as overdue today without any change to it.
- A sample test that is approved or cancelled counts under no deadline.
- Without the E-commerce module, the overview has no order or invoice section.

#### SH-14 Own work details

A person reads where they work and which roles they hold in their own preferences, beside their contact details under their name.

- **What it shows.** The person's department, their team, and the roles they hold as tags. A role held until a date is shown like any other role, without its date. Permissions given to the person directly are not shown.
- **Read only.** None of it can be changed there; an administrator changes it on the person.
- **Own details only.** A person reads their own roles this way without being able to read the roles of anyone else.
- **Empty values.** The team is hidden when the person belongs to no team.
- **Users without a person.** An internal user no person signs in as sees no work details.
- **Web only.** Medilab Mobile does not show these details.

Acceptance criteria:

- A person with two roles sees both as tags, with their department, in their preferences.
- A person without a team sees no team.
- A user without a person sees no work details.
- A person who cannot read roles still sees their own.

#### SH-15 Report trends

A report whose measures change over time opens on its trends: one small line chart per measure, by month, so the measures are read together although their units differ.

- **Cards.** Each measure is a card with its name, its value in the latest month, the change from the month before and a line chart of its months with its own scale. Hovering a month shows its value. The cards fill a grid of up to three columns on a wide window and one on a phone.
- **Better or worse.** The change is green when the measure moved the way its report calls better, such as fewer overdue tests, red when it moved the other way, and grey when it did not change or its report calls neither way better. An arrow and the sign of the change say the same.
- **Period.** Without a filter on any of the records' dates, the trends show the last six months, the current one included, or the months of the period the report was opened for, such as the testing statistics of a chosen period. A filter on the report's date shows its months instead, and a filter on another date shows the months that have records, up to the current one unless later months have records. Grouping by that date by day, week, quarter or year shows those periods instead of months.
- **Filters and groupings.** The trends count only the records the search's filters keep. Grouping by anything else draws one line per group in each card, and the card's value and change stay those of all the groups together.
- **Empty months.** A month without records counts zero, and an average without records, such as the days to pay, leaves the month empty.
- **Details.** Clicking a card opens the report's graph of that measure by the same periods, filters and groupings. The pivot table, the graph and the list stay in the view switcher.

Acceptance criteria:

- A filter on one customer changes every card to that customer's figures.
- A fall in overdue tests shows green and a fall in completed tests shows red.
- Grouping by department draws one line per department in every card.

#### SH-16 Assistant

A person of the laboratory asks an assistant, in their own words, about their work and has it act for them in MediLab. The assistant is optional: it comes with the Assistant module (`sol_assistant`) which is built on top of the other modules, and reaches MediLab only through the operations that module declares. [Assistant](../specs/assistant.md) specifies the design.

| Item | Rule |
| --- | --- |
| Who | Every person of the laboratory with an internal user uses the assistant, in any mode, on the web and on [Medilab Mobile](laboratory_module/applications/medilab-mobile.md). Customers and subcontractors do not. |
| Conversations | The assistant is a panel beside every screen of the application. A person has as many conversations as they start, each about its own matter, and their history lists them, newest first, to open, continue, rename or delete. A conversation keeps its messages, so a question builds on the ones before it. Only its owner reads it. Conversations are removed after their retention period, 90 days by default. |
| This page | A conversation knows the record the person has open: opening the assistant on an order, a sample test or any other document it can read attaches that document to the next message, shown as a tag above the message box, so "read this order" or "what is late here" needs no code. Moving to another record changes the tag, and the person can remove it. On a list, the records the person selected are attached, at most 20. |
| Tagging records | The person tags a record in a message by typing `@` and a code, a number or a name, and choosing it from the records they may read: a test request, a sample by its lab code, a sample test, a task, a machine, an order by its number and any other document the assistant can read. A full code finds its record first. A message can carry several tags, and a tag in the conversation opens its record. A tagged or attached record is read as the person reads it, when the message is sent. |
| Tagging people | The same `@` tags a person of the laboratory by name, from the people the person may read or may assign work to, so "assign this to @Lan" names the assignee. A person's tag gives the assistant their name, department, team and roles, never their contact details, login or signature. Tagging a person notifies nobody. |
| Acting as the person | The assistant reads and acts as the signed-in person, with their permissions, departments and teams, and never with more. What a person may not read, the assistant does not read for them; what the system refuses them, it refuses the assistant. |
| MediLab only | The assistant reaches MediLab's own features through the operations declared for it. It has no access to records or methods beyond those operations, and standard Odoo features that MediLab does not extend are outside it. |
| Modes | The person chooses how far the assistant goes: **Read only**, in which it reads, explains and plans and changes nothing; **Ask first**, in which it shows each change and makes it once the person confirms; **Act**, in which it makes the changes the person may make without asking. |
| Confirming | A change the person confirms is made exactly as it was shown. A change that differs is shown and confirmed again. |
| Always confirmed | In every mode the person confirms a change that affects someone else: a change to a task, a booking or other work another person holds, and a decision that moves other people's work or other customers' dates, which are approving a booking, the moves of a plan revision, a push-back and a priority review. The assistant also asks, in every mode, when the request does not say plainly which record or which value it means. |
| Showing a change | A change to confirm is shown as what it changes, not as text alone: the fields before and after, and for a booking or the moves of a plan revision the schedule before and after. The person chooses **Do it** or **Wait**; a change left waiting stays in the conversation to do later, and is checked again when it is done. |
| Signing | The assistant never signs. For a step that is a signature (SH-04), which are signing, approving a document with an approval chain and sending one for approval, it prepares the document and opens its signing dialog, where the person signs with their signing confirmation. This holds in every mode, also while the person's confirmation window is open. Rejecting and withdrawing a signature stay with the person on the document. |
| Tasks | The assistant lists the person's tasks and queues, creates, assigns, claims, starts and finishes tasks under the rules of SH-10, and says what is overdue, due today and coming. |
| Today | The assistant suggests what the person does today from their tasks, bookings, due dates and what waits for their approval, and says why for each suggestion. |
| Laboratory work | For the people who plan testing, the assistant reads machine status, the laboratory's workload and the plan, and has the scheduler check a due date, an order or a priority request. Every slot, capacity, date and impact it gives comes from the [scheduler](../specs/scheduling.md); the assistant works none out itself. |
| Onboarding | Where the [Onboarding module](onboarding_module/overview.md) is installed, the assistant reads its collection runs and staged records for the people who may read them, and says what waits for review and why a record was suggested or matched. Accepting, rejecting and starting a run stay on the screen. Onboarding asks the assistant's model for the [parameters it suggests](onboarding_module/features/admin.md#4-completing-and-accepting-scope-lines-us-ad41), and that use counts on the laboratory's daily limit. |
| Facts and advice | An answer tells what MediLab records from what the assistant suggests or expects, and names the records a statement comes from. |
| Mistakes | The assistant says when a request conflicts with what MediLab records or with a rule, and asks when a request is unclear or misses what an action needs. |
| Results | The assistant reports an action done only after reading its result back, and reports a refusal or a failure as it is. An action is never made twice for one request. |
| Record | Every action the assistant takes is in the audit trail (SH-05) under the person, marked as taken through the assistant, with the documents it changed and its result. |
| Assistant log | Every change the assistant proposed or made is listed in the assistant log with its person, conversation, time, what it would change, whether it was confirmed, left waiting, done, refused or failed, and its result. A person reads their own; whoever may read the audit trail reads everyone's, without the conversations' messages. |
| Limits | An administrator sets how much each person may use the assistant in a day, with another limit for a chosen person, and how much the whole laboratory may use in a day. Past a limit the assistant says so and answers again the next day. |
| Daily summary | A summary of what needs the person's attention is sent each working day as a notification (SH-11), at the start of their working day. It is on for heads of department and the Lab Head and off for everyone else, and each person turns it on or off in their notification preferences. |
| New features | A new operation is opened to the assistant by declaring it in the Assistant module; the conversation, the modes and the safeguards apply to it without change. |

Acceptance criteria:

- A tester who asks for another department's sample tests gets none, as in the lists.
- In **Read only**, asking the assistant to assign a task changes nothing, and the assistant says which mode it needs.
- In **Ask first**, a task is assigned only after the person confirms the change shown; changing the assignee shows a new change to confirm.
- In **Act**, the assistant claims a task without asking, and asks before approving the moves of a plan revision and before reassigning a task another person holds.
- The moves of a plan revision to confirm show the schedule before and after, with **Do it** and **Wait**; a change left waiting is still in the conversation the next day.
- A change left waiting whose record changed meanwhile is shown again before it is made.
- Opening the assistant on an order and asking "summarise this" answers about that order, and the message shows the order as a tag.
- Removing the tag and asking the same question makes the assistant ask which record is meant.
- Typing `@` and a sample's code offers only samples the person may read; a record they may not read is never offered and, sent anyway, is answered as not found.
- Typing `@` and a sample's full lab code lists that sample first.
- "Assign this task to @" and a name offers the people the task can be assigned to, and the change to confirm names the chosen person.
- A tagged person receives no notification from the tag.
- A person starts a second conversation, and the first stays in their history with its messages.
- A person cannot open another person's conversation, an administrator included.
- A person past their daily limit is told so at once, with when their count starts again, and nothing more is sent to the model until then. They can ask an administrator for more, with a reason, once a day; the administrator starts their count of the day again, sets their own limit, or declines with a reason, and the person is notified. A turn that crosses the limit while it runs ends after its current step, keeping what it did.
- A head of department receives the daily summary without turning it on; a tester receives it only after turning it on.
- Asking the assistant to sign a report opens the report's signing dialog in every mode and signs nothing until the person signs there, also within the person's signing confirmation window.
- An action taken through the assistant has an audit entry under the person that names the assistant as its source.
- Sending the same confirmation twice makes the change once.
- An action the system refuses is reported as refused, with the system's message.
- An answer about whether a priority order fits gives the impact and the earliest date of the scheduler's check, to a person who may read them.
- Sales asking the assistant about an order's feasibility reads the two answers and the reason group, never a machine, a tester or a time of day.
- Without the Assistant module, no screen shows the assistant.

## II. External systems integration

All integrations are optional and enabled in the settings. Credentials come from configuration files (SH-03), never from the database. Every call is logged in the audit trail (SH-05), and a provider outage never loses a business action: it is queued and retried (SH-09).

### 1. Brevo (email)

The system sends all e-mail through Brevo's SMTP relay, set in production's environment, so every e-mail, from notifications to quotations, goes through Odoo's mail queue. Without it, and in every other environment, e-mail goes to Mailpit; see [Brevo](../specs/brevo.md).

- Used for: notifications, alerts, quotations and invoices with attachments, reminders and reports.
- E-mail leaves from an address on the domain Brevo authenticates and keeps the name of its author, and a reply reaches the responsible person. Administrators configure the templates. Templates are Odoo e-mail templates (`mail.template`), translatable (SH-08), and use the customer's contact (Sales documents) and notification preferences.
- Delivery status (sent, delivered, opened, bounced, failed) is recorded against the message from Brevo's webhooks, on Odoo's notification of each recipient, so staff can see whether a customer received a quotation.
- The webhook is accepted only when `Authorization: Bearer` matches `BREVO_WEBHOOK_TOKEN`. Brevo's create-webhook call can set that bearer token. A missing or wrong token is rejected before any event is stored. The event is matched by the `X-Mailin-custom` header `notification:<id>` or by the message id together with the recipient address. A later weaker event does not replace a bounce or a failure. A hard bounce flags `email_bounced` only on the partner of that notification whose address is the event address.
- A permanent bounce or an invalid address flags the customer's contact, so no automatic email goes to it until Sales corrects the address and the customer confirms it (SH-11).
- If Brevo is unavailable the message stays queued and is retried; the business action that triggered it is not rolled back.

### 2. PayOS (payments)

The system takes online payments through PayOS, added as a payment provider of Odoo's payment framework (`payment.provider`). Each payment is an Odoo payment transaction, and a confirmed one posts an Odoo payment and the invoice for its amount. The PayOS keys come from the environment, not from the provider record.

- Used for advance and balance payment requests and for the final invoices of customers on credit. The customer pays from the portal, which the Pay button of the payment request's e-mail opens.
- Payment methods are whatever PayOS offers (for example bank transfer by QR code); administrators enable or disable them in the settings, and the portal shows only those enabled.
- A payment is confirmed only by the provider's signed notification, never by the customer's browser returning to the website. The signature is verified, and a repeated notification creates no second payment.
- A confirmed payment is recorded against the invoice and updates its payment status automatically; partial payments are supported.
- The status of each payment (created, pending, paid, failed, cancelled, expired) is stored and shown to the accountant.
- If notifications are missed, a scheduled job (SH-09) asks the provider for the status of pending payments.
- Refunds are outside this integration.

### 3. VNPT SmartCA (digital signature)

The system digitally signs printed documents through VNPT SmartCA's remote signing (SH-04). Approval in the system already decided the signing; the only step outside it is the certificate holder's confirmation in the VNPT SmartCA app, when the subscription asks for one.

- The laboratory holds its certificate at VNPT SmartCA, on a subscriber reached through the laboratory's integration account. A SmartCA TH subscription signs automatically with the subscriber's password and authenticator key; any other subscription waits for the certificate holder to confirm each signature in the VNPT SmartCA app, which shows the document's number and, for a test report, its customer. The credentials come from the configuration file.
- Administrators turn digital signing on in the settings and see the laboratory's certificate with its expiry, read from the provider. An expired or revoked certificate stops digital signing. Administrators are alerted a number of days before the certificate expires, a system parameter (SH-03) of 30 days by default, and again when it expires or is revoked.
- When a fully signed document is printed or exported, the system has the provider sign the PDF with the laboratory's certificate; the signed file is stored with the document and the signature details.
- Verification of a signed PDF checks its digital signature against the laboratory's certificate as the provider last reported it, that the file is the one the system stored, and the approval records of the document, and shows the result to anyone who uploads the file.
- If the provider is unavailable, the document is not issued as signed; the user is told and can retry, and the request is retried automatically (SH-09). A signing the certificate holder refused in the app is not retried automatically: the user and the administrator are told, and it is asked for again only when a person retries it. No document is shown as digitally signed unless the provider confirmed it.

### 4. Firebase Cloud Messaging (mobile push)

Pushes reach the phones staff sign in on with Medilab Mobile. [Medilab Mobile](../specs/medilab-mobile.md#pushes) specifies the push and its payload.

- When a person signs in on the app, the app registers the phone's token on the phone's device; signing out or revoking the phone turns the token off. Odoo's own push devices serve web browsers only, so mobile devices are MediLab's own records.
- A push names the event and the document's code, never the customer or the customer's name for a sample.
- A push sent to a token Firebase reports as permanently invalid (`UNREGISTERED`, `SENDER_ID_MISMATCH`, or `INVALID_ARGUMENT` about the token) turns that token off. A timeout or a temporary error leaves the token on and the delivery is retried.
- The access token is an OAuth token from Google Application Default Credentials or a service-account JSON in the environment, refreshed by `google-auth`. The credential value is not stored on a record and is not written to the log.
- The push job shares one cron worker with every other job, so it never holds it long. A run of the job looks for the credentials once, not for each push: off Google Cloud, looking for Application Default Credentials takes seconds. Without credentials, every push waits 5 minutes. Refreshing the token waits as long as a push, 30 seconds, and a refresh that fails is a temporary error. A pass of the job's cron stops taking pushes after 5 minutes and leaves the rest to the next pass.
- The Firebase credentials are configuration, not data (SH-03). SMTP and FCM do not provide exactly-once delivery. The records and the jobs are created once; a retry sends again only while the earlier attempt did not succeed.

### 5. Trusted sources (master data)

The Onboarding module reads public pages of trusted sources that the developers ship with it, such as the organisation search of the Bureau of Accreditation, and stages what it finds as master data to review.

- Used for: filling the Laboratory master data of a new installation from the laboratory's accreditation scope and the sectors it tests in.
- Sources are public: no credentials are kept. Each source is read only from its own host, at its own pace and following its `robots.txt`. Administrators do not see or change the sources.
- Collections run as scheduled jobs (SH-09); a page that fails is retried, and what was staged is kept.
- Nothing becomes master data until an administrator accepts it. [Onboarding crawler](../specs/onboarding-crawler.md) specifies the design.

### 6. Amazon Bedrock (assistant)

The assistant (SH-16) reads and writes language through a Claude model on Amazon Bedrock.

- Used for: understanding a person's message, choosing the operations to run and wording the answer. The model decides nothing MediLab enforces: permissions, rules and confirmations are checked by MediLab.
- The AWS credentials come from the environment and never reach the browser, the database, a log or a message.
- What is sent is the conversation and the answers of the operations the person's message needed, as the person reads them and never more than the person may read. Requests may be processed in any region the model's provider serves.
- If Bedrock is unavailable the assistant says so and nothing is changed; the rest of MediLab is unaffected.

## III. Related documents

- [Overview](index.md)
- [E-commerce module](ecommerce_module/overview.md)
- [Inventory module](inventory_module/overview.md)
- [Laboratory module](laboratory_module/overview.md)
- [Onboarding module](onboarding_module/overview.md)
