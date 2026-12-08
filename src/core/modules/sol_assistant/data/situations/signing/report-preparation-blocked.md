# A report's PDF cannot be prepared
Keywords: report PDF not prepared, preparation blocked, data mismatch, conversion failed, ONLYOFFICE down, missing binding, Prepare PDF, phiếu kết quả, bản PDF chờ duyệt, phieu ket qua, ban PDF cho duyet

## When this applies
Every result of a request is approved or cancelled, but MediLab cannot prepare the report's PDF for the Lab Head: a configured ONLYOFFICE is down or fails to convert, a required binding is missing from the template, or a printed value does not match the business records.

## What MediLab does by itself
- The preparation job runs every minute. While ONLYOFFICE's health check fails it waits and tries again without counting an attempt; it never falls back to the built-in report or to an older draft.
- A failed conversion stores nothing and keeps no number; the job tries again up to 8 attempts, and an item that fails for good alerts the administrator.
- When the records change, the job prepares a new PDF, which the Lab Head reviews again.
- An unchanged prepared PDF can still be signed, and issued reports are still delivered.

## Ways out
1. **Correct the business data.** Correct the record through its normal workflow, with a change request where one is required. Who: the person allowed to change that record. Consequence: MediLab prepares a new PDF for review. Needs first: nothing.
2. **Prepare PDF.** Who: Lab Head. Consequence: the draft is generated again from the current business records and a new PDF is prepared; a waiting PDF becomes obsolete. Needs first: no level has signed.

## Not allowed
- Nobody edits the report draft.
- Once any level has signed, preparing again waits until signatures are withdrawn in the permitted order.

## Who decides
The Lab Head reviews the new PDF. The administrator is alerted when a conversion fails for good.

Source: docs/functional/business-flows.md §WF-06-E4; docs/specs/test-reports.md §Generating a draft, §Preparing the PDF, §Changes, locks and issuance, §Availability; docs/functional/laboratory_module/features/lab-head.md §Test reports
