# Test reports

Stories: US-AD36, US-LH01, US-LH02, US-LH03, US-SD14, SH-04, SH-07, SH-08

## Goal

ONLYOFFICE is optional. On an installation with ONLYOFFICE, administrators edit report templates in it, and MediLab generates a DOCX from approved business data and converts it to a read-only PDF. Without ONLYOFFICE, MediLab renders the read-only PDF with its built-in report, laid out like a new template and opening with the laboratory's logo. Either way the Lab Head reviews that PDF before signing. Nobody edits a report draft. Customers receive the issued PDF. The template, data and files behind an issued version remain traceable and unchanged.

## Design

### Ownership and access

Laboratory owns report templates and report preparation. ONLYOFFICE provides template editing, comments, co-editing and report conversion; MediLab owns business records, access decisions, version storage and issuance.

- Template administration is an assignable permission held by the administrator. Template versions have read, create, edit and archive permissions.
- Nobody edits a report draft, and a report has no edit permission. Its read permission shows it, its sign permission lets the Lab Head, as its signer, prepare its PDF again and choose another available template version, and its deliver permission lets sample delivery staff record its delivery.
- A sample's form opens the latest version of its request's report for people with the report read permission.
- Enforce access when reading content, generating a PDF and signing. Folder membership alone grants no report or customer access.
- Customers cannot download internal DOCX drafts or unissued PDFs. They download their issued PDF through the existing portal and delivery rules; it is digitally signed when digital signing is on.

### Templates

