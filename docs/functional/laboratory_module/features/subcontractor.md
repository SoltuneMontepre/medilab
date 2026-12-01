# Features of: Subcontractor

A subcontractor is an outside laboratory that tests the sample tests the laboratory outsources to it. Its people sign in to the system to see what was sent to them and enter the results. They see samples only by their lab code, never the laboratory's customer.

## I. User stories

- **US-SUB01** As a subcontractor, I want to see the dispatches sent to us with their sample tests and expected dates, so that I know what to test and by when.
- **US-SUB02** As a subcontractor, I want to enter the results of the sample tests sent to us, so that the laboratory gets them without retyping.

## II. Feature details

### 1. Outsourced tests (US-SUB01, US-SUB02)

Follows [Testing work and scheduling](../overview.md#testing-work-and-scheduling) and [Results](../overview.md#results).

| Rule         | Description                                                                                                                       |
| ------------ | --------------------------------------------------------------------------------------------------------------------------------- |
| Access       | A subcontractor's people sign in to the portal with Odoo users linked to their contacts. They see only the sent and received dispatches of their subcontractor and those dispatches' sample tests. |
| Portal       | The header offers **Dispatches** and **Account**. The portal home shows the Dispatches card with the number of dispatches and of those awaiting receipt, beside the person's details and the links to edit them, the addresses, Connection & Security and the notification preferences; it shows a document card of Odoo, such as invoices, only when the subcontractor has one. The Dispatches page lists the sent and received dispatches with their status and filters them by status; a dispatch's page shows its dates and status above its sample tests. |
| Anonymity    | They see samples by lab code, sample type and parameters only, never the customer or the customer's name for the sample.         |
| Receipt      | The subcontractor confirms receipt of a sent dispatch, which marks it received and notifies the head of department. |
| Entering     | Once its dispatch is received, the results of an outsourced sample test are entered either by the subcontractor or by a lab QA of the laboratory; each result records who entered it. A number the subcontractor types with more decimals than the way of testing shows keeps them. |
| Cancelled    | A test cancelled after its dispatch was sent shows as cancelled on the dispatch, and no result can be entered for it. |
| Approval     | A result entered by a subcontractor goes to the head of department for approval as soon as it is entered, and the head is notified; when a regulation comparison is requested, the head assesses it against the copied limit before approving it, and approves it like the laboratory's own results. |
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
- A subcontractor user reaches the dispatches from the header and from the portal home, which counts those awaiting receipt.
- A cancelled test of a sent dispatch takes no result.

## III. Related documents

- [Laboratory overview](../overview.md)
- [Head of department](head-of-department.md)
- [Tester](tester.md)
- [Laboratory administrator: subcontractors](admin.md#3-subcontractors-us-ad12)
