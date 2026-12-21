# Medilab Mobile

Stories: SH-10, SH-11, SH-12, US-T30, US-T31, US-HD06, US-HD07, US-HD17, US-LH01, US-LH02, US-LH03, US-S23, US-SD04, US-SD05, US-SD12, US-SD13, US-SD14, US-SD16, US-SD17, US-SD18, US-SD19, US-SD20

## Goal

[Medilab Mobile](../functional/laboratory_module/applications/medilab-mobile.md) is a client of MediLab like the web: it shows and does only what the person may see and do there. A phone signs in once with the person's login and gets its own device key, the same key a computer running Medilab Sync gets, and calls MediLab's own routes under `/medilab/api/v1`. Every route calls the model method the web calls, with the person's rights, so permissions, record rules and lifecycle checks stay on the server. The phone receives pushes through Firebase Cloud Messaging on a token linked to its device, so signing out or revoking the phone stops them. Updates are mandatory and signed: Odoo answers from a release catalog the release pipeline publishes, as it does for [Sync updates](sync-updates.md), and never holds a signing key.

## Design

### The API

The phone's routes are routes of the [laboratory files API](laboratory-files.md#laboratory-files-api): declared with `laboratory_api_route()`, described in `sol_laboratory/api/openapi.yaml`, answered and refused in its format and tested through `LaboratoryApiCase`. The OpenAPI document gets a tag per feature below.

