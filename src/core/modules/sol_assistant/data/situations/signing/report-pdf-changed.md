# Signing a report is refused because its PDF is no longer current
Keywords: sign refused, cannot sign report, PDF no longer current, PDF changed, stale PDF, new PDF prepared, Review PDF, data changed, snapshot changed, bản PDF chờ duyệt, phiếu kết quả, giám đốc, ban PDF cho duyet, phieu ket qua, giam doc

## When this applies
The Lab Head signs a report and **Sign** is refused: another PDF was prepared since they opened the report, or the PDF reviewed is no longer current because its template version, result versions or printed business values changed.

## What MediLab does by itself
- When the records change, the job prepares a new PDF. The report form shows a waiting PDF as a draft, not issued, and warns when it is no longer current.
- A PDF prepared before signature boxes existed is refused at signing until its PDF is prepared again.

## Ways out
1. **Review the new PDF.** Open it with **Review PDF**, then press **Sign** in the window that shows it. Who: Lab Head. Consequence: the signature records the PDF reviewed. Needs first: the new PDF is prepared.
2. **Prepare PDF.** Who: Lab Head. Consequence: the draft is generated again from the current business records and a new PDF is prepared for review. Needs first: no level has signed.

## Not allowed
- An obsolete signing task or preview cannot approve another PDF.
- A changed signer or issue detail printed on the report needs a new PDF and its review before signing.
- Nobody edits the report draft.

## Who decides
The Lab Head, who signs the report.

Source: docs/specs/test-reports.md §Preparing the PDF, §Report signatures, §Changes, locks and issuance; docs/functional/laboratory_module/features/lab-head.md §Test reports