A template has a name, report language and immutable available versions. Each version has its DOCX, required data bindings and state: draft, available or archived. The [administrator feature](../functional/laboratory_module/features/admin.md#6-report-templates-us-ad36) defines its lifecycle.

1. Edit a draft version in ONLYOFFICE, including comments and co-editing, and store the final save.
2. Validate the required bindings and preview a populated report before making that version available.
3. Use only an available version matching the request's Vietnamese, English or bilingual language.
4. Editing an available version creates a separate draft. Archiving prevents new drafts from using it; reports already linked to it keep it.

Template changes never rewrite earlier drafts or issued reports. Selecting a different available version for an unsigned draft regenerates it explicitly and invalidates its prepared PDF. Never silently replace the chosen template.

A test report template is a [document template](document-templates.md) whose document is the test report. A template (`medilab.report.template`) is created with its first draft version (`medilab.report.template.version`) and one DOCX file in the shipped **Report Templates** laboratory folder. The file's versions are the template's saves; making a version available freezes the file's last save as the version's DOCX, and a new draft starts from an available version's DOCX, restored as the file's newest version. A template has at most one draft at a time. Making a version available needs every required binding, an editor that has finished saving and a preview of its last save: MediLab fills the DOCX with example values, ONLYOFFICE converts it to PDF and the PDF is kept on the version. A preview is refused while an editor has the template open and has stored no save, as the last save then has none of its changes; once it has saved, the preview shows that save. Archiving is final; an archived version is never offered for a new draft and stays on the reports that use it. Template administration is the template and version permissions; the administrator holds them, and the version's `read` permission lets signers and sample delivery staff see which version a report uses.

New reports of a language use the latest available version of the first test report template of that language, in the templates' order. The Lab Head chooses another available version of the report's language with **Change Template**, which generates the draft again and prepares a new PDF for review.

#### Bindings

A binding is a content control whose tag is `medilab:` followed by the binding's name, in the body, a header or a footer. A new template opens with the laboratory's letterhead (its logo beside its name, address, phone and tax number, over a rule), in Arial, then the centered title over the report number, the other one-line bindings in a table of labels and values, and the `samples` and `approvers` bindings under their headings. MediLab fills each one and locks it against deletion and editing (`sdtContentLocked`); the editor keeps the lock, and the server still checks every value.

| Binding | Prints |
| --- | --- |
| `report_number` | The report number, filled when the PDF is prepared, labelled Số/No |
| `verification_qr` | The QR code of the report's verification address ([Verification](digital-signing.md#verification)), filled when the PDF is prepared; on the first page beside the number |
| `report_date` | The day the PDF is prepared, filled then |
| `request_code` | The test request's code, labelled Mã số/Code |
| `customer_name`, `customer_address` | The name and address of the party on the report that Sales confirmed in the [request details](../functional/ecommerce_module/features/sales.md#2-quotation-us-s05-to-us-s10-us-s21-us-s22-us-s27), or else the customer's |
| `received_dates` | The first and last day the reported samples were received |
| `samples` | For each sample: its name and lab code, sample type, test type (the groups of its reported parameters), samples received and their packaging, condition, first analysis start (the earliest start of its reported results, a result without a recorded start counting from when it was entered, so never after its result was entered), conclusion, and, for a compared sample, its basis (each regulation, its issuing document and the clauses of its limits) and decision rule, one per line beside its label, and a ruled table with a shaded header row whose rows are numbered: parameter, result, unit, limit and method; a paragraph of its own |
| `approvers` | The approvers of the reported results side by side, three to a row: each level over the image of the approver's signature, or the room to sign without one, and the approver's name and signing time; a paragraph of its own |
| `report_signatures` | An empty box where the report's own signatures are stamped after its last level signs ([Report signatures](#report-signatures)); a paragraph of its own |

A template version cannot become available while it misses one of these bindings, names a `medilab:` binding MediLab does not fill, or places `samples`, `approvers`, `report_signatures` or `verification_qr` inside a line of text. A new template prints `verification_qr` at the right of the report number and the request code. A draft generated from a template version made before this binding existed gets it in a paragraph of its own right after the report number.

### Generating a draft

Once every sample test of the request is approved or cancelled, generate the report's internal DOCX draft and create its signing task. Its source records identify:

- the request and report version;
- the exact template version and language;
- the approved result versions, customer and sample data, and requested regulation comparison data used;
- the generated DOCX version.

The functional report content rules determine which data is printed. Each sample's block binds its type, received amount and condition, recorded analysis start and end dates, and report-relevant request or sample notes when provided. Use the recorded dates for that sample, rather than replacing them with the report's receipt or issue date. Keep these printed values in the report's source snapshot. Template editing does not add new business fields or change which comparisons were requested.

Nobody edits the draft. Its explanatory text comes from the template version and the remarks of the approved results. Generated customer and sample details, measurements, units, comparison limits, conclusions and approvers are bound to business data; validate their presence and values on the server before PDF preparation. A missing binding, altered value or stale source version blocks preparation. Correct business data through its normal workflow, including change requests where required; MediLab then prepares a new PDF, which the Lab Head reviews.

Drafts are controlled files with immutable versions and are never opened in the online editor: only MediLab adds versions to them, and no browser or computer does. Reading a draft follows the permission to read the report and its request, even if a person may otherwise read the working folder. This workflow creates its own working draft and issued PDF; it does not require general-purpose sample working and report folders.

A report's draft is one DOCX file in the shipped **Test Report Drafts** laboratory folder. MediLab generates it each time it prepares the report's PDF. Each generation is a `medilab.test.report.draft` record naming the template version, the generated DOCX version, the result versions and the values it printed; issue bindings stay empty in a draft. Generation and its storage never run when a result is approved, so approving results never depends on ONLYOFFICE or the bucket.

### Preparing the PDF

Preparing a PDF freezes one candidate for approval:

1. Validate the chosen template, required content and business-data versions. Check result versions and preserve the exact snapshot used, including customer details that actually print.
2. Resolve all printed issue metadata, including the report number and visible signer information, and store it in the final DOCX source version before conversion. Reserve the number for this report version before review; reservation does not issue the report. An abandoned reservation remains in history and is not assigned to another report. The number is `NNNNN.YYMM/KQ-<code>`: `NNNNN` counts the reservations of the calendar year from 00001, `YYMM` is the year and month of the reservation, and `<code>` is the laboratory's document code, the one its quotation numbers end with, such as `00001.2612/KQ-VTT`. The code is written at the end of the report sequence's format in Code formats, `.%(y)s%(month)s/KQ-VTT`, as it ends the quotation sequence's, ` %(y)s/BG-VTT`. The report has no other number. Its PDF and DOCX files are named after the number with its slash replaced by a hyphen, such as `00001.2612-KQ-VTT.pdf`.
3. Convert that DOCX to PDF and store the candidate with its hash and the identifiers of its DOCX, template and data versions. Required generated metadata must be part of this candidate, rather than added by re-rendering after approval.
4. Present that candidate for review. Its draft status is clear in the interface; a marked draft print is a separate preview copy, never the source used for digital signing.

MediLab prepares the PDF of an unsigned draft report whose results are all approved, with no one's action: the scheduled job `test_report.prepare` runs every minute, and is woken when the report is drafted, and prepares each such report that has no current PDF. An installation has ONLYOFFICE when `ONLYOFFICE_INTERNAL_URL` is set. Without it, preparing renders the report with the built-in QWeb report that **Print Draft** prints, without its draft mark and with an empty box for the report's own signatures, under the report number it reserves and with the verification QR beside it, and stores a `medilab.test.report.candidate` of origin built-in, with no template version or DOCX. Its PDF is reviewed, signed and issued like a converted one, and it is current while it waits for review with the same result versions and printed business values. Templates, template versions and **Change Template** apply only with ONLYOFFICE: the button is hidden, and choosing a version is refused.

With ONLYOFFICE, preparing does this in one transaction, holding the report's operation lock and the draft file's row:

- It refuses while ONLYOFFICE's health check fails; the job then waits and tries the report again without counting a failed attempt. A configured ONLYOFFICE that is down never falls back to the built-in report.
- It generates the draft again from the report's template version, or from the available version of its language the Lab Head chose, and the business records, so a draft never differs from them.
- It refuses when a required binding is missing from the template, or when a business binding does not print what the business records give.
- It reserves the report number from the report sequence, fills `report_number` and `report_date` into a new DOCX version of the draft, has ONLYOFFICE convert that version to PDF, and stores a `medilab.test.report.candidate` waiting for review with the PDF, its SHA-256, the template version, the DOCX version, the result versions, the printed number and date, and the printed business values. A failed conversion stores nothing and keeps no number; the job counts a failed attempt and tries again, up to 8 attempts, and an item that fails for good alerts the administrator as every failed job item does.
- A rejection by the lab head withdraws the results it names from approval, so MediLab prepares no PDF until they are approved again; the job then prepares the new PDF, which the lab head reviews in the same signing task, kept open meanwhile.
- The Lab Head can have the PDF prepared again with **Prepare PDF**, which generates the draft again from the current business records, and can choose another available template version with **Change Template**, which prepares a new PDF from it; both are refused once any level has signed. Sample delivery staff and other roles cannot. **Prepare PDF**, **Change Template** and the lab head's rejection make a waiting candidate obsolete. The report keeps its reserved number for every later candidate of the same report version.
- A candidate is current while it waits for review and its report still has the same template version, its DOCX version was prepared from the draft's latest generation, the same result versions and the same printed business values. When the records change, the job prepares a new PDF. The report form shows a waiting candidate as a draft PDF, not issued, and warns when it is no longer current. The lab head opens it with **Review PDF**, in a window with **Sign** and **Reject** beside it; **Sign** signs the PDF the window shows.

Reports issued before report templates keep their PDF unchanged: the upgrade records each as an issued, migrated candidate with the PDF's SHA-256 and no template or DOCX.

Signing checks that the reviewed candidate is still current and all required source approvals still stand. Changed source data invalidates the affected candidate. The deliberate signing action records its identity and content hash with the approval. An obsolete signing task or preview cannot approve another candidate. If a printed signer or issue detail changes, invalidate the candidate and review its replacement before signing.

### Changes, locks and issuance

- Before the first signature, preparing the PDF again or changing the template invalidates the candidate PDF; MediLab prepares a new one for review.
- Once any approval level signs, the draft and candidate are locked. Preparing the PDF again resumes only after signatures are withdrawn in the order allowed by SH-07.
- Once the report's process is completed, its signatures cannot be withdrawn. Corrections use the existing change-request process and create a replacement draft and signing task. Keep the earlier report's files, sources and history.
- After the final approval, MediLab stamps the report's signatures on the stored candidate PDF, and digital signing uses that stamped PDF. Neither regenerates the report from a newer template, business record or DOCX save. Store the verified signed PDF before issuing the report. Retry uses the same stamped PDF and checks that the candidate and its approvals still stand. With digital signing off, store the stamped PDF without a digital signature, then issue the report.
- If digital signing fails, keep the approvals and show pending digital signing; the report remains unissued. It cannot be delivered or downloaded by the customer, sends no release notification and does not replace an earlier report. Signing resumes through the existing retry process.
- Delivery and portal download use the stored issued PDF. After the replacement's own approvals and signing are complete, issue it; only issuance marks the earlier report replaced and notifies the customer that the new PDF is ready.
- Sales starts the delivery of an issued report, choosing its method and recipient; without E-commerce the deliver permission starts it. Starting an e-mail delivery records it at once; an in-person or postal one waits for sample delivery staff to record it ([Delivering reports](../functional/laboratory_module/features/sample-delivery-staff.md#4-delivering-reports-us-sd14-us-sd20)). Recording the delivery of an issued report sets it to sent to the customer (`delivered`), with when, by whom and, unless it was emailed, who received it (`received_by_name`), and sets its request to `delivered`; a portal download does not. **Record Delivery** opens the confirmation `medilab.test.report.deliver`; the report's `action_record_delivery(received_by_name, delivered_at)` records it and refuses a delivery not started, a postal delivery by anyone but the claimer of its posting task, a delivery not emailed without who received it, and a time in the future or before issue. `action_revoke_delivery()` lets the person who recorded a delivery not emailed set the report back to `issued` and its request back to `reported`, clearing the delivery and reopening the posting task of a postal one for its claimer, while no change request was raised on the report; a replaced report keeps its delivery. A sent report is current like an issued one: the portal offers it, its verification page shows it as issued, a change request can be raised on it, and its replacement's issue marks it replaced and returns the request to `reported`.
- A sample keeps its regulation when the regulation is no longer in force. While a report is unissued and a regulation of its reported samples was last valid before today, the report shows which one and refuses every signature, on the form, over RPC and on Medilab Mobile, until whoever signs reports confirms it as the comparison basis with **Confirm Comparison Basis**. The report keeps who confirmed it and when. A confirmation covers the regulations that had expired by its day; one whose last valid day is on or after that day needs a new confirmation. The regulation is never switched or dropped; Sales agrees a changed comparison scope with the customer through a revised quotation.

A report is signed only while its candidate waits for review and is current. **Sign** names the candidate shown when the signer opened the report, and refuses once another one was prepared; the signature records the candidate's SHA-256. When the last level signs, MediLab stamps the report's signatures on the candidate's PDF and the report becomes **Pending Digital Signing** until its PDF is stored: the stamped PDF signed by VNPT SmartCA while digital signing is on, or the stamped PDF itself while it is off or when the Lab Head issues it with their signing code after VNPT SmartCA failed ([Signing code fallback](digital-signing.md#signing-code-fallback)), attached to the report under the reserved number. Storing it issues the report: the candidate becomes issued, the report it replaces becomes replaced, its request and samples become reported, the kept samples are retained and the customer is told, once.

- A report pending digital signing keeps its approvals and is listed neither to sign nor to deliver, nor in the portal. The signing job, **Retry Digital Signing** and printing retry it, and the Lab Head's **Issue with Signing Code** issues it without a digital signature, each checking that the report is still pending, its last level still signed and its candidate still current; a failed check leaves it pending and issues nothing.
- Withdrawing a signature of a pending report returns it to signing or draft, so its queued signing no longer issues it, and makes its stamped PDF obsolete; signing it again signs the same candidate while it is current and stamps it again.
- A report still pending once digital signing is turned off is issued with its stamped PDF at its next retry. An issued report prints its stored PDF, also after digital signing is turned on.
- A change request raised on a result printed on an issued report joins that report's change request (`report_change_request_id`): its open one, the one whose replacement is still unissued, or a new one raised in the result requester's name. A document has one requested or approved change request at a time, and an issued or sent report takes none while its replacement is unissued.
- An approved report change request creates its replacement, a draft with a signing task, once none of its result corrections is still requested and every result the report prints is approved; until then it stays approved, and approving the last corrected result, or rejecting a linked correction, applies it.
- Applying a result correction stops the signing of the request's unissued report, first version or replacement: its signatures are withdrawn, its candidate becomes obsolete and its signing task is cancelled. Once its results are approved again, a first version gets its task when the request completes and a replacement gets a fresh one; MediLab then generates its draft again and prepares its PDF.

### Report signatures

The report's own levels sign the candidate after its PDF is prepared, so their signatures cannot be in it. They are stamped on it once the last level signs, without converting the report again.

- A draft generated from a template version made before this binding existed, or saved before this binding was required, gets the box under its heading at the end of its body before its PDF is prepared.
- The box prints on the page of the approvers, never on a page of its own. Filling the `report_signatures` binding marks where the two start: at the approvers' heading when only paragraphs without a binding stand between the approvers and the box, otherwise at the box's own heading. The mark is a marker in tiny white text on a line of its own, made of a fixed prefix and digits of the document's own so that no text of the report is taken for it, and the lines from it to the box are kept with what follows them. ONLYOFFICE splits a table over pages whatever the document asks, so MediLab checks the PDF it converted: when the box is on another page than the marker, or reaches into the bottom margin of its section, MediLab starts a new page at the marker, stores that DOCX as the draft's version and converts it instead; the DOCX converted first is released from the bucket unless a file version holds the same bytes. The approvers, their heading and the box then move to the next page together. The marker is removed from the prepared PDF wherever it prints. A template version's preview is converted the same way, and the built-in report prints the approvers and the box in one block that moves to the next page as a whole.
- The mark is set each time a draft is generated, so every template version follows the rule without a new version. A PDF prepared earlier keeps its pages until it is prepared again.
- Preparing a PDF finds the box the `report_signatures` binding printed and records its page and rectangle on the candidate. The binding fills the box with a marker MediLab finds in the converted PDF and removes from the stamped PDF's text stream; the built-in report prints the box at a place it records itself. A candidate whose box cannot be found is not stored, and preparing counts a failed attempt; a candidate prepared before signature boxes existed is no longer current and is refused at signing until its PDF is prepared again.
- When the last level signs, MediLab draws inside that box, in level order, every signature of the report that stands: its signature image, the signer's name, level and the time signed. Rows shrink evenly when they do not fit, and a long line shrinks down to a minimum font size before it is cut short. Nothing outside the box changes. The result is stored on the candidate as its stamped PDF with its SHA-256; it is what is digitally signed and issued.
- Each signature keeps the SHA-256 of the candidate the signer reviewed. The stamped PDF is that candidate with the signatures added, and the issued PDF is the one `/verify` recognises.
- **Print Draft** and the review preview show the empty box.

### Availability

A failed conversion blocks preparation of a new candidate and clearly identifies the pending operation. It never falls back to an older draft for signing. An already prepared, unchanged candidate can proceed through approval and signing without ONLYOFFICE. An ONLYOFFICE outage does not prevent downloading or delivering an already issued PDF. VNPT SmartCA outages follow [Digital signing](digital-signing.md#outage-and-retry).

## Acceptance criteria

- An administrator edits and previews a template in ONLYOFFICE and makes a valid saved version available; a missing required binding prevents availability.
- Generating a report uses an available template in the request's language and the approved result versions, excluding cancelled tests.
- Once every result of a request is approved, MediLab prepares its report's PDF without anyone editing a draft, and the Lab Head reviews it. While a configured ONLYOFFICE is unavailable the report waits for its PDF.
- Without ONLYOFFICE, the built-in PDF is prepared, and the Lab Head reviews, signs and issues it; a mismatch with approved data blocks signing, and no template version can be chosen.
- Nobody can edit a report draft. Correcting a generated business value goes through business records, regeneration and fresh review.
- A rejection keeps the signing task. Once the results it named are approved again, MediLab prepares a new PDF, which the Lab Head reviews in the same task.
- Only the Lab Head, who signs the report, chooses another template version or has the PDF prepared again, and not once any level has signed. Sample delivery staff record deliveries and cannot.
- A failed conversion prevents PDF preparation, and an old task cannot sign a new candidate.
- A signer's preview, approval record and signing input identify the same candidate PDF. Changing printed issue metadata requires another candidate and review.
- Changing the template of an unsigned draft invalidates its PDF. A draft with signatures stays locked until permitted withdrawals; an issued report requires a change request.
- A template update or customer-profile change leaves an issued report's files and printed data unchanged.
- A VNPT SmartCA retry uses the original candidate's stamped PDF; it cannot pick up a newer DOCX or template.
- An issued report prints the signature images of its results' approvers in the PDF and of its own signers in the signature box; the rest of the reviewed PDF is unchanged.
- A template version without the `report_signatures` binding cannot become available.
- With digital signing on, a report stays unissued until its approved candidate has been digitally signed and stored. An outage preserves the approvals, and a successful retry issues that version once without repeating a release notification or replacement transition.
- With digital signing on, the Lab Head signs a report without an authenticator code. When VNPT SmartCA fails, they give a code and the report is issued at once with its stamped PDF and no digital signature, which is never added later; a refusal in the VNPT SmartCA app leaves it pending.
- With digital signing off, the approved candidate is stored and issued without a digital signature. Turning signing on later does not rewrite an already issued PDF.
- A customer receives only the issued PDF, and a person without request access cannot read its draft through a working folder.
- Download and delivery of an issued PDF work when ONLYOFFICE is unavailable.
- Recording a delivery sets the report and its request to sent to the customer; a sent report stays downloadable and verifiable, and issuing its replacement sets it to replaced.
- Revoking a delivery returns the report to issued and its request to reported; it is refused to anyone but the person who recorded it, for an email delivery and once a change request was raised on the report.
- A report whose sample keeps a regulation no longer in force cannot be signed until the Lab Head confirms that regulation as the comparison basis; after the confirmation it is signed and issued, still compared with that regulation.

## Related documents

- [Laboratory overview](../functional/laboratory_module/overview.md#reports-and-change-requests)
- [Administrator](../functional/laboratory_module/features/admin.md#6-report-templates-us-ad36)
- [Lab head](../functional/laboratory_module/features/lab-head.md#1-test-reports-us-lh01-to-us-lh03)
- [Approval and signing chain](../business/approval-and-signing-chain.md)
- [Laboratory files](laboratory-files.md)
- [Digital signing](digital-signing.md)
- [Signatures](signatures.md)
- [Shared technical implementations](../functional/shared.md)
