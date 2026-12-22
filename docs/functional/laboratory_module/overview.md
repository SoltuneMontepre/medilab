# Laboratory Module Overview

The Laboratory module is the core of MediLab. It holds the master data, the test requests, the samples and their results, and the signing that approves them. E-commerce and Inventory depend on it; it depends on no other MediLab module. It builds on Odoo's Employees, Calendar, Discuss and portal, as listed in [Module boundaries](../../business/module-boundaries.md#odoo-apps). The tables are drawn in [laboratory.prisma](../../infrastructure/database/laboratory/laboratory.prisma).

## Core entities

The module is built around two entities:

- **Sample**: the material someone holds in their hand. A sample has a sample type (nền mẫu).
- **Test parameter**: what the laboratory does to the sample. A parameter belongs to parameter groups (nhóm chỉ tiêu).

A parameter has N testing methods, and a sample has N parameters.

```mermaid
erDiagram
    TEST_REQUEST ||--|{ SAMPLE : has
    SAMPLE }o--|| SAMPLE_TYPE : "is of"
    SAMPLE ||--|{ SAMPLE_TEST : "is tested for"
    SAMPLE_TEST }o--|| TEST_PARAMETER : tests
    SAMPLE_TEST }o--|| PARAMETER_METHOD : "is tested by"
    TEST_PARAMETER ||--|{ PARAMETER_METHOD : "is tested by"
    PARAMETER_METHOD }o--|| TESTING_METHOD : uses
    TESTING_METHOD ||--o{ TESTING_METHOD_STEP : has
    LOCATION |o--o{ LOCATION : contains
    TESTING_METHOD_STEP }o--o| LOCATION : "is done in"
    SAMPLE }o--o| LOCATION : "is taken from"
    ACCREDITATION_CERTIFICATE ||--|{ ACCREDITATION_SCOPE_LINE : contains
    ACCREDITATION_SCOPE_LINE }o--|| TESTING_METHOD : covers
    ACCREDITATION_SCOPE_LINE }o--|{ TEST_PARAMETER : covers
    ACCREDITATION_SCOPE_LINE }o--|{ SAMPLE_TYPE : covers
    SAMPLE_TEST ||--o{ TEST_RESULT : has
    SAMPLE_TEST ||--o{ MACHINE_BOOKING : "is booked in"
    MACHINE_BOOKING o|--o{ TEST_RESULT : measures
    SUBCONTRACT_DISPATCH }o--|{ SAMPLE_TEST : sends
    MACHINE_BOOKING }o--|| PERSON : "is done by"
    MACHINE_BOOKING }o--o| MACHINE : "uses when needed"
```

## Test requests and samples