- **The module that owns a route declares it.** `sol_laboratory` declares the device, push, task, sample, result, handover, notification and conversation routes; `sol_commerce` the support request routes; `sol_inventory` the container routes. The OpenAPI document names the module of every operation another module declares in `x-medilab-module`. A route of a module that is not installed does not exist and answers `not_found`. The app learns what is installed from `GET /modules`.
- **No laboratory files permission.** The phone's routes are declared with `permission=False`: the models check what the person may do, as on the web. The laboratory files routes keep their check, so a phone reaches folders only as a computer of a person with that permission would.
- **The person's rights.** An endpoint reads and acts as the user of the key, never with full rights; only the model method itself elevates where the web's call does too, such as `receive_by_label()` recording a receipt. A record the person may not read answers `not_found`, so the answer does not tell that it exists.
- **Language.** The app sends its language, `vi` or `en`, in `Accept-Language`. The route serves the request in that language when the language is installed in MediLab, so messages and translated names match the app; otherwise it answers in the person's language.
- **Model refusals.** A `UserError` or `ValidationError` raised by the model method a route calls answers `action_refused` with Odoo's message, which the app shows as it is; on the laboratory files routes it stays `invalid_request`. Refusals the app acts on have their own codes. Every code below is added to `ERROR_STATUSES` and to the OpenAPI document's error codes.
- **Creating once.** A route that creates something takes `Idempotency-Key` with the meaning the [laboratory files API](laboratory-files.md#laboratory-files-api) gives it: a task, a result, a photo, a message, a chatter note, a conversation and a support answer. A request the app sends again after a lost answer creates nothing more and answers what the first one created.
- **Files in a request.** A photo, a signature or a file is sent in the JSON body as base64 with its name and type: at most 10 MiB per file once decoded and 25 MiB per request. A larger one is refused with `too_large` before anything is stored. A file the person reads is downloaded from `GET /attachments/{attachment_id}`, which reads the attachment with their rights, so a tester never downloads a sample photo.
- **Calls without a connection** never reach MediLab; the app keeps an unsent photo or signature and sends it again with the same `Idempotency-Key`.

| Code | Status | Answers |
| ---- | ------ | ------- |
| `action_refused` | 409 | The model refused the action; the message says why |
| `already_claimed` | 409 | Claiming a task someone else claimed first |
| `already_taken` | 409 | Taking a support request someone else took first |
| `result_warning` | 409 | Signing a result whose warnings the person did not acknowledge |
| `confirmation_required` | 428 | Signing while the phone's signing confirmation window is closed |
| `invalid_code` | 422 | An authenticator code that is wrong or expired |
| `too_many_codes` | 429 | Codes refused for a while after too many wrong ones |
| `too_large` | 413 | A file over its limit |
| `mandatory_event` | 422 | Turning off a push of a mandatory event |
| `update_unavailable` | 503 | The release catalog is absent, unreadable or invalid |

### Phones

A signed-in phone is a `medilab.laboratory.device`, the record a [computer](laboratory-files.md#computers) is, with the platform `android` or `ios`. Sign-in, keys, sign-out, revoking, the audit trail and the [limits on signing in](laboratory-files.md#limits-on-signing-in) are the computers' own; only these differ.

- **Signing in.** `POST /sign-in` takes the phone's installation id, which the app generates once and keeps in its secure storage, its name, such as the phone's model, and its platform. Odoo checks the login as for a computer, and a person with two-factor authentication signs in with an Odoo API key of scope `rpc` in place of the password, created in their Odoo preferences.
- **Who.** A phone signs in only for an internal user, which in MediLab is always a person of the laboratory. A portal user, which every customer and subcontractor is, is refused with `permission_denied`. The laboratory files permission is not needed.
- **The key.** The key is the device key of scope `sol_laboratory.device`, named `Medilab Mobile: <name>` among the person's API keys. The app keeps it in `expo-secure-store` and never keeps the password.
- **A refused key.** A revoked phone, a phone signed out elsewhere and an archived user are refused with `invalid_key` at the next call; the app removes the key and its token and returns to sign-in. A revoked phone is signed in again only as a new installation.
- **Administrators** see phones with the person's computers in the back office and revoke them there.

### Push tokens

The Firebase token is a `medilab.mobile.device` linked to its phone's device: one per phone, holding the phone's current token.

| Route | Does |
| ----- | ---- |
| `PUT /push-token` | Registers the token Firebase gave the app for the phone of the key, or replaces its old one, and turns it on |
| `DELETE /push-token` | Turns the phone's token off |

- A token already registered for another phone, such as after the app is reinstalled, moves to this phone; a token is never pushed to two phones.
- Signing out, revoking the phone and removing its key from anywhere turn its token off in the same transaction, so no push reaches a phone that is no longer signed in. Firebase rejecting the token for good turns it off too ([Firebase](../functional/shared.md#4-firebase-cloud-messaging-mobile-push)).
- Pushes go only to tokens that are on and whose phone is signed in.
- A token is registered only through `PUT /push-token`, by a signed-in phone; no session route registers one.

### The person and the modules

| Route | Does |
| ----- | ---- |
| `GET /me` | The person's name, login, department and roles, and what they may do: create, assign and reassign tasks, read handover records, scan sample labels, sign results, sign reports, sign change requests, take support requests |
| `GET /modules` | The installed MediLab modules, such as `sol_laboratory`, `sol_commerce` and `sol_inventory` |
| `GET /waiting` | How many documents wait for the person in each app: results, test reports, change requests, handover records and, with E-commerce installed, support requests |

What the person may do comes from the same permission checks the web's buttons use, so the app hides what the web hides. `GET /modules` reads the modules' installed state with full rights and answers only their technical names.

- `GET /waiting` counts as many documents as each app lists: the results, test reports and change requests of `awaiting=me`, the draft handover records listing samples that the person took and may edit, which offer `can_sign`, and the open support requests the person took or nobody took. An app the person may not use, by `GET /me`, counts 0. `sol_laboratory` gives the first four counts and `sol_commerce` adds `support_requests`. The app reads the counts with the unread marks, when it opens, comes back to the foreground or gets a push, and again with the person's day.

### Signature and signing confirmation

| Route | Does |
| ----- | ---- |
| `GET /me/signature` | Whether the person has a signature image and a signing authenticator, until when this phone's confirmation window is open, and the image itself |
| `PUT /me/signature` | Sets or replaces the person's signature image from a PNG or JPEG, at most 1 MiB, drawn in the app's signature box or picked from the phone |
| `POST /signing-confirmation` | Checks a code of the person's authenticator and opens this phone's confirmation window |

- The rules are those of [Signatures](signatures.md): setting the image needs an open window, and a person signs only with an image, a signing authenticator and an open window. The authenticator is set up on the web, which shows its QR code; the phone never receives its secret.
- Signing a result, a report or a change request, setting the image and the staff side of a handover record are refused with `confirmation_required` while this phone's window is closed. The app then asks for a code, sends it to `POST /signing-confirmation` and repeats the call. A wrong code answers `invalid_code`, and codes refused after 5 wrong ones answer `too_many_codes` until they are accepted again.
- The Lab Head signing a test report while digital signing is on is the exception of [Digital signing](digital-signing.md#signing-code-fallback): the sign route needs no open window and sends the report to VNPT SmartCA. When VNPT SmartCA fails and the window is closed, it answers `confirmation_required` with VNPT SmartCA's error in its message and records nothing; the app asks for a code and repeats the call as above, and the repeated call issues the report without a digital signature when VNPT SmartCA fails again.
- A person without an image or without a signing authenticator is refused with `action_refused` and the model's message. The Account tab offers to draw or pick their signature.

### Pushes

A push is created when a notification is delivered on the push channel ([SH-11](../functional/shared.md#sh-11-schedules-and-reminders)) or a conversation gets a message ([SH-12](../functional/shared.md#sh-12-conversations)). It is a `medilab.push.delivery`, sent by the push job, which retries it ([SH-09](../functional/shared.md#sh-09-scheduled-tasks)).

- **Payload.** A push has a title, a body and data. The data are `event`, the event's code or `message` for a conversation message; `model` and `id`, the document; and `code`, the document's code. The code is the record's own code, such as a sample's lab code; for a sample test or a result, its sample's lab code; for a task, its document's code; empty when the document has none.
- **Text.** The title is the event's name in the person's language and the body is the document's code. A push never carries the notification's message, the document's name or any other field, so it never names the customer or the customer's name for a sample, to a tester or anyone else. The app reads the rest after the tap, with the person's rights.
- **Conversation messages.** The title is the conversation's name and the body is the author's name; the message's text is not pushed. The data are `event: message`, `model: discuss.channel`, `id` and no code.
- **Mentions in a chatter.** A note or message that mentions a person on a document's chatter is pushed as the `message.mention` event: its name as the title, the document's code as the body, and the document in the data.
- **Tapping a push** opens `GET /documents/{model}/{record_id}`. A document the person can no longer see answers `not_found`, and the app says so instead of showing an empty screen.
- **On by default.** Once a person has a signed-in phone, every event they are notified of is also pushed unless they turned its push off. A mandatory event's push cannot be turned off, and a push of a mandatory event turned off before is sent all the same.
- **Firebase in the app.** The app registers its token, the phone's Firebase Installation ID, through `@react-native-firebase/messaging` (`register()` and `onRegistered()`, with Installation ID messaging turned on) at sign-in, at each start and whenever Firebase gives a new one. A build gets Firebase only from its `google-services.json` ([Running Medilab Mobile](../workflows/running-mobile-app.md)); without it the app registers no token.
- **Pushes at once.** A notification's pushes, and a new message in a conversation, trigger the push job at once instead of waiting for its next run, which only retries pushes that failed. Every push is sent with Android's high priority, so Firebase wakes a sleeping phone instead of holding the push until the phone wakes. A conversation message creates a push for each member's phones except its author's and the members who muted the conversation.

### Notifications and documents

| Route | Does |
| ----- | ---- |
| `GET /notifications?after=&limit=` | The person's notifications, unread first, then newest first, each with its event, title, date, document and whether it is read; `next_after` is the `after` of the next page |
| `POST /notifications/{message_id}/read` | Marks the notification read, as opening it in the web's inbox does |
| `GET /notification-preferences` | Every event with its name, whether it is mandatory and whether its push is on |
| `PUT /notification-preferences/{event_code}` | Turns the event's push on or off with `push` |
| `GET /documents/{model}/{record_id}` | The document's code, title and phone screen, and its address on the web |

- Notifications are the person's inbox notifications ([SH-11](../functional/shared.md#sh-11-schedules-and-reminders)): Odoo messages with an inbox notification for the person's contact. Reading one marks that notification read for the web as well. The title of a notification is its event's name, and the list never carries its text, as a push does not.
- The preferences list the events that notify people about documents the person may read: an event the administrator turned off, or one about a kind of document the person may not read, such as an invoice for a tester, is left out, and its push cannot be set.
- A push preference is a `medilab.notification.preference` of channel `push`, set with `set_own()`, so the web shows the same choice. Turning off a mandatory event's push is refused with `mandatory_event`.
- A document's screen is `task`, `sample`, `sample_test`, `test_result`, `test_request`, `test_report`, `change_request`, `handover_record`, `subcontract_dispatch`, `calendar_event`, `support_request`, `container` or `conversation`. Any other readable document, such as an order, an invoice or a payment, answers the screen `web` with its code, its title and its address on the web, which the app shows with "Open on the web". The title is the document's code when it has one, otherwise its display name.

### Tasks

| Route | Does |
| ----- | ---- |
| `GET /tasks/today` | The person's day, from `get_dashboard_data()`, each task with the actions `GET /tasks/{task_id}` gives |
| `GET /tasks?list=open\|finished\|queue&after=&limit=` | The person's open tasks, newest first; their finished tasks, latest done first; or the tasks waiting in the queues they can claim from, newest first |
| `GET /tasks/{task_id}` | The task, its document's code and screen, and the actions the person may take on it |
| `POST /tasks` | Creates a task by hand with a name, a note, an assignee and a deadline |
| `POST /tasks/{task_id}/claim`, `/start`, `/done` | `action_claim()`, `action_start()`, `action_done()` |
| `POST /tasks/{task_id}/samples-arrived` | `action_confirm_arrival()` with the storage place, on a started collection task |
| `POST /tasks/{task_id}/collection-failed` | `action_collection_failed()` with `reason`, on a collection task whose trip has no signed record |
| `POST /tasks/{task_id}/assign` | Assigns or reassigns the task to a person or a department, with a reason when it moves away; a testing task stays in the department of its way of testing |
| `GET /tasks/assignees?q=` | The people and departments the person may give a task to |

- The lists search the person's tasks with `is_mine` and `in_my_queue`, as the web's to-do list and queues do, so both show the same tasks. The open tasks and the queues are ordered by `create_date desc, id desc` and the finished tasks by `done_at desc, id desc`, so a page never repeats or skips a task. A page's `next_after` is how many tasks the pages before it gave.
- The actions of a task are the buttons the web's form shows the person: claim while it waits in their queue, start while it is theirs and assigned, unless it is the testing task of an outsourced test, mark done while it is theirs and not a collection task, `arrive` and `fail` on their collection task as below, and assign with the permission to edit it. The day gives each task the same actions, and the Tasks tab shows the first of them, so it never offers what the task's screen hides. `GET /me` says whether the person may create and assign tasks, from the same permissions, so the app shows the screens only with them.
- A task's document is the one it opens, as `opened_document()` gives it: a document whose model defines `_mobile_opened()` opens the record that method gives, so a department receipt task, whose document is a sample handover, opens the handover's sample on the `sample` screen, where the department records the receipt, and the task screen's title is the sample's lab code. Calendar events open their documents the same way. The carry task of a subcontract dispatch opens the dispatch on the `subcontract_dispatch` screen, and Sales' task to start a report's delivery and the posting task of sample delivery staff open their report on the `report_delivery` screen, which only these tasks give.
- A testing task gives its method's steps from `method_step_ids`: each step's minutes, instruction, note and location. A collection task gives its planned start and end, the samples it is for, which are its sample or its test request's samples as the person may read them, each with its status and whether staff recorded it at the site, their sampling locations as its place, and, once started, the handover record of the trip (`handover_record_id`): its draft, or once signed, the latest signed record of the trip, so the task keeps opening it.
- Claiming a task someone else claimed first is refused with `already_claimed`; a task outside the person's queues with `action_refused`.
- Assigning and reassigning run the `medilab.task.reassign` wizard's `action_confirm()` on the task, so its checks apply. Moving a task away from its person or department without a reason is refused with `action_refused`: the task refuses it, so the web refuses it the same way. A person outside the task's department takes the task to their department unless the request names one; naming a department and no person puts the task in that department's queue. A person without the permission to edit the task is refused with `permission_denied`.
- Creating a task by hand creates a task of the general type with the person's rights, in the assignee's department; a task created on the phone never names a document ([SH-10](../functional/shared.md#sh-10-tasks-and-to-do-list)). The task keeps the phone it was created on and its `Idempotency-Key`. A person without the permission to create tasks is refused with `permission_denied`.

### Scanning sample labels

| Route | Does |
| ----- | ---- |
| `GET /samples/lookup?code=` | The sample of the lab code or portion code, as the person may see it, with its handover to the person's department and the unassigned testing tasks of their department on it |
| `POST /samples/receive` | Records the receipt of the scanned code by the person's department, through `receive_by_label()` |
| `POST /sample-handovers` | Hands the scanned samples over to a department that tests them, through `hand_over()`, or `hand_over_by_labels()` for the codes of the scanned labels |
| `POST /samples/{sample_id}/claim?code=` | Claims the listed testing tasks of the sample through `action_claim()` |
| `POST /samples/{sample_id}/collect-again?code=` | Asks for the sample to be collected again through `action_request_recollection()` |
| `GET /samples/{sample_id}` | The sample as the person may see it |

- The label's QR code holds the sample's lab code, or a portion's code on the label of a [split sample](../functional/laboratory_module/features/sample-delivery-staff.md#2-receiving-samples-us-sd07-to-us-sd12-us-sd19-us-sd21), which opens its sample. The app reads it with `expo-camera`, only while the scan screen is shown, and takes the code typed when the label cannot be read.
- The sample is read with the person's rights and answers only the fields they may read: a tester never gets the customer, the customer's name for the sample or its photos. The customer and the customer's name come only to a person who reads every test request, and are null for anyone else.
- A sample not handed over to the person's department, a portion of another department, or a person in no department, is refused by `receive_by_label()` with `action_refused` and records nothing. Scanning a received sample again keeps the first receipt. The app opens a scanned sample by the label scanned, reads it with `GET /samples/lookup` and records the receipt with that label; it claims tasks and asks for a collection again with that label as `code` too, and each answer gives the sample with the label's portion, so the screen keeps the portion without reading the sample again. A `code` that is neither the sample's lab code nor one of its portions' codes is refused with `action_refused` and changes nothing. A sample opened from a task or a request is read by its id, received by its lab code and sends no `code`. The app offers to record the receipt only while the sample's handover to the person's department is not received, they may edit it and the scanned label is the sample's or a portion of their department (`can_receive`), and says that a sample without one was not handed over to their department. A sample opened by a portion's label shows the portion's code, department and tests. The portion's `own` says whether its department is the person's, false for a person in no department; when it is not, the app says whose portion it is and, while the person's department has not received the sample, that their department records the receipt with the sample's label or its own portion's.
- The tasks offered and claimed are the sample's open testing tasks in the person's own department's queue; any other task is refused with `action_refused`, and one someone else claimed first with `already_claimed`. A claim takes every listed task or none.
- Handing samples over takes a department and either the scanned samples' ids (`sample_ids`) or the codes of the scanned labels (`codes`), lab codes or portion codes, never both, and creates one handover of each sample, delivering until a person of the department scans the label; several codes of one sample, such as its two portions of the department, give one handover. The first department's receipt puts the sample in department. The whole call is refused with `action_refused` when a code names no sample the person may read, a portion belongs to another department, a sample's label was not printed, a sample is not received, the department tests none of a sample's parameters or already has it, and with `permission_denied` for a person who may not create sample handovers. A sample's answer gives `label_printed` and `handover_departments`, the departments the person may hand it over to: those that test it and do not have it yet, empty while it is not labelled and received or for a person who may not hand samples over. A sample looked up by a portion's code also gives `portion`, with its code, department and the parameters of its tests, and lists only that department in `handover_departments`; otherwise `portion` is null. The app shows the scanned labels right under the camera, each confirmed with "Added <code>.", grouped by department: each label joins the group of every department its answer lists, and each group hands its own samples over with "Hand over N to <department>", sending their codes. After a handover it keeps a sample's label under the departments it still lists and says of a label with none left that no department is left.  `GET /me` says with `hand_over_samples` whether to offer handing over at all.
- A sample's answer says with `can_collect_again` whether the person may ask for it to be collected again, as the web's button does: a head of department of a department that tests it, while it is on hold. Asking schedules the collection task the web's action schedules; anyone else is refused with `action_refused` or `permission_denied`.
- `GET /me` says with `scan_samples` whether the person may edit sample handovers, which recording a receipt and handing samples over need, so the app offers scanning only then. A sample's answer says with `tests_samples` whether the person is in a department and authorized to test a parameter; the app shows their department's handover and testing tasks only to them, and the handover to anyone the sample was handed over to.

### Testing at the bench

| Route | Does |
| ----- | ---- |
| `GET /sample-tests/{sample_test_id}` | The test's lab code, parameter, way of testing and due date, the unit and decimals of the way on the sample's type, whether the sample's regulation is compared, whether the person may enter a result now, and its reported result |
| `POST /sample-tests/{sample_test_id}/results` | Enters a result: a number with the decimals typed, or a text, and its conclusion |
| `GET /results/{result_id}`, `PATCH /results/{result_id}` | The result with its status, its warnings and what the person may do with it; changes a draft result |
| `POST /results/{result_id}/sign` | Sends the result for approval or approves it, through `action_sign()` |
| `POST /results/{result_id}/reject` | Rejects the result with a reason, through `action_reject()` |
| `GET /results?awaiting=me` | The results waiting for the person's signature |

- A result is created and changed with the person's rights, so the unit, the copied limit, the machine and the start time are worked out as on the web; the machine and the start are corrected on the web only. Until a way of testing is chosen, the test gives the unit and decimals of the parameter's default way on the sample's type, which the result copies.
- The person may enter a result while the web's Enter Result button lets them and the test has no draft reported result; a draft is changed with `PATCH` instead, and only the values sent change.
- The warnings are those of the sanity check before sending ([US-T22](../functional/laboratory_module/features/tester.md#2-results-us-t05-to-us-t09-us-t17-us-t18-us-t22)): one model method that both the web's form and the route call. A draft gives the warnings its value has now; a sent result gives those it was sent with, which the result keeps for the approver in every installed language. Signing a draft with warnings needs `warnings_acknowledged`; without it, it is refused with `result_warning`.
- Signing takes `confirmed: true`, which the app sends only from its confirmation step, so signing is a deliberate action ([SH-04](../functional/shared.md#sh-04-signatures-and-digital-signing)), and needs the phone's [signing confirmation](#signature-and-signing-confirmation). The approval mixin decides the level: a tester's signature sends the result, a head of department's approves it, and a head may approve a result they entered. A subcontractor's result whose requested regulation comparison the head has not assessed yet offers no signing: the head assesses and approves it on the web.
- Rejecting needs a reason; an empty or blank one is refused by `action_reject()` with `action_refused`.
- The results waiting for the person are the results awaiting approval that they may read, kept when `approval_can_sign` is true for them; it is computed, not stored, so the route filters them before paging. A result that is approved or waits for someone else's signature answers that nothing can be done with it.
- `GET /me` says with `sign_results` whether results can wait for the person's signature: they may sign results and hold the role of a level of the results' signing chain after the first. The app offers the results to sign only then.

### Test reports

| Route | Does |
| ----- | ---- |
| `GET /test-reports?awaiting=me&after=&limit=` | The test reports waiting for the person's signature |
| `GET /test-reports/{report_id}` | The report's code, test request, version, language, status, prepared `candidate_id`, printed results and what the person may do with it |
| `GET /test-reports/{report_id}/pdf` | Downloads the report's PDF to read or review, read with the person's rights |
| `POST /test-reports/{report_id}/sign` | Signs the report through `action_sign()`, with `confirmed: true` and the reviewed `candidate_id` |
| `POST /test-reports/{report_id}/digital-signing` | Checks the report's signing in the VNPT SmartCA app once and answers how its digital signing stands |
| `POST /test-reports/{report_id}/reject` | Rejects the report with `reason` and `result_ids`, through `action_reject()` |

- `GET /me` says with `sign_reports` whether reports can wait for the person's signature: they may sign reports and hold the role of a level of the reports' signing chain. The app offers the reports to sign only then.
- The waiting list reads the draft and signing reports the person may read, kept when `approval_can_sign` is true for them, oldest first, and pages them as `GET /results?awaiting=me` does.
- A report gives its printed `result_ids` when the person reads results, its `candidate_id` when a prepared PDF waits for review and they read both results and prepared PDFs, and the customer only when they read every test request. An issued or delivered report gives its `delivery`, as [Report deliveries](#report-deliveries) gives it, to a person who sees it; null otherwise.
- `GET /test-reports/{report_id}/pdf` answers the stored PDF of an issued report; for an unissued report, which requires permission to read results, it answers the prepared candidate PDF waiting for review when the person reads prepared PDFs, or renders the built-in report marked as a draft while `_digital_signing_draft()` is true.
- When the signature completes the chain with digital signing on and the certificate holder confirms signings in the VNPT SmartCA app, the signing is sent to the app without waiting ([Digital signing](digital-signing.md#signing-on-medilab-mobile)), the report is Pending Digital Signing and the answer adds `smartca: {tran_code, client_id, expires_at}`: the transaction's code, `VNPT_SMARTCA_CLIENT_ID` and when VNPT SmartCA stops waiting, in ISO 8601 UTC. SmartCA TH signing, digital signing turned off and a chain not complete yet answer without `smartca`, as does a send VNPT SmartCA failed, which is queued as an outage, or for the Lab Head's signature falls back to their signing code as above.
- `POST /test-reports/{report_id}/digital-signing` takes no body and is read with the person's rights; it records no signature, so it needs no open signing window. It checks the report's transaction once and answers the report detail with `digital_signing: {state, message}`, the message in the person's language: `waiting` while the holder has not confirmed it; `signed` once the signature is verified and stored and the report issued; `refused` once the holder refused it, which marks the signing item failed and alerts the administrator while the report stays pending; `expired` once it was not confirmed in time, which queues it on `digital_signing.sign` as an outage. Checking again changes nothing. A report with no transaction answers how it stands: `signed` once issued, `refused` while its signing item gave up until someone retries it, `expired` otherwise, whether its signing is queued or the report no longer waits for one.
- Signing calls `action_sign()` with `confirmed: true` and passes `candidate_id` as `medilab_reviewed_candidate_id` when given, so signing refuses with `action_refused` if another PDF was prepared since the signer opened the report. Rejecting calls `action_reject(reason, results)`: a blank `reason` or empty `result_ids` is refused with `action_refused`, and lacking permission to sign is refused with `permission_denied`.
- **VNPT SmartCA app.** When the sign answer has `smartca`, the app opens `vnptsmartca://smartca.vnpt.vn/?action=getTransactionDetail&tranId=<tran_code>&clientId=<client_id>`, its values URL-encoded, through `expo-linking`, as VNPT's deeplink SDK does. The app may look for VNPT SmartCA only because the build names it: `LSApplicationQueriesSchemes` has `vnptsmartca` on iOS, and the Android manifest's `<queries>` has the package `com.vnptit.vnpt_kyso_v2`, so a phone takes it only with a new install, not a code update. When `canOpenURL` says no app opens the link, the app opens the store page instead: App Store `id1540522462`, Google Play `com.vnptit.vnpt_kyso_v2`. The report shows the signing waiting while the screen is open, offers to open VNPT SmartCA again until `expires_at`, and calls `POST /test-reports/{report_id}/digital-signing` when the app comes back to the foreground, when the person presses **Check again** and once at `expires_at`. It shows the answer's report and `digital_signing.message`; a state other than `waiting` ends the wait.

### Report deliveries

| Route | Does |
| ----- | ---- |
| `GET /test-reports/{report_id}/delivery` | The report's delivery to the customer: its stage, method, recipient, address, pickup appointment, who started and recorded it and when, and the delivery buttons the person has |
| `GET /test-reports/{report_id}/delivery/start` | What the web's Start Delivery form opens with, through `action_open_delivery_start()`: the method, recipient and postal address proposed and the contacts the report may go to |
| `POST /test-reports/{report_id}/delivery/start` | Starts the delivery through `_start_delivery()` with the method, the recipient, the postal address by post and the pickup appointment in person |
| `POST /test-reports/{report_id}/delivery/record` | Records the delivery through `action_record_delivery()` with who received the report and when |
| `POST /test-reports/{report_id}/delivery/revoke` | Takes back a delivery recorded by mistake through `action_revoke_delivery()` |

- **Who reads it.** A person who reads the report and also reads every test request, delivers reports or may start its delivery, as the delivery names the customer and a tester never sees it; and, for an issued or delivered report, a person who may start its delivery (`_may_start_delivery()`): Sales start it from the order without reading reports, so the delivery answers them what the order's report delivery shows. Anyone else gets `not_found`.
- **Buttons.** The delivery's `actions` are the web's report form buttons: `start_delivery` from `can_start_delivery`, `record_delivery` from `can_record_delivery` and `revoke_delivery` from `delivery_revocable`. `start_refusal` says why a person who may start the delivery cannot start it now, such as a report held until its order is paid in full.
- **Starting.** Start Delivery offers email, in person and by post, as on the web. The recipient is the customer or one of its contacts; any other is refused with `action_refused`, as are the refusals of `_start_delivery()`. By email the PDF is emailed at once and the report is sent; by post the posting task waits in the queue of sample delivery staff; in person the report waits for the customer. A start sent again after a lost answer is refused as already started, and the app reads the delivery again.
- **Recording.** A person without the permission to deliver test reports is refused with `permission_denied`; the refusals of `action_record_delivery()`, such as a blank receiver, a time to come or a posting task someone else claimed, answer `action_refused`. The app proposes the recipient's name as the receiver and now as the time, as the web's form does.
- **Revoking.** Only the person who recorded the delivery revokes it, until a change request is raised on the report; an emailed report is not revoked.

### Subcontract dispatches

| Route | Does |
| ----- | ---- |
| `GET /subcontract-dispatches/{dispatch_id}` | The dispatch: its code, status, subcontractor with its address and contact, samples and tests, carrier, delivery service and tracking number, dates, failure reason and the carrier's buttons the person has |
| `POST /subcontract-dispatches/{dispatch_id}/hand-over` | The dispatch's sample delivery staff take it, or hand it to a delivery service with its tracking number, through `_hand_over()`; it is sent |
| `POST /subcontract-dispatches/{dispatch_id}/delivery-failed` | Records that the delivery failed, with `reason`, through `_report_failed_delivery()`; the dispatch is cancelled |

- The dispatch is read with the person's rights; one they may not read answers `not_found`. Its samples are those of the sample tests the person may read, each with those tests, as the printed dispatch lists them.
- The dispatch's `actions` are the web's form buttons: `hand_over` from `can_hand_over`, only for its own sample delivery staff, so a head of department sees the dispatch without it, and `report_failure` from `can_report_failure`. `hand_over_refusal` says why the draft the person carries cannot be handed over yet.
- The refusals of `_hand_over()` and `_report_failed_delivery()` answer `action_refused`: anyone but the dispatch's sample delivery staff, a dispatch that is not a draft, a delivery service without a tracking number, a blank reason, or a dispatch whose tests have results. Handing over again a dispatch the person already handed over answers it as it is, and so does recording again the failure of a dispatch already cancelled with a reason, so a call sent again after a lost answer is not refused.

### Change requests

| Route | Does |
| ----- | ---- |
| `GET /change-requests?awaiting=me&after=&limit=` | The change requests waiting for the person's approval |
| `GET /change-requests/{request_id}` | The change request's code, target document, requested change, reason, requester and status, and what the person may do with it |
| `POST /change-requests/{request_id}/sign` | Approves the change request through `action_sign()`, with `confirmed: true` |
| `POST /change-requests/{request_id}/reject` | Rejects the change request with `reason`, through `action_reject()` |

- `GET /me` says with `sign_change_requests` whether change requests can wait for the person's approval: they may sign change requests and hold the role of a level of an active change-request approval chain.
- The waiting list filters requested change requests the person may read by `approval_can_sign`, oldest first.
- Signing and rejecting run through the approval mixin, so result corrections, report replacements and order revisions follow the same rules as on the web. When the person may read the target document, its screen and id are included so the app opens it.

### Test requests

| Route | Does |
| ----- | ---- |
| `GET /test-requests/{request_id}` | The test request read-only: its code, status, expected report date, samples with their tests, and its reports |

- The test request is read with the person's rights; a tester, who does not read test requests, gets `not_found`. The customer and the customer's name for each sample come only when `_customer_visible()` is true, as on a [sample](#scanning-sample-labels), and the request's reports come only when the person reads test reports.
- The screen links to the request's chatter ([Conversations and chatter](#conversations-and-chatter)), its samples, its sample tests and its reports.

### Calendar

| Route | Does |
| ----- | ---- |
| `GET /calendar?start=&end=` | The active calendar events the person attends between `start` and `end` |

- Lists active `calendar.event` records whose attendees (`partner_ids`) include the person's partner and that overlap `[start, end)`, ordered by start time. The range must have `end` after `start` and span at most 31 days; a wider or inverted range is refused with `invalid_request`.
- Each event gives its name, start, stop, whether it is all day, its location, its kind (`task`, `machine_booking`, `location_booking` or `event`) and its related document when the person may read it, such as the task of a planned task or the sample test of a machine booking, the person's own booking on a combined machine run, so tapping it opens the document through `documentPath`. Every internal staff member sees the calendar among the apps of the Tasks tab.

### Collecting samples and photos

| Route | Does |
| ----- | ---- |
| `GET /samples/{sample_id}/photos` | The sample's photos the person may read, newest first, each with its name, type, time and who took it |
| `POST /samples/{sample_id}/photos` | Attaches a photo taken when the sample is collected or received, as `action_attach_photo()` does |
| `GET /attachments/{attachment_id}` | Downloads a file, such as a photo, with the person's rights |

- Collection tasks are tasks of the sample collection type, listed and marked done through the [task routes](#tasks). The app opens each sample a collection task is for, to record it at the site and photograph it.
- **Start collection** is `POST /tasks/{task_id}/start` on a collection task: it sets the expected samples it is for collecting and opens a draft handover record of their test request taken by the assignee, named after the request's report recipient or else the customer, unless the request already has one of theirs. The draft lists every sample the task collects, the samples an earlier draft of theirs lacks included, for staff to record at the site. A sample a signed record handed over short also gets the draft record and keeps its status; each sample of the task gives its `missing_count`, and the app records a sample at the site while it is expected, collecting or has samples missing. A sample the customer brings to the laboratory is never collecting.
- **Samples arrived** is `POST /tasks/{task_id}/samples-arrived`, offered by the task's `arrive` action while the person's collection is in progress and a sample is collecting. It receives the collecting samples a signed handover record lists in good condition, with the physical state, number of physical samples, packaging and condition note the record holds and the storage place sent, as `action_receive()` records a receipt. It is refused with `action_refused` while no signed record lists them, and with `permission_denied` for a person who may neither edit samples nor record their receipt (`sample_handover.create`). Confirming the arrival marks the collection task done and puts the trip's samples that no signed record lists, still collecting, back to expected. A trip that only collects the rest of samples handed over short is done once its record is signed.
- **Ending the trip.** `POST /tasks/{task_id}/done` on a collection task is refused with `action_refused`, and `actions.done` is false for it. `POST /tasks/{task_id}/collection-failed`, offered by the task's `fail` action to its assignee while it is started and the trip has no signed record, takes a `reason`; a blank one is refused with `action_refused`. It puts the trip's samples back to expected, deletes its draft record, cancels the task with the reason in `cancel_reason`, and notifies the order's salesperson.
- Photos are the sample's `photo_ids`, which only a person who reads every test request reads. The sample's answer says with `can_add_photos` whether the person reads them and may change the sample, which attaching one needs; the app shows photos only then, so a tester never sees them. A tester's list is empty, a tester's download answers `not_found`, and a tester's photo is refused with `permission_denied`.
- A photo is sent as a JPEG or PNG in base64, at most 10 MiB once decoded. It is attached with the person's rights and keeps the phone it was taken on and its `Idempotency-Key`.
- **Seen before sent.** After the shutter the app shows the photo in the camera's frame with Send and Retake. Retake drops it and shows the camera again; nothing is kept or sent before Send.
- **On the phone first.** On Send the app keeps the photo in its own folder before sending it, under a key it generates once. A photo MediLab did not get, with no connection or refused, stays on the phone and the sample's screen lists it, to send again with the same key or to discard.

### Handover records

| Route | Does |
| ----- | ---- |
| `GET /handover-records?status=draft\|signed&after=&limit=` | The handover records of the status the person may read, latest handover first |
| `GET /handover-records/{record_id}` | The record's code, test request, who handed the samples over and who took them, the samples it lists with what was handed over against what was expected, the expected containers and amounts, their packaging and condition, the record it corrects, and when and on which phone it was signed |
| `PUT /handover-records/{record_id}/samples/{sample_id}` | Records a sample of the record's request at the customer's site on the draft record: its physical state, the physical samples handed over (`actual_count`), their packaging (`packaging_type_id`), its condition and note |
| `POST /handover-records/{record_id}/correct` | Creates the draft record that corrects the signed record, through `action_correct()` |
| `GET /packaging-types` | The active packaging types, in the list's order, with their names in the request's language |
| `GET /handover-records/{record_id}/preview` | The draft record as the PDF that will be issued, in base64, and the token of what it prints |
| `POST /handover-records/{record_id}/sign` | Records the customer's signature and the receiving staff member's signature through `_sign()`, on the record shown |

- Recording a sample at the site sets the record's line of the sample, or adds it, with the person's rights; a record's answer says with `can_record` whether it is a draft they may edit. A sample not in good condition needs its note, a sample no longer expected or collecting with no samples missing and a signed record are refused with `action_refused`, a sample of another request answers `not_found`, and a person who may not edit the record or its samples is refused with `permission_denied`. Each line gives the physical state, packaging and condition as their labels and their codes (`physical_state_code`, `packaging_type_id`, `condition_code`), so the app fills its form with what was recorded, and its sample's expected sampling, each group's container, amount and unit, read-only. A line takes no amount or unit, and a packaging type that is archived is refused with `invalid_request`.
- Signing a record settles the collecting samples it lists that are not in good condition: an unusable one is rejected and an insufficient one put on hold, with the number of physical samples, packaging, state and note recorded at the site, and neither is received.
- `GET /me` says with `read_handover_records` whether the person reads handover records, so the app shows them only then. A record's answer says with `can_sign` whether it waits for the customer's signature, lists samples, the person may edit it and is the staff member who took the samples, which signing needs; the app offers signing only then. A person who may not edit it is refused with `permission_denied`, and another staff member with `action_refused`.
- The staff member's side follows [Signatures](signatures.md#printing-signatures): before handing the phone to the customer, the app checks that the staff member keeps a signature and a signing authenticator (offering **My signature** when either is missing), and that the window is open, asking for a code when it is not, so the customer's signature is not refused afterwards.
- The test request, the people and the samples' codes and types are named as the web's form names them; the customer's name for a sample comes only to a person who reads every test request, as on a [sample](#scanning-sample-labels).
- The preview renders the record's report, from the laboratory's template when there is one and in the customer's language, without the signatures. Its `token` is a fingerprint of everything the PDF prints; the record gives it as `preview_token` too. Signing sends it back as `preview_token`, and a record changed since it was shown, or a signature without the token, is refused with `action_refused`, so the PDF signed and emailed is the one shown with the signatures added. A signed record, or one without samples, has no preview.
- Signing takes the signature as a PNG, at most 1 MiB, `confirmed: true` and `preview_token`. The route signs through the record's `_sign()` with the phone of the key, which is recorded as the device the record was signed on; neither the app nor any caller of `action_sign()` names the device, and `action_sign()` records none.
- **Correcting.** A signed record's answer says with `can_correct` whether the person may correct it: they took its samples, and a sample it lists is still collecting on their started collection task. `POST /handover-records/{record_id}/correct` creates a draft that names it in `corrected_record_id`, lists its samples with what it holds, and is signed through the same routes. Once signed, the correction replaces the corrected record for its samples, so `samples-arrived` receives what the correction holds; the corrected record stays signed and is only shown. A second correction of the same record while one is a draft answers that draft. A record a signed correction replaces is not corrected again; its correction is. The web's record form offers **Correct** by the same rule and names the record a correction corrects and the latest correction of a corrected record. A correction the customer has not signed when the trip ends, by its arrival or its cancellation, is deleted, and the arrival receives what the signed records hold.
- A signed record is only shown. Signing it again from the phone that signed it answers the signed record, so a signature sent again after a lost answer is not refused; from any other phone it is refused with `action_refused`.
- **Signing on the web.** The draft record's form offers **Have the Customer Sign** to the staff member who took the samples. It asks for a code of their signing authenticator first when the browser has no signing window, then opens a screen with the same PDF in the browser's PDF.js viewer, served by `/medilab/handover-records/{record_id}/preview/{token}` only while the record still prints what the token was given for. The signature box and **Sign** appear once the customer scrolled to the PDF's end; signing sends the token as on the phone.
- **Signing on the phone.** The customer reads the record as its PDF in MediLab's own PDF.js viewer (`/web/static/lib/pdfjs/web/viewer.html`, served to anyone), which the app opens in a `react-native-webview` and fills with the preview's bytes; **Have the customer sign** is enabled once the viewer reports that the customer scrolled to the PDF's end, or that the whole PDF fits. The customer then signs by hand in the app's signature box and confirms on a step that names them and the record. While the customer signs, the box and its buttons take the record's place and the screen does not scroll, so a stroke does not move it and the buttons fit any phone. The app draws the signature as a black-and-white PNG itself, so it needs no native drawing library.
- **On the phone first.** The app keeps the signature in its own folder, one per record, with the token of the PDF shown, before sending it. A signature MediLab did not get, with no connection or refused, stays on the phone and the record's screen offers to send it again or discard it; the app offers no new signature meanwhile. Once the record is signed, on this phone or another, the kept signature is removed.

### Conversations and chatter

Conversations are Odoo Discuss channels ([SH-12](../functional/shared.md#sh-12-conversations)) of type direct (`chat`) and group (`group`).

| Route | Does |
| ----- | ---- |
| `GET /conversations` | The person's direct and group conversations, with their unread count, whether they are muted and their last message |
| `POST /conversations` | Opens the direct conversation with one person through `_get_or_create_chat()`, or creates a group with a name and members through `_create_group()` |
| `GET /conversations/{channel_id}/messages?before=&after=&limit=` | Messages through `mail.message._message_fetch()` |
| `POST /conversations/{channel_id}/messages` | Posts a message with its text, mentions and files through `message_post()` with the discussion subtype, as Discuss does |
| `POST /conversations/{channel_id}/seen` | Marks the conversation read up to a message through the member's `_mark_as_read()` |
| `PUT /conversations/{channel_id}/mute` | Mutes or unmutes it through the member's `mute_until_dt`, as Discuss on the web does |
| `GET /people?q=` | Active internal users, for new conversations and mentions |
| `GET /documents/{model}/{record_id}/messages`, `POST /documents/{model}/{record_id}/notes` | Reads a task's or a test request's chatter, and posts a note on it |

- **Internal only.** MediLab's channel member model refuses a member without an internal user in any Discuss channel, on the web and the phone alike, so a customer, a subcontractor or a guest never joins a conversation. `GET /people` and the mentions take active internal users only, and refuse any other with `invalid_request`.
- **Mentions** name internal users only. A message notifies the people it mentions on each channel they keep on ([SH-11](../functional/shared.md#sh-11-schedules-and-reminders)) for the `message.mention` event: in the application or by email, as Odoo notifies a mention, or both, and pushed to their phones. A mention reaches a member who muted the conversation, as in Discuss.
- **Pushing at once.** Once Odoo notified a message people wrote, MediLab pushes it to the phones of the conversation's members except its author and those who muted it, and of the people it mentions who keep the push on; each phone gets a message once.
- **Muting** sets the member's `mute_until_dt` to the end of time, as Discuss's "until I turn it back on", and unmuting clears it.
- **Files.** A message's photos and files are sent as in [Files in a request](#the-api) and attached through `message_post()`. The app shows a photo, read from `GET /attachments/{attachment_id}` with the phone's key, and names any other file.
- **Chatter.** Tasks and test requests have Odoo's chatter (`mail.thread`), on the web and the phone. A sample has none: its web form shows its audit log instead. Anyone who may read the document posts on it (`_mail_post_access = read`). Creating a document logs no message and makes nobody a follower, so its chatter holds only what people wrote.
- **Notes.** A note is posted with the note subtype, which is internal: it reaches only the people it mentions and the internal followers, never a customer. The chatter is read with the person's rights, so it shows what the web's chatter shows them; the app lists the messages and notes people wrote, not the changes Odoo tracks or the notifications of events.
- **Refreshing without Odoo's bus.** The app does not open Odoo's websocket. A message push with data refreshes the list and the open conversation; while a conversation is open, the app also asks for messages after the last one it has about every 10 seconds, and the list is refreshed when the app comes back to the foreground.

### Support requests

With E-commerce installed, `sol_commerce` adds:

| Route | Does |
| ----- | ---- |
| `GET /support-requests?list=mine\|waiting` | The open and answered requests the person handles, or the open requests nobody has taken |
| `GET /support-requests/{request_id}` | The request with its messages |
| `POST /support-requests/{request_id}/take` | `action_take()`; a request someone else took first is refused with `already_taken` |
| `POST /support-requests/{request_id}/answer` | Posts the answer as a comment through `message_post()` |

The answer is posted as on the web, so `_message_post_after_hook()` sets the request answered, closes its task and Odoo notifies the customer, who reads it on the portal.

- **Who.** The app shows the support requests when `GET /modules` lists `sol_commerce` and `GET /me` says the person may take them: the permission to edit support requests, which sales and the Head of Sales have. A person without it gets `not_found` from every route, as for a request they may not read.
- **Messages.** A request gives the messages the customer and sales wrote to each other, oldest first, as plain text, each saying whether the customer wrote it; internal notes and logs are left out. The names of the customer, the order, the salesperson and the authors are given as the web's form shows them, whatever the person may read of those records.
- **Taking** a request the person already took answers it again. A request someone else took is no longer readable to the person, so taking it is the call that says `already_taken`.
- **Answering** takes the answer as plain text. Only a person who may edit the request answers it; others are refused with `permission_denied`. A closed request is neither taken nor answered: both are refused with `action_refused`, and the request's actions say so.
- **Once.** The answer's `Idempotency-Key` is kept on its `mail.message` with the phone, so an answer sent again posts nothing more; the same key with another request is refused with `idempotency_conflict`.

### Containers and labels

With Inventory installed, `sol_inventory` adds routes for scanning a container's QR code and acting on it, each calling the action Inventory gives the web: `GET /containers/lookup?code=` opens the container, `POST /containers/{container_id}/open` opens a sealed bottle, `POST /preparations` prepares a solution from the scanned bottles, and `POST /results/{result_id}/containers` adds a scanned container to the result being entered. A container of another store or not usable is refused as on the web.

`GET /containers/{container_id}/label` answers the label of an opened bottle or a prepared solution as a PDF, rendered by the report the web prints. The app opens it in the phone's system dialog to print or share.

### Assistant

With the Assistant module installed, `sol_assistant` adds the routes of the [assistant](assistant.md#routes), which `GET /modules` names. They run a turn exactly as the web does, with the phone as the origin of its actions. A turn answers once it ends, with its events in the web's shapes; the app adds the person's message and the reply under way itself, as the web's panel does, and builds the reply from the events with a port of the web's reducer.

- **Menu.** The Menu tab opens the assistant's history: the changes the person kept for later, each opening its conversation, then the conversations newest first, each renamed or deleted from its menu. **+** starts a new conversation, in the mode of the newest one, which offers the [starters](assistant.md#starters) of `GET /assistant/starters` as buttons under its empty state; tapping one sends it.
- **Conversation.** The person's messages are bubbles on the right, with the records they name as chips. A reply shows its plan as a checklist, its text in Markdown (headings, lists, bold and code), its steps as one muted line, the step under way or what the steps did, its change cards, the card of where something is done (what the person wants, its record, the steps there and why they cannot do it now), the daily limit it stopped at with how the person's request for more stands, its questions and its error, with **Thinking** while it is under way and **Writing** while a text is checked. The person's message that goes on after **Do it** is not shown, as its card shows when they made it, and neither is a reply that shows nothing. A message refused at once at the daily limit is not kept: its bubble goes, the message box keeps its text, and the reply shows the limit. A record the text names, of those the conversation's answers gave, is a link to its screen. Under the replies are the mode, as three pills with a line on what it does, and the message box, which the keyboard pushes up as it opens.
- **Changes.** A card draws each [shape](assistant.md#showing-a-change) the server sends: each value before, struck through, and after, a date in the person's language; each line of a document it adds, changes or removes with its own values; each booking's slot before and after for a change to a schedule, with its machine and whether the move is on time, at risk or in conflict; the first ten lines or moves and how many more; and the files it attaches. A plan's card lists each of its changes with its state, waiting, made, not made with why, or not attempted or left out with why, the record it changes as its chip, and what it changes while the person decides, with a tick box each, ticked at first, that unticks the changes depending on it and ticks those it depends on, as on the web; **Do it** stays off while none is ticked and sends the ticked ones' ids as `chosen`. The summary's warnings sit above the buttons, each one to acknowledge with a tick box, as on the web; **Do it** stays off until all are ticked and sends their positions as `acknowledged`. Then **Do it** and, while it is proposed, **Wait**, a spinner while it is made, its chips, the refusal and when the person made it. Once done, the system's sentence under the card confirms it and names its records as chips in place of the card's.
- **Signing.** A step that is a signature, the `sign` event, is a card with the document's title: **Sign** opens the app's signing screen of its document, a result, test report, change request or handover record, where the person signs with the phone's signing confirmation; any other document says it is signed on the web. When the person comes back from that screen, the app reports it with `POST /assistant/actions/{action_id}/signed` and the card shows **Signed** once the action is done, or **Not signed** once it is cancelled; a conversation opened again shows the card as its action stands. When something refuses the signature anyway, the card shows why, what the person must set up first and **My signature**, which opens the app's signature screen.
- **Questions.** Yes and No, the records to choose from as rows with a button that opens each one's screen, with **None of these**, the values with **Something else**, which puts the person in the message box, or quick picks of a date. A question of several records has a check mark on each row, those MediLab chose ticked at first, and **Use these** sends the ticked ones. An answer is sent as the person's next message with the records it chose; a typed answer shows the records MediLab read in it.
- **Chips.** A chip opens the record's screen in the app, for a task, sample, sample test, result, test request, test report, change request, handover record or support request, and is otherwise its code alone.
- **Documents.** The navbar of a task, sample, test request, test report or change request asks the assistant about it: a new conversation whose next message names the document, shown above the message box until it is sent or removed.
- **Tagging.** Typing `@` in the message box, at its start or after a space, searches the records the person may tag with `GET /assistant/records?q=` once the typing pauses, and lists them above the box, each with its type's icon, its code or name and its type. Tapping one takes `@` and the text after it out of the message and adds the record as a tag beside the document the assistant was opened from, at most 20; each tag is removed with its close button, and the message names them all.
- **Without a connection.** A message or **Do it** that does not reach MediLab leaves the conversation as it was, with the app's usual message and its retry, and is not kept to send later. A send waits up to 120 seconds for its turn.

### Updates

Every update is mandatory and signed ([Updates](../functional/laboratory_module/applications/medilab-mobile.md#updates)). An update is either a code update, which `expo-updates` downloads and restarts into, or a new install, an APK the app downloads before opening Android's installer. The version is a semantic version; the runtime version names the native build a code update runs on.

Like the Sync updates route, these two are plain `auth='none'` HTTP routes, outside `laboratory_api_route()`, described in their own public contract `sol_laboratory/api/mobile-updates.openapi.yaml`.

| Route | Does |
| ----- | ---- |
| `GET /mobile/release/{platform}/{runtime_version}/{version}` | Whether the phone must update: 204 when it is current; 200 with the `action` `code` and its version, `install` with the APK's version, address and SHA-256, or `unavailable` when it is older than the oldest version served and no release reaches it |
| `GET /mobile/updates` | The code update for the phone, in the Expo Updates protocol |

- **Public.** Both routes are `auth='none'`, so a phone that is signed out also updates. Like the [Sync updates route](sync-updates.md#routes), they never use cookies, keys or addresses from the request as authority, answer `Cache-Control: no-store`, refuse invalid platforms and versions with `invalid_request`, and answer `update_unavailable` while the catalog is missing or invalid.
- **Checking.** The app asks the release route when it starts and when it comes back to the foreground after at least a minute in the background. Android also sends the app to the background while it shows a permission dialog, the camera, a picker or the installer the app opened, and those return within the minute without asking. On `code` it fetches the update through `expo-updates`; on `install` it downloads the APK, checks its SHA-256 and opens the installer; on `unavailable` it shows only the updating screen. The app cannot be used until the update is installed. A refused or failed update leaves the version the phone has and the updating screen, which tries again; a release route that does not answer, such as without a connection or with `update_unavailable`, opens the app, whose other calls are refused then too.
- **The build's MediLab.** The app asks the MediLab address it was built with, the address `expo-updates` fetches code updates from, even after the sign-in screen changed the address. Only a build made with the update certificate takes updates; a development build asks nothing.
- **The Expo Updates route** follows the protocol's version 1: it requires `expo-protocol-version: 1`, reads `expo-platform` and `expo-runtime-version`, and answers the newest eligible code update of that runtime as a `multipart/mixed` answer with its manifest and the manifest's `expo-signature` exactly as the catalog holds them, or 204 when there is none.
- **Signing.** The release pipeline signs every manifest with the update key; the app embeds the matching certificate and `expo-updates` refuses a manifest whose signature does not verify, keeping the version it has. An APK is signed with the laboratory's upload key, and Android installs it over the app only when the key is the same. Odoo stores and serves signatures; it never reads or holds a key.
- **The catalog** is a read-only JSON file at `MEDILAB_MOBILE_RELEASES_FILE`, a copy of `mobile/catalog.json` in the `medilab-release` bucket, which [cd-mobile-app](../infrastructure/pipelines.md#cd-mobile-app) publishes last, after the artifacts. In production the `release-catalog` container of the Odoo pod copies it every minute; see [Cluster](../infrastructure/cluster.md#odoo). It has the size limits and the all-or-nothing validation of the Sync catalog. Each tag adds a code release and an install of the same version and runtime version. Odoo stores no address of the bucket: an install names its APK's full HTTPS address, and a code manifest names each of its files'.

```json
{
  "releases": [
    {
      "platform": "android",
      "kind": "code",
      "runtime_version": "7b045729655462c0c9ff57ceb72d3ed02d9ec17c",
      "version": "1.2.3",
      "pub_date": "2026-11-17T03:00:00.000Z",
      "manifest": "<the manifest's JSON text, exactly as signed>",
      "signature": "<base64 RSA-SHA256 signature of the manifest's text>"
    },
    {
      "platform": "android",
      "kind": "install",
      "runtime_version": "7b045729655462c0c9ff57ceb72d3ed02d9ec17c",
      "version": "1.2.3",
      "pub_date": "2026-11-17T03:00:00.000Z",
      "url": "https://release.example/mobile/android/1.2.3/medilab-1.2.3.apk",
      "sha256": "<hex SHA-256 of the APK>"
    }
  ]
}
```

- **Versions.** A version is three numbers, such as `1.2.3`; the APK's Android version code is `major × 1,000,000 + minor × 1,000 + patch`. The runtime version is the [fingerprint](https://docs.expo.dev/versions/latest/sdk/fingerprint/) of the Android project, which the pipeline writes into the app's `runtimeVersion`: it changes only when the native project does, so a phone whose APK has the same runtime version takes the code update and any other needs the install. The Expo Updates route sends a code release's signature as `expo-signature: sig="<signature>", keyid="main"`.
- **Administrators** set, in the settings, the oldest version MediLab still serves and the releases it stops serving. A stopped release is never answered; the newest release not stopped is. A phone that already runs a stopped code update returns to an earlier one only when the release pipeline publishes that one again as a newer signed release ([rolling back](../infrastructure/pipelines.md#cd-mobile-app)), because `expo-updates` never launches an update older than the one it runs.
- **iOS.** The first release is for Android. The routes take `ios`; the catalog has no iOS release until there is one, and an iOS build answers 204.
- **Choosing.** A release is eligible when it is of the phone's platform, its version is not stopped and not older than the oldest version served. The release route answers the newest eligible release newer than the phone's version; a code release counts only for the phone's runtime version, and of a code release and an install of the same version the code release is answered. A phone older than the oldest version served with no such release gets `unavailable`, unless the catalog has no release of its platform. The Expo Updates route answers the newest eligible code release of the runtime.
- **Settings.** The oldest version served and the stopped versions, separated by commas, are in the Medilab Mobile block of the Laboratory settings. Stopping a version stops its code release and its install on every platform.

### Data

- `medilab.laboratory.device` takes the platforms `android` and `ios`.
- `medilab.mobile.device` has `laboratory_device_id`, required and unique: the phone the token belongs to. Its user is the phone's user.
- `medilab.task` has `created_by_device_id` and `idempotency_key`, unique together where the key is set: the phone a task was created on by hand and the key of its request.
- `medilab.test.result` has `created_by_device_id` and `idempotency_key` the same way, for a result entered on a phone, and `check_warning`, the warnings of the sanity check it was sent with.
- `ir.attachment` has `created_by_device_id` and `idempotency_key` the same way, for a sample photo sent from a phone.
- `medilab.handover.record.sample` has `physical_state`, the state staff see the sample in at the customer's site, and `packaging_type_id`, which the arrival copies onto the sample with `actual_count` as `received_count`.
- `medilab.packaging.type` is the list of packaging types the administrator keeps; `medilab.handover.record.corrected_record_id` names the record a correction replaces; `medilab.task.cancel_reason` keeps why a collection failed.
- `medilab.handover.record.signed_device_id` names the phone's `medilab.laboratory.device`, which is never deleted, rather than its token, which the cleanup job removes once it is off. A record signed on the web has no phone; its `signed_browser` names the browser and its platform from the request's User-Agent, such as `Chrome 131.0.0.0 (Windows)`, and the record's `signed_device` in the API falls back to it.
- `medilab.push.delivery` pushes either a notification or a message: `notification_id` or `message_id`, exactly one, each unique with the token.
- `mail.message` has `posted_by_device_id` and `idempotency_key`, unique together where the key is set: the phone a message, a note or a support answer was posted from and the key of its request.
- `discuss.channel` has `created_by_device_id` and `idempotency_key` the same way: the phone a group was created on and the key of its request.
- The diagrams are [laboratory.prisma](../infrastructure/database/laboratory/laboratory.prisma) and [ecommerce.prisma](../infrastructure/database/ecommerce/ecommerce.prisma).

### Verification

- Every route has an `HttpCase` through `LaboratoryApiCase`, which checks its answers against the OpenAPI document, including refusals for a portal user, a revoked phone and a person without the permission the route needs.
- The app's screens are tested with Jest and React Native Testing Library ([Testing](../conventions/testing.md)).
- Maestro flows on an Android emulator sign `demo.tester` in, scan a sample's label, claim its task, enter the result and sign it, sign `demo.sample_delivery_staff` in to have the customer sign the demo draft handover record of Trần Văn Bình, whose signature box and buttons are on the screen without scrolling, and sign `demo.lab_head` in to sign a demo draft test report. Each enters a signing code of the [demo secret](../conventions/demo_data.md), which a script of the flows computes. The flows are in `src/applications/medilab-mobile/.maestro`; they run locally ([Running Medilab Mobile](../workflows/running-mobile-app.md)) and every night in the `maestro` job of [ci-mobile-app](../infrastructure/pipelines.md#ci-mobile-app), not as a required check of pull requests. A flow finds what it taps or waits for by the element's `testID` and scrolls to it first, since a field's label and its input share the same text and a long screen hides its buttons below the fold.
- A Cypress test of each feature checks on the web what the phone did, such as a result waiting for `demo.head_of_chemistry` or a test report signed by `demo.lab_head` showing as issued.

## Related documents

- [Medilab Mobile](../functional/laboratory_module/applications/medilab-mobile.md)
- [Shared technical features](../functional/shared.md)
- [Laboratory files](laboratory-files.md)
- [Signatures](signatures.md)
- [Sync updates](sync-updates.md)
- [Running Medilab Mobile](../workflows/running-mobile-app.md)
