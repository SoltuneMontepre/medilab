# Features of: Subcontractor

A subcontractor is an outside laboratory that tests the sample tests the laboratory outsources to it. Its people sign in to the system to see what was sent to them and enter the results. They see samples only by their lab code, never the laboratory's customer.

## I. User stories

- **US-SUB01** As a subcontractor, I want to see the dispatches sent to us with their sample tests and expected dates, so that I know what to test and by when.
- **US-SUB02** As a subcontractor, I want to enter the results of the sample tests sent to us, so that the laboratory gets them without retyping.
- **US-SUB03** As a subcontractor, I want to be notified in the portal when a dispatch is sent to us, a test is cancelled, a result is rejected or results are overdue, so that I act on time.
- **US-SUB04** As a subcontractor, I want to upload the files of the samples sent to us, such as our report and instrument printouts, so that the laboratory keeps them with the sample's results.

## II. Feature details

### 1. Outsourced tests (US-SUB01, US-SUB02)

Follows [Testing work and scheduling](../overview.md#testing-work-and-scheduling) and [Results](../overview.md#results).

| Rule         | Description                                                                                                                       |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| Access       | A subcontractor's people sign in to the portal with Odoo users linked to their contacts. They see only the sent and received dispatches of their subcontractor and those dispatches' sample tests. The customer's pages, the catalog, the cart, the orders and support, send a person who is not also a customer's to their portal home. |
| Portal       | The header offers **Dispatches**, **Account** and the notification bell ([Notifications](#2-notifications-us-sub03)). The portal home shows the work to do beside the person's details and the links to edit them, the addresses, Connection & Security and the notification preferences: a row of figures, each opening the Dispatches page filtered to exactly the dispatches it counts: **All dispatches**, **Awaiting receipt**, **Results due** (received, with tests still waiting for a result) and **Overdue** (awaiting receipt or with results due, past the date the results are expected); then **Awaiting receipt**, the sent dispatches with their date sent, number of sample tests and **Confirm Receipt**; **Results due**, those dispatches by the date their results are expected, the overdue ones in red; and **Rejected results to enter again**, each test by lab code, parameter and sample type with the head's reason. Each row opens its dispatch's page, and a section with nothing in it says so in one line. It shows a document card of Odoo, such as invoices, only when the subcontractor has one. The Dispatches page lists the sent and received dispatches with their status and filters them by status, by results due and by overdue; a dispatch's page shows its dates and status above its sample tests. |
| Anonymity    | They see samples by lab code, sample type and parameters only, never the customer or the customer's name for the sample.         |
| Receipt      | The subcontractor confirms receipt of a sent dispatch, which marks it received and notifies the head of department. |
| Entering     | Once its dispatch is received, the results of an outsourced sample test are entered either by the subcontractor or by a lab QA of the laboratory; each result records who entered it. The subcontractor enters a result as the laboratory does, by its way of testing's result type ([Results](../overview.md#results)): a number, whose kind the system suggests unless they choose below LOQ or not detected, or, for a descriptive way, a description. A number the subcontractor types with more decimals than the way of testing shows keeps them. |
| Cancelled    | A test cancelled after its dispatch was sent shows as cancelled on the dispatch, and no result can be entered for it. |
| Approval     | A result entered by a subcontractor goes to the head of the department the test belongs to for approval as soon as it is entered, also when the test was sent before a department received its sample ([Result approval](../overview.md#results)), and the head is notified; when a regulation comparison is requested, the head assesses it against the copied limit before approving it, and approves it like the laboratory's own results. |
| First say    | While a result the subcontractor entered waits for approval, a lab QA cannot enter another result for the test. |
| Rejection    | A rejected result stays on the dispatch page with the head's reason, beside the field to enter the new result. |

Acceptance criteria:

- A subcontractor user sees the dispatches of their own subcontractor and no others.
- A subcontractor user never sees a sample's customer.
- A result entered by a subcontractor user shows that user as the one who entered it, and waits for approval like any other result.
- A lab QA cannot enter a result for a test whose subcontractor's result waits for approval.
- When a regulation comparison is requested, the head cannot approve a subcontractor's result before assessing it, and cannot assess a value outside the limit as a pass.
- A subcontractor user sees their rejected result and the reason on the dispatch page.
- Results cannot be entered before the dispatch is received.
- A subcontractor user enters a quantitative way's result as a number or as not detected, never as a typed text, and a descriptive way's result as a description.
- A subcontractor user reaches the dispatches from the header and from the portal home, which counts all, awaiting receipt, results due and overdue dispatches; each figure opens a list of exactly the dispatches it counts.
- A subcontractor user confirms receipt of a sent dispatch from the portal home, and sees there the dispatches whose results are due, the overdue ones in red, and the rejected results with the head's reason, never the customer.
- A cancelled test of a sent dispatch takes no result.

### 2. Notifications (US-SUB03)

Follows [SH-11](../../shared.md#sh-11-schedules-and-reminders), including its portal bell.

| Event | Who | Notice |
| ----- | --- | ------ |
| Dispatch sent | Every portal user of the subcontractor | The dispatch's code, its number of sample tests and the date its results are expected, once the dispatch is sent |
| Test cancelled | Every portal user of the subcontractor | The dispatch's code and the cancelled test's lab code and parameter, when a test of a sent or received dispatch is cancelled |
| Results overdue | Every portal user of the subcontractor | The dispatch's code and the date its results were expected, once per dispatch, when the daily check finds it overdue: awaiting receipt or with results due, past that date |
| Result rejected | The person who entered the result | The test's lab code and parameter and the head's reason |

| Rule | Description |
| ---- | ----------- |
| Channels | Each event reaches its people by e-mail and in the portal unless they turn a channel off in **Account → Settings**, which lists only these events. The bell and the list of notices link to the settings. The rejection is mandatory and cannot be turned off. |
| Bell | Choosing a notice in the bell opens the page of its dispatch. |
| Once | Each notice is created once: per dispatch when it is sent or overdue, per test when it is cancelled and per result when it is rejected. |
| Anonymity | A notice names the dispatch, lab codes, sample types and parameters only, never the customer, the customer's name for the sample, the order or a price. |

Acceptance criteria:

- Sending a dispatch notifies each portal user of its subcontractor once, by e-mail and in the portal, with the dispatch's code, number of sample tests and expected date.
- Cancelling a test of a sent or received dispatch notifies the subcontractor with its lab code and parameter; removing a test from a draft dispatch notifies nobody.
- A dispatch overdue for several days gets one overdue notice.
- A rejected result's notice reaches the person who entered it, and choosing it in the bell opens the dispatch page with the head's reason.
- No subcontractor notice names the customer, the order or a price.
- A subcontractor user sees and counts only their own notices, never another subcontractor's.
- A subcontractor user can turn off the dispatch sent, test cancelled and results overdue notices per channel, and cannot turn off the rejection.

### 3. Result files (US-SUB04)

Follows [Laboratory files](../overview.md#laboratory-files) and [Subcontractor files](../../../specs/laboratory-files.md#subcontractor-files).

| Rule | Description |
| ---- | ----------- |
| Where | A dispatch's page has a **Files** section with a card for each sample of its tests that are not cancelled, by lab code and sample type. A file uploaded on a card goes to that sample's Results folder in the laboratory, in a folder named after the subcontractor's code, and reaches the members of that folder through Medilab Sync like their own files. |
| Uploading | Once the dispatch is received, the subcontractor's people choose one or more files on a sample's card and upload them from the browser. A file of a name already uploaded for the sample becomes its new version. Each version records the person who uploaded it. The files of one upload are at most 128 MiB together, the size of one request. |
| Listing | A card lists only the files the subcontractor's people uploaded, each with its latest version they uploaded, its size, who uploaded it and when; the laboratory's own files of the sample are never listed. Choosing a file downloads it; each download is recorded in the audit trail as one by the person. |
| Folder | When the sample has no Results folder yet, the first upload creates the sample's missing folders, owned by the head of the department that outsourced the test, as assigning a testing task does. Without such a head who can use laboratory files, the person is told to ask the laboratory, which creates the folders from the sample. |
| Closed | A completed or cancelled sample's folders take no file, as for the laboratory's people. |
| Anonymity | The folders are named after the lab code only, so the files never name the customer. |

Acceptance criteria:

- A subcontractor user uploads a file for a sample of a received dispatch, and it is stored in the sample's Results folder as a version recording that user.
- A subcontractor user cannot upload before the dispatch is received, nor for a sample of another subcontractor's dispatch.
- A subcontractor user sees the files their subcontractor's people uploaded and never the laboratory's own files of the sample.
- Downloading a listed file records a download by that user in the audit trail.

## III. Related documents

- [Laboratory overview](../overview.md)
- [Head of department](head-of-department.md)
- [Tester](tester.md)
- [Laboratory administrator: subcontractors](admin.md#3-subcontractors-us-ad12)