| Rule              | Description                                                                                                                                  |
| ----------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| Customer          | A customer is a company or an individual. Their details are their contact; a company's people are the contact's people. A customer has a code from a sequence, the tax ID on its contact, and a citizen ID for an individual, which is masked in the audit trail. People who use the customer portal sign in with Odoo users linked to those contacts. Sales maintains customers. |
| Customer bank accounts | A customer's Odoo contact can have several bank accounts. They are optional and maintained with the contact, not copied into each request or sample. For a document that prints customer bank details, omit them when the customer has no account, preselect the account when there is exactly one, and require the document preparer to select one when there are several before issuing it. The document keeps the details printed at issue; later contact changes never rewrite it. Documents that do not print those details need neither an account selection nor a snapshot. Fax is outside the scope. |
| Test request | A test request groups at least one sample of one customer, each with at least one sample test. Confirming an order creates the request and its expected samples and sample tests from the accepted selections and sampling requirements. Sample delivery staff adjust them to the actual collection. The request carries the request details Sales confirmed with the customer when sending the quotation ([Sales, Quotation](../ecommerce_module/features/sales.md#2-quotation-us-s05-to-us-s10-us-s21-us-s22-us-s27)): the party its report names, the purpose of the testing, whether untested material is returned, the report language, how and to which address the report is delivered, the number of printed copies and the customer's note. Starting a postal delivery offers that address. With E-commerce, a test request cannot be created without an order. Without E-commerce they create the request, samples and selected ways directly. |
| Lab code          | Each sample gets a unique lab code (mã PTN) from a sequence, such as PTN.26.11.0001, numbered again each month. Testers see only the lab code, never the customer or the customer's name for the sample: only people who can read test requests see those. |
| Sample details    | A sample has the customer's name for it, its sample type, its physical state (solid, liquid, gas or semi-solid), and its form and container as text. It can name the [location](features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45) it was taken from, such as a sampling point. |
| Regulation | Comparison with a regulation such as QCVN is optional. The main flow tests by the selected method, such as a TCVN, and returns measured results. A regulation defines comparison requirements and may refer to several testing standards; it is not a testing method. Only the parameters for which comparison is requested are assessed. |
| Sample test | One way of testing applied to one sample, with its due date and how many times a package includes it. The way is required from creation and determines the parameter. The customer or Sales selects it before quotation acceptance, otherwise the default for that parameter and sample type is used. The customer sees only its parameter and method. A different method needs a revised quotation and customer agreement; outsourcing to a subcontracted way with the same parameter and method is internal. |

## Lifecycles

Each document keeps its own status. Before cancelling a test request on the web, staff see its samples and their current statuses. Tasks keep their own generic lifecycle ([SH-10](../shared.md#sh-10-tasks-and-to-do-list)). Cancelled tests and cancelled or rejected samples do not count toward sample or test-request progress.

### Test request

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> confirmed: its order is confirmed; without E-commerce, staff confirm it
    confirmed --> sample_received: first sample received
    sample_received --> testing: first sample test started
    testing --> awaiting_approval: every remaining test has its reported result sent for approval
    awaiting_approval --> testing: a reported result is rejected or withdrawn
    awaiting_approval --> completed: every result approved
    testing --> completed: the remaining tests are approved when one is cancelled
    completed --> reported: report issued
    reported --> delivered: the delivery of its current report is recorded
    delivered --> reported: a replacement report is issued, or the delivery is revoked
    completed --> awaiting_approval: the lab head sends results back
    draft --> cancelled
    confirmed --> cancelled
    sample_received --> cancelled
    testing --> cancelled
```

- With E-commerce, every test request comes from an order Sales confirmed; creating one without an order is refused for every role, and the list of test requests offers no way to create one. An order is confirmed only once any requested advance is verified in full (or accepted on credit by a customer allowed credit), and confirming it has the system confirm the request; nobody confirms it by hand. The order keeps its own payment and credit status (`on_credit`, `payment_badge_status`), while the test request tracks only laboratory work (`draft`, `confirmed`, `sample_received`, `testing`, `awaiting_approval`, `completed`, `reported`, `delivered`, `cancelled`). Sample intake enforces any payment hold from the order; the order's balance payment request holds back neither sample collection nor testing once the advance is verified, and its issued report reaches the customer only once the order is paid in full (or immediately for a customer on credit).
- Without E-commerce, staff holding the permission `test_request.create.all` create a test request directly with its samples and selected ways, and confirm it.
- Standalone test requests compute their `Priority Order` flag automatically from `requested_date < standard_return_date` (`turnaround_days` from their testing ways), and requests created from an order carry the order's accepted priority decision. Order lists and test requests display a distinct priority badge, an order form shows its priority request card, or Priority among its statuses once accepted, and priority work sorts first.
- The samples of a confirmed test request can be received once any order payment hold is cleared; receiving a sample of a draft request is refused.
- A test request's code never changes once it is created, since its sample labels print it. Its customer and request date change only while it is a draft without an order; an order's customer changes only through a revised quotation.

### Sample

```mermaid
stateDiagram-v2
    [*] --> expected
    expected --> collecting: staff start its collection at the customer's site
    collecting --> received: staff confirm the sample has arrived at the laboratory
    expected --> received: sample brought to the laboratory and received in good condition
    expected --> rejected: unusable on arrival
    collecting --> rejected: unusable at collection
    expected --> on_hold: insufficient on arrival
    collecting --> on_hold: insufficient at collection
    on_hold --> received: more sample collected
    on_hold --> testing: collected again after a failed subcontract delivery, its tests already started
    received --> in_department: the first department records its receipt
    received --> on_hold: delivery to a subcontractor failed
    in_department --> on_hold: delivery to a subcontractor failed
    testing --> on_hold: delivery to a subcontractor failed
    in_department --> testing: first sample test started
    testing --> awaiting_approval: every remaining test has its reported result sent for approval
    awaiting_approval --> testing: a reported result is rejected or withdrawn
    awaiting_approval --> completed: every result approved
    testing --> completed: the remaining tests are approved when one is cancelled
    completed --> reported: report issued
    completed --> awaiting_approval: the lab head sends one of its results back
    reported --> retained: kept after testing
    reported --> disposed: not kept
    retained --> disposed: retention period over
    retained --> returned: returned to the customer after the retention period
    cancelled --> disposed: request cancelled
    expected --> cancelled
    collecting --> cancelled
    received --> cancelled
    in_department --> cancelled
    testing --> cancelled
    on_hold --> cancelled
```

- A sample is `collecting` (đang đi lấy mẫu tại khách hàng) only when it is collected at the customer's site, `received` (đã về đến đơn vị) while it waits in the laboratory's central store, and `in_department` (phòng ban đã nhận) once a department that tests it holds it.

### Sample test

```mermaid
stateDiagram-v2
    [*] --> waiting
    waiting --> assigned: assigned to a person
    assigned --> waiting: put back in the department queue
    waiting --> outsourced: sent to a subcontractor once the laboratory holds its sample
    assigned --> outsourced: sent to a subcontractor once the laboratory holds its sample
    testing --> outsourced: sent to a subcontractor before any result
    assigned --> testing: test started
    waiting --> testing: test started before it is assigned
    testing --> result_entered: result entered and sent for approval
    outsourced --> result_entered: outsourced result entered for approval
    result_entered --> outsourced: outsourced result rejected or withdrawn
    result_entered --> testing: result rejected or withdrawn
    result_entered --> approved: result approved
    approved --> result_entered: the lab head sends its result back
    waiting --> cancelled
    assigned --> cancelled
    testing --> cancelled
    outsourced --> cancelled
    result_entered --> cancelled
```

### Test report

```mermaid
stateDiagram-v2
    [*] --> draft: every sample test of the request approved or cancelled
    draft --> signing: a level of a longer chain signs
    draft --> issued: the last level signs and the PDF is stored
    signing --> issued: the last level signs and the PDF is stored
    signing --> draft: withdrawal, rejection or result correction
    draft --> pending_signing: the last level signs and digital signing fails
    signing --> pending_signing: the last level signs and digital signing fails
    pending_signing --> issued: a retry stores the digitally signed PDF
    pending_signing --> issued: the lab head issues it with their signing code
    pending_signing --> draft: withdrawal or result correction
    pending_signing --> signing: withdrawal of the last level of a longer chain
    issued --> delivered: its delivery is recorded
    delivered --> issued: the person who recorded the delivery revokes it
    issued --> replaced: the signed replacement is issued
    delivered --> replaced: the signed replacement is issued
```

- A rejected report stays in draft until the results sent back are approved again; the lab head then reviews it again in the same signing task. This also applies to replacement reports whose request is already reported or sent.
- A report is sent to the customer (`delivered`) once its delivery is recorded, whatever the delivery method; a download in the customer portal does not change it. Its test request is sent to the customer with it. The person who recorded the delivery can revoke it, returning the report to issued and the request to reported, until a change request is raised on the report or its replacement is issued; an email delivery cannot be revoked. Issuing a replacement marks the sent report replaced and returns the request to reported until the replacement's own delivery is recorded.

## Reception

| Rule            | Description                                                                                                                          |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| Receipt         | When a sample in good condition arrives, the laboratory records when and by whom it was received, the number of physical samples received and their packaging, its condition note and where it is stored. An unusable sample is rejected and an insufficient one is put on hold before receipt. A sample whose delivery to a subcontractor failed keeps its lab code and sample tests and is on hold until it is collected again. |
| Collection trip | A sample collected at the customer's site is `collecting` from the moment sample delivery staff start its collection task. At the site they record its physical state, the number of physical samples and their packaging, its condition and its photos, and the customer signs the handover record. Back at the laboratory they confirm the arrival, which receives the sample with what the signed record holds and the storage place they enter, without asking for those details again, and ends the trip. A trip on which the customer hands nothing over ends as a failed collection with its reason, and its samples wait for another collection. A sample the customer brings to the laboratory is received at the counter and is never `collecting`. |
| Central store | A received sample waits in the laboratory's central store, a storage place staff may name on the sample, until it is handed over to its departments. The system keeps no stock of samples. |
| Label           | Each sample has a label printed by sample delivery staff, showing its lab code, its test request's code, the date results are due and a QR code of the lab code. It never shows the customer or the customer's name for the sample. A split sample also has a label for each portion, with a QR code of the portion's code and the portion's department. A label is printed only for a received sample. Label Printed At records its first print and does not change when the label is reprinted. |
| Portions | The laboratory splits a sample, not collection: a sample whose tests need more than one portion is split when its label is first printed, into one portion (phần mẫu) for each department that tests it and each sampling group its testing methods form there, sized by those methods' sampling requirements. Each portion has a code and a label of its own and lists the tests it is for; the sample's tests, results and report stay the sample's. See [Receiving samples](features/sample-delivery-staff.md#2-receiving-samples-us-sd07-to-us-sd12-us-sd19-us-sd21). |
| Identification QR | Sample identification and handover use the sample QR only. Test requests and handover documents do not have separate identification QR codes. |
| Photos | Sample delivery staff attach sample photos when collecting or receiving it, through the web interface or with the phone's camera in Medilab Mobile. Photos are shown only wherever the customer's sample name is shown, so testers never see them. |
| Handover record | Each collection or handover records the staff member, appointment, collection time, actual samples and their packaging, conditions, differences from the order, the customer's confirmation signature and the receiving staff member's signature. Before signing, the customer is shown the record as the PDF that will be issued. A request may have several collections. The signed PDF is emailed to the customer. A signed record is never edited; a correction is a new record and the old one is kept. |
| Expected samples | An order has as many samples of a sample type as the largest quantity of its order lines on it, a package counting its own quantity, and a line ordered in a quantity of k is tested on the first k of them. For each sample, the testing methods of the ways chosen for its tests, a package's parameters included, each count once. Methods with the same container type and preservation condition form one sampling group and their required amounts add; amounts in different units are shown apart, not converted. A sample expects one physical sample for each of its sampling groups. A method without a sampling requirement for the sample type forms no group and is listed as having none. Show each sample's expected count, containers and amounts when ordering. Sending a quotation keeps its expected samples, so later catalog changes do not rewrite them; confirming the order copies the accepted quotation's onto the samples of the test request. Collection staff adjust the expected samples to the actual handover for customer confirmation. |
| Collection differences | When fewer samples arrive, Sales waits for another collection or cancels the missing part. Collection staff record the actual handover, including extra samples; testing stays within the agreed scope, so they add no test and change no order. |
| Returning samples | What is not tested stays with the sample and is returned only when the customer asks, at the counter when they collect the report in person or at a separate pickup; a retained sample is returned only after its retention period. Returning extra samples is recorded on the sample with what, when, by whom and to whom, and does not change its state. Returning a retained sample after its retention period ends it as returned instead of disposed. What nobody asks for is disposed of with the sample under its retention rules. See [Returning samples](features/sample-delivery-staff.md#5-returning-samples-us-sd15). |
| Rejection       | A sample that cannot be tested on arrival is rejected with its condition note.                                                         |
| Insufficient    | A sample that arrives insufficient is put on hold and reported to the head of department, who asks for it to be collected again from a Recollection request task (Yêu cầu lấy lại mẫu) the system gives the head of each department testing it, due 24 hours later; a failed delivery to a subcontractor gives one to the heads of the departments of its tests. Asking marks the task done; the sample arriving again or being cancelled cancels it. The request schedules a sample collection task for sample delivery staff. The sample goes back to received when more sample arrives. |
| Retention       | Whether a sample is retained and for how many days follows its sample type. A retained sample is kept until the report date plus that period. A request or sample cannot override the retention flag, period or calculated end date. |
| Disposal        | A tester disposes of a sample that is not kept, whose retention period is over, or whose request was cancelled. Disposal records when, by whom and how; the method is the one entered on the sample, or else its sample type's disposal method, and is required. Disposal cannot be undone. Every day, each sample waiting for disposal and not disposed of yet gets one Sample retention task (Lưu mẫu) in the queue of the department that keeps it, the first it was handed over to or else one that tests it, or else of the department of the person who received it: a kept sample once its retention ends within the reminder days, a system parameter (7 by default), or has ended, due on its last day of retention; a reported sample that is not kept, and a cancelled sample that reached the laboratory, due 24 hours later. Disposing of the sample does the task; returning a retained sample cancels it. |
| Handover to departments | Receiving a sample hands it to nobody. Sample delivery staff hand a labelled, received sample over to a department that tests it (bàn giao tới phòng ban), one handover per department, so a sample tested by two departments has two; a portion's label hands its sample over only to the portion's department. A handover is `delivering` until a person of that department records receipt time and recipient by scanning the label, through the web interface or Medilab Mobile, or with **Receive** on the handover, which makes it `received` and ends sample reception for the department; a person outside the department is refused. On the web, after **Confirm Handover** the handover dialog stays open on the handovers it made and shows each one's status, then when and by whom it was received, as the departments scan the labels; it closes by itself once all are received. Receiving samples gives the person who received them a task to hand them over, and each handover gives its department a task to receive the sample, cancelled once the sample, or every test of it the department does, is cancelled. |

## Results

| Rule            | Description                                                                                                                       |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Results | A sample test can have several results over time: a rejected or interrupted result stays on record, and a retest adds a new result with its own booking. The system does not count or limit retests. A result measured in the laboratory has one booking; an outsourced result belongs to its sample test, which a subcontract dispatch sends to the subcontractor. One result per sample test is reported: the latest entered, and only it is sent for approval. A new result may be entered for a received sample while its test is assigned or testing, not while its reported result awaits approval. Only the person its testing task is assigned to, by claiming it or by the head's assignment, enters a result measured in the laboratory. |
| Value | A result copies the result unit, LOD and LOQ from the way's configuration for the sample type when created. A way of testing gives quantitative or descriptive results. A quantitative result has one of three kinds: a measured value (số đo), below LOQ (dưới ngưỡng định lượng) or not detected (không phát hiện); a descriptive result is a description (mô tả), and no other result is typed as text. The tester types the number read, an exact decimal number with the configured display precision; the system suggests the kind from the copied LOD and LOQ, not detected below the LOD, below LOQ under the LOQ and a measured value otherwise, so with no LOD only below LOQ is suggested, and the tester may choose another kind, also not detected without a number. Below LOQ needs an LOQ. The printed text is written by the system, never typed: for a measured value, the value with the decimals of the way of testing, or with the decimals it was typed with when it has more, so a typed digit is never rounded away; "<" with the copied LOQ and unit below the LOQ, such as "< 3 µg/L", and for not detected "KPH (LOD = 1 µg/L)" in Vietnamese and "ND (LOD = 1 µg/L)" in English with the copied LOD and unit, or "KPH" and "ND" when the way states no LOD. The number typed is kept with every kind. A new result has no value until it is entered, which is not zero, and a result that is neither a measured number, below LOQ, not detected nor a description is not sent for approval. A measured value is never negative unless its way of testing allows negative values, such as a redox potential or a temperature in °C. Later catalog edits do not change the snapshot. Never substitute zero or infer a pass. |
| Limit copy | For requested comparison, copy the regulation reference, limit, unit and clause for the exact parameter and sample type when the result is created. Missing limits remain visibly missing. Later catalog edits do not change snapshots. Comparison-unit conversion follows [Catalog](features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45) and retains the original measurement. |
| Versions        | A change request on a result whose process is completed creates a new version that replaces it. The signed version stays unchanged and is marked as replaced. |
| Measurement | The booking supplies the performing person, time and machine when required. An outsourced result has no booking: it belongs to its sample test, which a subcontract dispatch sends, and retains the subcontractor's report. Entering one result does not finish the other bookings sharing its machine interval. |
| Entered by      | Each result records who entered it. The results of an outsourced test are entered by the subcontractor, whose people sign in to the system, or by a lab QA, once its dispatch is received. The subcontractor's result comes first: while a result the subcontractor entered waits for approval, a lab QA cannot enter another one for the test. A subcontractor's result goes to approval when entered; a lab QA sends the results they enter like their own. |
| Sanity check    | Before a numeric result is sent for approval, it is compared with the approved results of the same parameter, way of testing and sample type, whoever the customer. When there are enough of them, 10 by default, and the value is more than 3 standard deviations from their mean, or the value is within 10% of the regulation limit or outside it, the tester is warned with the reason and may still send it, though a value outside the limit is never sent as a pass. The warning is kept on the result and shown to the approver. The minimum count, the spread and the margin are [system parameters](../shared.md#sh-03-configuration-through-settings-and-system-parameters). A result below LOQ, not detected or described is not checked. |
| Conclusion | Without a requested regulation comparison, no pass/fail conclusion is required. For each comparison the tester, or the Head of Department before approving a result entered by a subcontractor, assesses pass, fail or insufficient basis, including text and below-LOD/LOQ results. Any assessed failure makes the sample fail within the assessed scope. It passes within the requested scope only when all required comparisons are complete and pass. With no failure but a missing limit or unresolved assessment, the conclusion is insufficient basis. Parameters outside the requested comparison scope do not need a conclusion. |
| Result approval | The Head of Department approves the department's results and may approve results they entered, including when they are its only result signer. Other entrants cannot approve their own results. Approval is an explicit signing action, not an effect of entering a result; sending a result tells the head of the department that tested it. Sending a result tested in the laboratory also creates a Result approval task (Phê duyệt kết quả) in the queue of that department and assigns it to the department's head when they may approve the result, or else to the only person of the department who may (due 24 hours later, done when the result is approved or rejected, cancelled when the tester withdraws it); the Lab Head's report rejection creates a new one for each result it sends back. A result belongs to the department of its test's latest testing task. A test without one, such as a test outsourced before a department received its sample, belongs to the department of the way of testing the customer accepted, or else of its parameter's default in-house way on the sample's type, or else of the in-house way the Lab Head routed it to, which is also the department its sample is handed over to; the head of that department approves its result. A result whose test none of these gives a department, such as one accepted on a subcontracted way of a parameter the laboratory never tests in-house, is approved by the Lab Head, who belongs to every department. The Lab Head reviews the approved results when signing the report. |
| Final decision | The tester may withdraw a sent result until its approver acts. Approval or rejection by the Head of Department completes its process and cannot be withdrawn, except that the Lab Head's rejection of an unissued report withdraws the approvals of the results it names; after issue, a change request is needed. A rejected result stays on record with its review; a retest adds a new result. Rejection tells the entrant why and opens a new testing task for the same sample test, assigned to the tester who held the last one. The Lab Head's report rejection can send approved results back. |
| Progress        | Entering the first result, or starting a booking, starts the test, its sample and its test request; starting a testing task starts its scheduled booking; outsourcing a test starts its sample and its test request. A sample waits for approval once each of its remaining tests has its reported result sent, and is completed once each is approved; its test request follows its samples the same way. Cancelled tests, and cancelled or rejected samples, do not count. |
| Cancelling      | The head of department can cancel a sample test of their department that has no approved result, with a reason, such as the parameter cannot be tested on the sample: a person of the department the test belongs to, as for result approval, who may edit sample tests. Only a waiting, assigned or testing test can be cancelled. Cancel its testing task and end only its own booking, without cancelling other sample tests or releasing the bookings that share its machine interval. A cancelled test is left out of the report; its reason stays on the test request. |
| No deletion     | A result cannot be deleted, and neither can the sample test, sample or test request it belongs to. |

## Reports and change requests

| Rule            | Description                                                                                                                       |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Test report     | A test request has one test report covering all its samples, issued in Vietnamese, English or both side by side. Its headings and its approvers' level names print in the report's language, both side by side on a bilingual report. Samples have no sign-off of their own: once a sample's results are approved, the next signature is the lab head's on the report. After its approval chain completes, digitally sign the prepared PDF when signing is on, store it, then issue the report with its reserved number ([SH-04](../shared.md#sh-04-signatures-and-digital-signing)). With signing off, store the approved prepared PDF and issue it without a digital signature. With signing on, the lab head signs without an authenticator code; only when VNPT SmartCA fails do they give their code, and the report is then issued as with signing off ([Digital signing](../../specs/digital-signing.md#signing-code-fallback)). |
| Draft           | When every sample test of a request is approved or cancelled, the system creates the draft report and a Report signing task (Ký phiếu kết quả) for the lab head, due 24 hours later and done once the report is issued. |
| Report number | The report number is the number of the letter the report goes out under (số công văn): five digits, a dot, the year and month of its reservation, then `/KQ-` and the laboratory's document code, such as `00001.2612/KQ-VTT`. The digits count the reports of the year and start again at 00001 each January. The system reserves it when the PDF is prepared; nobody takes or types one. The head of the report prints it as its number (Số/No) beside the test request's code (Mã số/Code). A replacement report takes a new number, and under it prints the number of the report it replaces, when that was issued and the reason of the change request. Its issue tells the customer the report is revised and the earlier one is no longer valid. |
| Verification QR | Every report PDF prints, on its first page beside the number, a QR code of the report's own address on the public verification page, with digital signing on or off. Anyone who scans it sees the report's number, issue date and status, issued also for a report sent to the customer, and the issued PDF as stored. Once the Lab Head approves a change request on the report, the page warns that the report is being corrected under that change request, naming its code, and that a replacement will be issued; once the replacement is issued, it warns that the report was replaced and gives the replacement's number. See [Digital signing](../../specs/digital-signing.md#verification). |
| Templates and authoring | ONLYOFFICE is optional. With it, administrators maintain versioned DOCX templates for Vietnamese, English and bilingual reports, and the system fills the report from an available template version and approved business data and prepares its read-only PDF. Without it, the system renders the read-only PDF with its built-in report. Nobody edits the report. Its explanatory text comes from the template and the remarks of the approved results; measured results, units, limits, comparison basis and approvers remain controlled by the business records. With ONLYOFFICE, the Lab Head may choose another available template version. See [Test reports](../../specs/test-reports.md). |
| Prepared PDF | Before signing, finish and confirm the draft's saves, validate its business data and prepare the PDF for review. Stale sources block preparation and signing. Approval binds the saved draft, template, data snapshot, result versions and PDF. A changed draft needs fresh review; signatures must first be withdrawn in the permitted order. Digital signing uses the prepared PDF, without regenerating it from a later template or file save. |
| Report files | DOCX drafts are internal working files. Customers receive the issued PDF, digitally signed when signing is on. Issued files and their source versions stay unchanged; a correction uses the change-request and replacement-report process. |
| Content | The report identifies the customer, request, receipt and issue dates, report number, samples and lab codes. For each sample, print its sample type, its test type as the groups of its reported parameters, samples received with their packaging and condition, recorded analysis start and end dates, and report-relevant request or sample notes when provided. The result table prints parameter, measured result, unit and method. Comparison limits and conclusions appear only for the requested regulation scope, with wording limited to that scope and insufficient basis where applicable. Beside a sample's conclusion, print its basis, each compared regulation with the document that issued it and the clauses that set its limits, and the decision rule: a result passes when its measured value is within the limit, without taking measurement uncertainty into account. Below-LOD/LOQ text prints the snapshot threshold and unit. Print the actual result approvers, including a Head of Department who approved their own result, and the report signer; tester signatures stay internal. Cancelled tests are excluded. |
| Rejection       | The lab head can reject a report with a reason, naming the results to check again. Those results go back to their head of department's approval: their approvals are withdrawn while the signatures that sent them stand, the head is told the reason, and their sample tests, samples and request wait for approval again. The head approves each again, or rejects it to the tester, whose retest follows WF-04 Result entry and approval. The report waits until they are approved again; the lab head then reviews its new PDF in the same signing task. |
| Pending digital signing | A signing failure preserves the approvals and leaves the report unissued while signing is retried. It cannot be delivered or downloaded by the customer, sends no release notification and does not replace an earlier report. The lab head may instead issue it with their signing code, without a digital signature, unless the certificate holder refused the signing in the VNPT SmartCA app. Its signing task stays open in the lab head's to-do list until the report is issued, by a retry or with the signing code; a withdrawn approval keeps it for the next signature. |
| Delivery        | The test request records the report language (Vietnamese, English or bilingual, bilingual by default; a change reaches a draft report, whose PDF is prepared again, while a report in signing keeps its language), how the report is delivered (in person by default, by post, by email or another way with a note) and the contact who receives it. Issuance follows storage of the approved PDF, digitally signed when signing is on. Only then are customers notified, on the order and to its contact when the request came from an order, and the issued PDF is available for delivery and customer-portal download. Issuing gives Sales a task to start the delivery; with E-commerce only Sales starts it, choosing the method and recipient, and without E-commerce the staff who may deliver reports start it. An e-mail delivery is sent when it is started; sample delivery staff confirm who collected a report in person and when, and claim the posting task of a postal delivery and confirm when it was posted. Recording a delivery marks the report and its request sent to the customer. The person who recorded a delivery can revoke it until someone builds on it. See [Delivering reports](features/sample-delivery-staff.md#4-delivering-reports-us-sd14-us-sd20). |
| Change request  | A change to a document whose process is completed is a change request: what to change, why, who asked and when. Anyone who can edit that type of document can raise one on an approved result, and anyone who can deliver reports on an issued or sent report; the salesperson of a customer's support request about an order raises one on that order's report. A rejected result is corrected by a retest, and a rejected correction by another change request, since a reported sample takes no retest. A version has one open change request at a time, so **Request a Change** shows on it only while none is open. It is signed through the change-request chain of the document's type ([SH-07](../shared.md#sh-07-signed-documents-are-locked)); approval or rejection is final, and the requester is notified of either. |
| Approval task | Raising a change request, also the report change request a correction of a printed result creates or links, creates a Change request approval task (Duyệt yêu cầu thay đổi) in the queue of the role of the chain level that signs next, the Lab Head for a test result or a test report, and assigns it to the Lab Head when only one person holds that role (due 24 hours later, done when the request is approved or rejected). Each signature moves the task to the role of the next level, and a withdrawn signature moves it back to the role of the level that signs next again. The task opens the change request at its signing action and belongs to the test request of the document to change ([SH-10](../shared.md#sh-10-tasks-and-to-do-list)); on Medilab Mobile it opens the change request's signing screen. |
| New version | Approving a result change request creates a new unsigned result version, preserves the previous signed version and queues correction and approval in its department. A report correction creates a replacement draft only after its required approvals and all corrected results are approved. The Lab Head signs it through a new signing task before it is issued with a new number. Only then is the old report marked replaced; its original file and history remain available, and the portal offers the replacement. |
| Linked result correction | A correction to a result included in an issued report automatically creates or links that report's change request, reusing an open request for the version. Approving the result alone never issues a report. Notify the customer only when the replacement is issued with its stored PDF, digitally signed when signing is on. |
| Correction during signing | A result correction may be proposed while its report, initial or replacement, waits for signature. Proposing it stops pending signing and returns the report to draft, withdrawing signatures in the permitted order; the report cannot be signed or issued while the correction waits for its decision, and a rejected correction gives it a new Lab Head signing task. Approved results still require their own change request. After every corrected result is approved, rebuild the draft and create a new Lab Head signing task for both initial and replacement reports. An old signing task cannot sign stale content. |
| Regulation validity | Check the selected regulation at sample receipt and before report issue. Expiry during testing does not stop testing or silently switch the regulation. Before issuing a report with a regulation conclusion, the Lab Head confirms its applicable basis. Sales obtains customer agreement if the agreed comparison scope must change. |
| Changing the regulation | An explicit change of the sample's regulation re-evaluates the affected results. On unsigned results, confirm copying the new applicable limits and clear previous conclusions and comparison conversions. Withdraw signatures first where permitted; a completed result or issued report requires change requests and new versions. Keep raw measurements, way of testing and LOD/LOQ snapshots. The change alone never starts a retest; professional assessment determines whether one is needed. |

## Signing

Signing follows [Approval and signing chain](../../business/approval-and-signing-chain.md) and [SH-04](../shared.md#sh-04-signatures-and-digital-signing).

| Rule            | Description                                                                                                                       |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Approval chain  | Each document type, such as test result, has one chain of levels for signing it and one for change requests on it, each signed in order. Each level names the role that signs it, whether the signer must belong to the department that did the work, and whether the level can reject. |
| Signature       | A signature records the document and its version, the level, the signer and, as they were at signing, the signer's name, role and level name. A rejection records its reason. |
| Withdrawal      | A withdrawn signature is kept with the time it was withdrawn; signature records are never deleted.                               |
| People          | A person is someone who works for the laboratory, maintained by the administrator. Their details are their contact; if they sign in, they have an Odoo user. |
| Permissions     | A permission is an action on a document type (read, create, edit, archive, delete, sign or invoice) on every record, only those of the person's department or only those of the person's team. |
| Roles           | A role is a set of permissions the administrator defines. A person holds roles and can also be given permissions directly; they have every permission of their roles plus their own. |
| Enforcement     | Permissions are enforced in the API and in the interface: a person does not see menus, records, fields or buttons for what they are not allowed to do. |
| Global rules    | Some rules hold for everyone whatever their permissions, such as a signed document not being edited, archived or deleted. See [Security](../../security/readme.md). |
| Signing levels  | Each approval level names the role that signs it. |

## Testing work and scheduling

Testing work follows [SH-10](../shared.md#sh-10-tasks-and-to-do-list) tasks and [SH-11](../shared.md#sh-11-schedules-and-reminders) schedules. How the plan places bookings, shares machines and handles revisions is designed in [Scheduling](../../specs/scheduling.md).

```mermaid
flowchart LR
    received[Sample received] --> queue[Department testing queue]
    queue --> assign[Authorized tester claims or head assigns]
    received --> plan[Plan proposes a booking in priority order]
    plan --> accept[Feasible booking reserved for the tester]
    assign --> accept
    plan -->|no slot before the internal due date| risk[Flag at risk and notify the head]
    risk --> sales[Sales agrees a changed date or revised quotation with customer]
    accept --> test[Measure and enter the result]
    test --> submit[Submit the result; testing task done]
    submit --> approve[Head of Department approves or rejects]
    approve -->|rejected| test
```

| Rule               | Description                                                                                                                                     |
| ------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Testing tasks      | When the department that does the work scans a sample's label, the system creates a testing task for each of the sample's tests it does and puts it in the department's queue, once. A sample test has one open testing task at a time, so only one tester claims its work. A test the customer accepted on a subcontracted way goes to the department of its parameter's default in-house way, which outsources it. Outsourcing a test ends its open testing task, as cancelling does, and the test stays in that department; a testing task of an outsourced test cannot be started. A test outsourced before a department received its sample never has a testing task, and belongs to the department that [result approval](#results) names. |
| Assignment | Testing tasks queue by department, not by team. The Head of Department assigns a single task or all of a sample's tasks in that department to an authorized tester, or each of the sample's tasks to a tester of its own; authorized testers may claim unassigned tasks. A testing task stays in the department of its way of testing. Lab Head maintains the person-to-parameter authorization list, without start or end dates. Reassignment needs a reason. Scheduling checks membership of this list. |
| Due date | The test request carries the customer's requested date and the expected return date; only Sales changes it, with the customer's agreement. The customer never sees an internal due date. Each sample test's internal due date is that date minus a configurable safety margin (2 days by default), at the end of the company-local day, and is met when its result is submitted. A margin change does not rewrite existing due dates. |
| Method steps       | The person running a test sees the steps of the testing method of its way of testing, or, before a way is chosen, of the method its booking books, and without a booking of its sample type's default way, each with its number, how long it takes, what to do and its note. The steps are the same for the whole laboratory. The tester ticks each step as done with one click, or entering a result ticks them all, and the system keeps who did it and when. |
| Booking | A booking schedules one sample test, its sample, parameter and agreed way of testing, for one authorized tester and one interval, on a machine only when the way needs one, and reserves every bookable location its steps name. Scheduling does not choose another way. A sample test can be booked only once its sample is received by its department, is not held for the customer's agreement and is not cancelled. |
| Duration | The machine-and-method link gives the booking duration, which covers preparation, measurement and time to repeat a failed measurement. A way needing no machine has its own duration and capacity, default capacity 1. Durations round up to 15-minute slots. The system does not count or limit measurement attempts. |
| Sharing a machine | Bookings may share a machine for exactly the same interval when their ways use the same testing method on that machine, up to the capacity of the machine-and-method link, counted in samples and 1 by default. Several parameters of one sample measured together take one place, so an ICP-MS measuring three metals on 20 samples in one load holds 60 bookings in 20 places. Nothing joins a machine once its interval has started. |
| Releasing the machine | A booking holds its machine until the tester submits its result or marks the measurement finished, whichever comes first, which frees the machine early. When the booking's end passes without either, the machine is free again unless its tester or Head of Department asks to keep it, and both are notified; nothing moves by itself. |
| Plan | Each department has a proposed plan: the system places every received, not-started sample test in a proposed booking, one at a time in priority order, each in the earliest interval where every required resource is free. A proposed booking reserves nothing; the head approves it, which notifies the tester and reserves its tester, machine and locations together, or nothing when any is taken. The plan is recalculated when work arrives, a booking changes, a resource becomes unavailable, a machine is added, linked to a method, changes capacity or is calibrated or serviced, or a customer date changes. |
| Priority | Priority has three classes: urgent, for an accepted priority order or a test its tester or head marked urgent with a reason; due soon, within a configurable threshold of 24 hours; and normal. Within a class, the earlier expected return date goes first, then the earlier arrival. |
| No overlap | A tester or bookable location cannot have overlapping reservations or unavailable intervals, and a machine's bookings overlap only when they share its interval. A machine needs valid calibration and must be in use; a booking cannot end after its calibration validity, and never-calibrated, expired-calibration, under-repair and retired machines get no bookings. Planned maintenance reserves machine time; overdue maintenance blocks new bookings until completed. |
| Suggest outsourcing | When no feasible resource slot can meet the due date, show subcontracted ways with the same parameter and method, with their turnaround. Outsourcing is internal: the customer is neither told nor asked. A subcontractor with another method is not suggested; a different method needs Sales to obtain customer agreement through a revised quotation, and while Sales waits for it the sample test is flagged at risk and keeps its accepted way. Never substitute a method silently. |
| Full schedule | A test without a slot by its due date shows its bottleneck: no usable machine, the machine schedule full, a room unavailable or the testers' hours full. The Head of Department may plan OverTime for it, whoever maintains machines and the Lab Head may add a machine, and the Lab Head may preempt a lower-priority booking for urgent work ([Bottlenecks](../../specs/scheduling.md#bottlenecks)). |
| Machine unavailable | Not-started bookings affected by machine downtime or lost calibration validity return to the plan and are replanned on another machine linked to the same method. If none is available they stay unplaced, and the tester and Head of Department are notified. A machine that breaks down or loses calibration during a booking ends that booking: the data recorded so far is kept as an interrupted result, and the head assesses it as usable, needing a retest or needing more sample, from an Interrupted result assessment task (Đánh giá kết quả bị gián đoạn) in the department's queue, given straight to its head and due 24 hours later. A retest is a new result with a new booking. |
| Locations          | A step of a testing method can name the [location](features/admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45) where it is done, such as a fume hood or a water point. A sample can name the location it was taken from. The person running a test sees the locations of its steps and of its sample, on the testing task, the schedule, the to-do list and the timeline of their day, and opens it on its parent location's map. A bookable location, such as a shared room, is booked on the calendar ([SH-11](../shared.md#sh-11-schedules-and-reminders)), by people or by the scheduler for a step done in it. |
| Rooms | Reserve every bookable step location for its rounded step interval, in step order from the booking start, alongside the tester and a machine only when needed. A booking is approved only when all required resources are available. Each location reservation is a calendar event on the tester's calendar and the location's schedule ([SH-11](../shared.md#sh-11-schedules-and-reminders)). Moving, rescheduling or cancelling the booking moves or cancels its location reservations; they cannot be moved or cancelled independently. A location may have unavailable intervals: reject overlapping new bookings, replan affected not-started bookings and notify the responsible people. |
| Approved leave | Read shifts and approved leave from the HR people source. Approved leave returns overlapping not-started bookings to the plan and their testing tasks to the department queue, and notifies the head. The head reassigns it or an authorized tester claims it; the system does not pick another person automatically. |
| Planned overtime | The Head of Department records planned OverTime for a tester, an outside-hours interval and a reason; a pre-created HR overtime shift is not required. The tester can then be booked in that interval. The scheduler never creates, moves or recalculates OverTime: moving or cancelling a booking leaves it for the head to change. OverTime extends only the tester's availability; machines and locations keep their own. Only planned overtime is recorded; actual-hours confirmation and payroll are outside scope. |
| Customer date change | When the expected return date cannot be met, propose the earliest feasible replacement. Sales obtains customer agreement before changing it and records old date, new date and confirmation. If declined, Sales handles a cancellation request for the unfulfillable part; do not cancel automatically or change the method. |
| Adjusting          | The person running a test, and the head of their department, can move or cancel its not-started booking; a cancelled slot goes back to the plan. A booking the head places or moves by hand is pinned: plan revisions do not move it and report a conflict instead. |
| Plan revisions | A recalculation that moves scheduled bookings, such as when urgent work needs a slot others hold, is a plan revision. It lists every moved booking with its new slot, internal due date and expected return date, and the head of each affected department approves the moves in their department. A move whose planned finish passes its internal due date would miss an expected return date: it is held back, and its booking keeps its slot, until Sales records the customer's agreement to a new date; the other moves are recalculated without it and can be applied. A running booking is never moved. |
| Changing a due date | Only the Head of Department, or the Lab Head in any department, changes the internal due date manually, with a reason. Preserve this override when the expected return date changes; recalculate only dates still automatic and report conflicts with overrides. An internal-only date change does not notify the customer. Sales informs the customer when the expected return date is affected or at risk. |
| Standard turnaround | Each way of testing has a standard turnaround: the working days its results take from sample receipt, counted on the company working calendar. A subcontracted way's turnaround covers transport and the subcontractor's processing. A request's turnaround is the longest of its accepted ways'; when no expected return date was agreed on the quotation, receiving the first sample fixes it at the receipt day plus the turnaround, or later when the laboratory's load leaves the request's tests to finish later. |
| Feasibility check | For a priority request, simulate the whole order as urgent work from the end of its expected pickup day, or from now once that has passed, one test for each way of each sample, using authorized people, required locations and machines when needed, after the urgent work the laboratory holds, and count a subcontracted way's turnaround from the same moment. The latest finish plus the safety margin in working days gives the earliest feasible date ([Feasibility check](../../specs/scheduling.md#feasibility-check)). A missing subcontract turnaround means the check cannot be completed. The check reserves or moves nothing. |
| Priority request   | When the customer asks for priority, the feasibility check tests the requested date as if its tests were urgent. It answers that the date can be met, can be met only by outsourcing named parameters, or cannot be met, with the earliest date it can. An accepted priority request marks the tests of its test request urgent when they are created. |
| Due date check | Use the company working calendar, public holidays, staff shifts and approved leave. The administrator keeps the public holidays on the company working calendar; one the administrator marked as a working day is accepted. A due date on a non-working day, automatic or changed by hand, is kept and reported. The check only reads: it simulates available resources and possible moves, shows feasibility, reasons and the earliest feasible date, and never reserves or moves bookings. The Head of Department may retain an infeasible internal due date with a reason and visible risk flag, by choosing to keep it at risk; it implies no reserved resources. |
| Deadline risk | A sample test is at risk when its planned finish is after its internal due date, when no free slot lets it finish by then, or when its booking overran. Notify its responsible tester and Head of Department initially, then include unresolved risks in a daily consolidated summary until resolved. Recheck on schedule changes and through a scheduled job. Overdue approvals are reminded through their signing tasks. Sales tells the customer only when the expected return date changes or is at risk. |
| Machine heads-up | Use three independent system settings, each defaulting to 7 days: before calibration, before maintenance and after a recorded repair. Warn when planning or starting within the applicable window. Warnings do not override blocked calibration, maintenance or unavailable-resource conditions. Returning a machine to in use after a repair requires a calibration or maintenance record dated after the repair. |
| Bookings as tasks  | A scheduled booking appears on the person's schedule and in their to-do list as part of their testing task, due at its start.                |
| Outsourcing | The Head of Department organizes dispatches for the selected subcontracted way. A test is sent to a subcontractor only once the laboratory holds its sample, from its receipt (received, in a department or in testing), not while it is expected, being collected or on hold; it may be sent before a department received the sample. A dispatch records subcontractor, sending date, due date, sample tests sent, carrier and subcontractor report. It is draft, sent, received or cancelled. The subcontractor's confirmation of receipt, or the head's for a subcontractor not using the portal, marks a sent dispatch received. A sample test has one non-cancelled dispatch; cancelling leaves its tests available for another dispatch, and a dispatch with results cannot be cancelled. A dispatch is sent when its carrier takes it; a draft or sent dispatch without results can be cancelled, as when its delivery fails. Cancelling a test request cancels its outsourced tests without an approved result: a draft dispatch drops them and is cancelled when left empty, and a sent dispatch shows them as cancelled. |

## Laboratory files

Laboratory files are the files the testing work produces and uses outside MediLab's forms: raw data from instruments, working spreadsheets, result files and report drafts. The Laboratory module keeps them the way an object store does: folders of files, each file a series of versions, with the bytes in an S3 bucket and only their description in the database. People work on the files in their own programs on the laboratory's computers through [Medilab Sync](applications/medilab-sync.md), browse and download them in the Documents menu of the back office, where a click on an Office file opens it in the browser editor, work with a sample's files from the form of each of its test results, and edit Office documents together in the browser. Medilab Sync reaches the module through its REST API.

| Rule            | Description |
| --------------- | ----------- |
| Folder          | A folder holds files under paths relative to it, such as `HPLC/run-01.csv`. It has an owner, a name unique for that owner, and members. It never stores where it lives on anyone's computer. |
| Sample folders  | A folder can belong to a sample, with a category: raw data, working documents, results or reports. The Lab Head and the people of a department that tests a sample create its folders from the sample; a person needs both the folder and the sample to use it, so testers still see only the lab code. Giving a person a testing task creates the raw-data and result folders its sample lacks, owned by the head of the task's department, or by the person when the department has no head who uses laboratory files, and makes the person a member; a person given the task later is added, and the earlier one stays a member. |
| Members         | The owner and the people they add can read and write the folder: see, download and upload its files and restore their versions. There is no read-only member. The owner and administrators add and remove members; only administrators change the owner, and the previous owner stays a member. |
| Sync rules      | A folder can limit which files are synced by name prefix, name pattern with `*`, or extension, with or without subfolders. With no rule every file is synced. |
| Versions        | Saving a changed file adds a version: a number that never changes, who saved it, from which device, when, its size and SHA-256 hash, and how it was made: synced, uploaded in the browser, restored, edited online, generated by MediLab, such as a report draft, or kept from a conflict. A version is never edited or deleted. The file's current version is the one people get. Two versions with the same content share the stored bytes. |
| Uploads         | A file is uploaded straight to the bucket in parts through short-lived signed addresses, never through Odoo, up to 5 GiB in parts of 16 MiB. The server checks the hash and size of the stored bytes before the version counts. An upload left unfinished expires and its parts are removed. |
| Conflicts       | An upload made from a version that is no longer the current one is kept as a conflict version, never written over the current one. The person chooses to keep their own file or take the server's; both versions stay in the history. |
| Result files    | A test result's form browses the files of its sample's raw-data, working and result folders like a drive. A member of a folder views its Word, Excel, PowerPoint and PDF files read-only in the browser viewer, previews its images and downloads its files there, opens Office files in the browser editor and uploads files chosen or dropped from the browser into it, straight to the bucket as Medilab Sync does. While the result is a draft, whoever may change it links the current version of a file to it, as what the result rests on, and removes a link; once the result is sent, its links no longer change. |
| Restore         | Restoring an earlier version adds a new current version with its content; history is never rewritten. |
| Raw data        | Raw-data files are evidence: each save adds a version, they are not edited online and they are not locked. |
| Results         | A test result measured on a machine names the version of a file of its sample's folders its measurement was saved in ([Tester](features/tester.md#2-results-us-t05-to-us-t09-us-t17-us-t18-us-t22)). A machine can require it before its results are sent. |
| Online editing  | Word, Excel and PowerPoint result and working files are edited together in the browser through ONLYOFFICE. One editing session is open per file; saving it adds a version. When the editing service is down, sync, download, history and restore keep working. |
| Report authoring | Controlled report drafts follow [Test reports](../../specs/test-reports.md), including report access, protected business data and freezing before signature. Issued report PDFs are read-only; membership of a file folder cannot bypass report permissions or reopen a frozen draft. |
| Locks           | A working, result or uncategorized file that is not an Office document can be locked by one person while they edit it, for 30 minutes unless renewed; the duration is a system parameter. Others cannot upload it meanwhile; an administrator can release a lock someone left. |
| Signing         | A version of a result file is approved by signing it through the approval chain of laboratory files ([SH-04](../shared.md#sh-04-signatures-and-digital-signing)). The signature belongs to that version and its hash; a newer version needs its own. |
| Devices         | Each computer signs in once with the person's MediLab login and gets its own key; the password is never stored on it. An administrator sees every device and revokes one, which stops it at once without removing the person's folder memberships. |
| Turning off     | An administrator can turn a folder off: nobody can upload to it, and its files can still be read and downloaded. |
| Archiving       | An archived folder keeps its files and versions until its retention date, worked out from a retention period that is a system parameter. After that date a daily job flags it and gives the administrators a Folder retention review task, due 24 hours later and done once an administrator approves the removal of its content. |
| Changes         | The API gives each device the changes to the current versions of a folder since the last change it saw, so every computer gets other people's new versions. Renaming and deleting are not passed between computers. |
| Audit           | Signing in and out of a device, uploads, conflicts, restores, downloads, online editing, locks, signatures, member changes and archiving are recorded in the [audit trail](../shared.md#sh-05-audit-trail). |

### Upload

```mermaid
stateDiagram-v2
    [*] --> prepared: upload asked for
    prepared --> uploading: first part sent
    prepared --> completed: the file already has this content
    uploading --> finalizing: every part sent
    finalizing --> completed: hash checked, new current version
    finalizing --> conflict: made from an older version
    prepared --> expired: not finished in time
    uploading --> expired: not finished in time
    prepared --> aborted: cancelled by the device
    uploading --> aborted: cancelled by the device
    finalizing --> failed: hash or size wrong
```

### Online editing session

```mermaid
stateDiagram-v2
    [*] --> open: a person opens the file online
    open --> saving: the editor saves
    saving --> committed: new version added
    saving --> conflict: the file changed meanwhile
    saving --> closed: the file already has this content
    open --> closed: everyone left without changes
    open --> expired: no activity for 12 hours
    saving --> expired: no activity for 12 hours
    expired --> committed: a save arrives later
    expired --> conflict: a save arrives later, the file changed meanwhile
    saving --> error: the editor's file cannot be read, or the editor can no longer write the file
```

### Lock

```mermaid
stateDiagram-v2
    [*] --> active: a person locks the file
    active --> active: renewed before it expires
    active --> released: the person unlocks it, or an administrator releases it
    active --> expired: 30 minutes without renewal
```

## Actors

- [Administrator](features/admin.md): master data, people, roles, approval chains and task types
- [Sample delivery staff](features/sample-delivery-staff.md): collect, receive and hand over samples, and carry outsourced samples to subcontractors
- [Tester](features/tester.md): schedules and runs tests, enters and signs results
- [Head of department](features/head-of-department.md): assigns testing work, manages the department's schedule, approves results
- [Lab head](features/lab-head.md): configures parameter authorizations, reviews results when signing reports, reviews laboratory-wide testing statistics, and has every feature of a head of department in every department
- [Subcontractor](features/subcontractor.md): sees the tests sent to it and enters their results

## Related documents

- [Overview](../index.md)
- [Administrator](features/admin.md)
- [Approval and signing chain](../../business/approval-and-signing-chain.md)
- [Shared technical features](../shared.md)
- [Database diagram](../../infrastructure/database/laboratory/laboratory.prisma)
