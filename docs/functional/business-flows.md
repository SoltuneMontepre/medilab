# Business flows

The business flows of MediLab from the start of each one to its business result, with the actors who take part. Each flow lists the user stories it walks through, the features of the [feature list](../reports/feature-list/readme.md) it owns, the states it moves, and an activity diagram with one lane per actor. The diagrams show who does what and leave out how the system works inside.

The core flows WF-01 to WF-06 carry a test request from order to report. The supporting flows SF-01 to SF-11 run beside them. An alternative path is another normal route to the flow's result. An exception describes a problem and the steps that recover the work or reach its permitted outcome. Invalid-input, permission and immutability checks belong to the linked feature acceptance criteria. Each path belongs to one flow; other flows name its owner instead of repeating it. Each path starts from the state the flow names.

| Flow  | Name                                   | Actors                                                        | Features                                                   |
| ----- | -------------------------------------- | ------------------------------------------------------------- | ---------------------------------------------------------- |
| WF-01 | Order to confirmed test request        | Customer, Sales, Accountant, Head of Sales                    | F-04, F-05, F-06, F-07, F-09, F-10                         |
| WF-02 | Sample reception and handover          | Customer, Sample delivery staff, Head of department           | F-15, F-16, F-17, F-18                                     |
| WF-03 | Testing assignment and scheduling      | Head of department, Lab head, Tester                          | F-23, F-24, F-25, F-26, F-60, F-62                         |
| WF-04 | Result entry and approval              | Tester, Head of department                                    | F-30, F-32, F-34, F-35, F-36, F-53, F-54, F-55, F-56, F-57 |
| WF-05 | Outsourced testing                     | Head of department, Sample delivery staff, Subcontractor      | F-38, F-39, F-40                                           |
| WF-06 | Report signing, release and delivery   | Lab head, Head of department, Sales, Sample delivery staff, Customer | F-43, F-45, F-47, F-49                              |
| SF-01 | Invoicing and payment collection       | Accountant, Sales, Customer                                   | F-12, F-13, F-14                                           |
| SF-02 | Order cancellation                     | Customer, Sales                                               | F-11                                                       |
| SF-03 | Change request on a signed document    | Tester, Head of department, Lab head                          | F-46                                                       |
| SF-04 | Sample retention, return and disposal  | Tester, Sample delivery staff                                 | F-50                                                       |
| SF-05 | Machine calibration and unavailability | Administrator, Head of department, Tester                     | F-20                                                       |
| SF-06 | Accreditation and registration renewal | Administrator                                                 | F-37, F-41, F-42                                           |
| SF-07 | Result dates and priority orders       | Customer, Sales, Head of department                           | F-08, F-59                                                 |
| SF-08 | Laboratory setup                       | Administrator, Lab head                                       | F-01, F-02, F-19, F-21, F-22, F-29, F-31, F-33             |
| SF-09 | Customer support and feedback          | Customer, Sales                                               | F-03, F-48                                                 |
| SF-10 | Scheduling plan and revisions          | Tester, Head of department, Lab head, Sales                   | F-27, F-28, F-61                                           |
| SF-11 | Laboratory file administration         | Head of department, Tester, Administrator                     | F-58                                                       |

Every flow uses the features of three shared requirements: [F-44](../reports/feature-list/readme.md#f-44-document-locking) for [SH-06](shared.md#sh-06-locking-of-documents-in-use), [F-51](../reports/feature-list/readme.md#f-51-audit-trail) for [SH-05](shared.md#sh-05-audit-trail) and [F-52](../reports/feature-list/readme.md#f-52-scheduled-jobs-and-cleanup) for [SH-09](shared.md#sh-09-scheduled-tasks).

## WF-01 Order to confirmed test request

- **Trigger:** a customer submits a cart on the portal, or sales creates an order for a customer.
- **Result:** the order is confirmed (paid advance or On credit) and the system has confirmed its test request, with expected samples and their selected ways calculated from the accepted order and sampling requirements; the customer may now hand over the samples, and sample collection can start.
- **Stories:** US-C08, US-C09, US-C10, US-C13, US-C14, US-C15, US-S01, US-S02, US-S05, US-S06, US-S07, US-S08, US-S09, US-S10, US-S12, US-S15, US-A03, US-A06, US-A08.
- **Features:** [F-04](../reports/feature-list/readme.md#f-04-portal-cart-drafts-and-reorder), [F-05](../reports/feature-list/readme.md#f-05-order-claiming-and-orders-on-behalf), [F-06](../reports/feature-list/readme.md#f-06-quotation-and-revisions), [F-07](../reports/feature-list/readme.md#f-07-order-templates), [F-09](../reports/feature-list/readme.md#f-09-advance-invoice-and-online-payment), [F-10](../reports/feature-list/readme.md#f-10-quotation-approval-and-order-confirmation).
- **States:** quotation draft → sent → accepted, approved by the Head of Sales before it is sent when above the thresholds and a salesperson prepared it; order submitted → claimed → confirmed; payment request open → funded; test request draft → confirmed, set by the system.
- **Starts from:** a catalog with priced parameters and packages, and demo customers.
- **Main path:** A customer orders on the portal; sales claims it, confirms the selected ways and expected sampling needs, obtains Head of Sales approval if its discount or total exceeds a configured threshold, and sends it with the sample pickup day agreed with the customer and an advance payment request, which is not an invoice; the customer pays the advance online and each verified payment posts its invoice; sales confirms the order, which creates and confirms its test request; the customer may hand over the samples, and sample collection can start. Each step that waits on sales is a task on the salesperson's to-do list, from the quotation through its follow-up and the order confirmation to the start of sample collection, so the order leaves their open tasks only once collection starts or the samples arrive. The balance payment request is collected in SF-01 Invoicing and payment collection and holds back no step of the test request.
- **Alternative paths:**
  - WF-01-A1: Sales creates the order for a customer who called or who brings samples to the laboratory, instead of the customer ordering on the portal. Sales shows or prints the quotation; the customer at the counter pays the advance online by QR, or in cash that Sales records and the accountant confirms, and Sales confirms the order without the customer accepting it. Its balance is due before the report by default. The samples wait at reception until the advance is verified, or On credit.
  - WF-01-A2: A visitor who is not signed in submits a cart with their details and e-mail address.
  - WF-01-A3: A returning customer reorders a completed order, or sales creates the order from the customer's template.
  - WF-01-A4: The customer pays the advance by bank transfer or in cash; sales records it as a pending payment and the accountant confirms it, which posts its invoice. While the payment is pending, Sales can draft a revision. Sending the revision, declining the quotation and cancelling the order must wait.
  - WF-01-A5: The Head of Sales sends a quotation without an advance to a customer allowed to order on credit; the customer accepts it on the portal, or Sales confirms it at once when Sales created the order, and the order goes ahead without a payment request (`On credit`).
- **Exceptions:**
  - WF-01-E1: The customer declines the quotation with a reason; the salesperson gets a Quotation revision task, revises the quotation and sends the new version, which the customer accepts.
  - WF-01-E2: The quotation passes its payment deadline and is flagged expired; sales extends it. The customer pays within the extended deadline.
  - WF-01-E3: The Head of Sales declines a quotation above the approval thresholds with a reason; sales adjusts it and requests approval again, and the Head of Sales approves it.
- **Acceptance criteria:** See [Sales](ecommerce_module/features/sales.md) and [Customer](ecommerce_module/features/customer.md). An unavailable default is never silently replaced; choose a viable alternative explicitly or do not order that parameter and sample type. A quotation above the approval thresholds cannot be sent before Head of Sales approval, unless the Head of Sales prepared it. Submitting a cart without an e-mail address is refused. A confirmed order's content changes only through a revised quotation the customer accepts. The old version of a revised quotation cannot be sent or confirmed. An order whose advance is not verified in full cannot be confirmed; confirming it confirms its test request, as paid or On credit, and nobody confirms a test request by hand. A quotation without an advance is sent only to a customer allowed to order on credit. Another customer opening the quotation, invoice or result is denied.
- **Paths in other flows:** SF-02 for cancelling an order; SF-07 for the estimated date and priority orders.

```mermaid
flowchart TD
    subgraph lane1 ["Customer"]
        c1[Fill a cart from the catalog] --> c2[Submit the order]
        c3[Read the quotation] --> c4{Accept?}
        c4 -->|pay the advance| c5[Pay online, by transfer or in cash]
        c4 -->|decline with a reason| c6[Quotation declined]
    end
    subgraph lane2 ["Sales"]
        s1[Claim the order] --> s2[Confirm ways, expected samples, price and percentage discount]
        s2 --> gate{Above quotation approval thresholds?}
        gate -->|no| s3[Send the quotation with the advance payment request]
        s4[Confirm the order]
        s6[Revise the quotation]
        s7[Adjust the quotation]
    end
    subgraph lane3 ["Accountant"]
        a1[Confirm a transfer or cash payment]
    end
    subgraph lane4 ["Head of Sales"]
        h0{Approve the quotation?}
    end
    c2 --> s1
    gate -->|yes| h0
    h0 -->|yes| s3
    h0 -->|decline with a reason| s7 --> h0
    s3 --> c3
    c5 -->|online payment is verified automatically| posted[Post the invoice of the verified payment] --> s4
    c5 -->|transfer or cash| a1 --> posted
    c6 --> s6 --> gate
    s4 --> done(["Test request paid or On credit; the customer may hand over the samples"])
```

## WF-02 Sample reception and handover

- **Trigger:** samples arrive at the laboratory, sample delivery staff collect them from the customer, or a sample must be collected again after a failed delivery to a subcontractor (WF-05 Outsourced testing).
- **Result:** every sample is coded, labelled, received into the central store and handed over, and its testing tasks wait in the queue of each department that tests it.
- **Stories:** US-SD01, US-SD02, US-SD03, US-SD04, US-SD05, US-SD07, US-SD08, US-SD09, US-SD10, US-SD11, US-SD12, US-SD16, US-SD17, US-SD18, US-SD19, US-HD06, US-HD07.
- **Features:** [F-15](../reports/feature-list/readme.md#f-15-test-requests-and-lab-codes), [F-16](../reports/feature-list/readme.md#f-16-sample-collection-and-handover-record), [F-17](../reports/feature-list/readme.md#f-17-reception-labels-and-department-handover), [F-18](../reports/feature-list/readme.md#f-18-insufficient-and-rejected-samples).
- **States:** sample expected → received → in department, or expected → collecting → received → in department when it is collected at the customer's site, or → on hold → received, or → rejected, decided by its condition before receipt; a sample whose delivery to a subcontractor failed → on hold → received; test request paid → sample received; handover to a department delivering → received.
- **Starts from:** a confirmed order whose test request is paid and expects its samples.
- **Main path:** The customer brings the samples; sample delivery staff adjust the calculated expected samples to the actual handover, record conditions and differences, show the customer the handover record and obtain their signature, receive the samples into the central store, print labels and hand the samples over to their departments, which record their receipt.
- **Alternative paths:**
  - WF-02-A1: Sample delivery staff claim the collection task sales started on the confirmed order and do the collection in Medilab Mobile: they start the collection when they leave, which sets the samples to collecting, record each sample's state, number of physical samples, packaging, condition and photos at the customer's site, show the customer the handover record and obtain their confirmation signature, and confirm the arrival back at the laboratory, which receives the samples. They print the labels on the web and hand the samples over by scanning them. Collection feasibility includes the configurable travel buffer, 60 minutes by default.
  - WF-02-A3: A sample tested by two departments has one handover to each, and each records its own receipt.
- **Exceptions:**
  - WF-02-E1: An insufficient sample goes on hold; the head of department asks for more; the collection task brings it back to received.
  - WF-02-E2: A mistake in a signed handover record is corrected with a new record; the old one is kept. While the trip's samples have not arrived, staff correct it in Medilab Mobile and the customer signs the correction there.
  - WF-02-E3: Fewer samples wait for another collection or Sales cancels the missing part. The part that came is received and tested; the sample shows how many are still missing, and the next handover record of its request lists it until they are handed over.
  - WF-02-E4: Extra samples are recorded with the actual handover the customer confirms. Testing stays within the agreed scope: they add no test, change no order and stay with the sample until the customer asks for them back; SF-04 Sample retention, return and disposal owns the return.
  - WF-02-E5: A sample whose delivery to a subcontractor failed is requested again: the head of department asks for the same sample, which keeps its lab code and sample tests and waits on hold; its collection task brings it back to received.
  - WF-02-E6: The customer hands nothing over on a collection trip; sample delivery staff record the failed collection with a reason, the samples go back to expected and the order's salesperson arranges another collection.
- **Acceptance criteria:** See [Sample delivery staff](laboratory_module/features/sample-delivery-staff.md) and [Head of department](laboratory_module/features/head-of-department.md). An unusable sample is rejected with its condition note and gets no testing task. A person outside the department scanning the label is refused. Confirming a test request without a sample, or a sample without a parameter, is refused. Receiving a sample of a test request that is not paid is refused. With E-commerce, creating a test request without an order is refused. A signed handover record cannot be edited. Printing the label of a sample not yet received is refused, and so is confirming the arrival of a collection whose handover record is unsigned.

```mermaid
flowchart TD
    subgraph lane5 ["Customer"]
        c1[Hand over the samples]
        c2[Read the handover record, confirm actual samples and sign]
    end
    subgraph lane6 ["Sample delivery staff"]
        d0[Start the collection at the customer's site] --> d1
        d1[Adjust expected samples and record differences] --> d2{Condition?}
        d2 -->|good| d3[Record time, amount and condition]
        d2 -->|insufficient| d7[Put on hold]
        d5[Receive into the central store; confirm the arrival of a collection]
        d4[Print labels and hand the samples over to each department]
        d8[Collect more sample]
    end
    subgraph lane7 ["Head of department"]
        h1[Ask for more sample]
        h2[Scan the label to record department receipt]
        h3[Request the same sample again]
    end
    c1 --> d1
    d2 -->|unusable| reject[Reject sample] --> rejected([Sample rejected])
    d3 --> c2 --> d5 --> d4 --> h2 --> done([Testing tasks in department queues])
    c2 -.->|extra samples| keep[Kept with the sample, no test added; returned on request] --> sf04([SF-04 Sample retention, return and disposal])
    d7 --> h1 --> d8 --> d1
    wf05([WF-05: delivery to the subcontractor failed]) --> h3 --> d8
```

## WF-03 Testing assignment and scheduling

- **Trigger:** a testing task enters the queue of its department.
- **Result:** the test is assigned to an authorized person and booked in its agreed way, reserving required locations and a fit machine only when needed.
- **Stories:** US-HD01, US-HD02, US-HD03, US-HD05, US-HD19, US-HD21, US-HD24, US-LH07, US-LH08, US-LH09, US-LH12, US-LH13, US-T01, US-T02, US-T04, US-T21, US-T31.
- **Features:** [F-23](../reports/feature-list/readme.md#f-23-task-assignment-and-claiming), [F-24](../reports/feature-list/readme.md#f-24-booking-proposal-and-head-approval), [F-25](../reports/feature-list/readme.md#f-25-schedules-and-reminders), [F-26](../reports/feature-list/readme.md#f-26-room-booking-with-the-machine), [F-60](../reports/feature-list/readme.md#f-60-proposed-slot-for-testers), [F-62](../reports/feature-list/readme.md#f-62-planning-board).
- **States:** sample test waiting → assigned → testing; booking proposed → scheduled → in progress → done, with machine reservations only when needed.
- **Starts from:** received samples with selected ways and department tasks, authorized people and available required resources.
- **Main path:** The head assigns an authorized tester, who is notified, or that tester claims the task; the department's plan places a booking of the agreed way in priority order; when it is feasible before the due date, it is reserved at once, the tester is notified, and it receives a reminder. A tester or head who books a free slot reserves it at once, and everyone sees who booked it. A head approves only exceptions: a slot a tester asked for and could not reserve, a plan revision and a push-back. The head plans on the department's planning board, where the queue stands in priority order beside the machines and testers and a test is booked by dragging it to a slot. Lab Head's person-to-parameter authorization has no validity dates.
- **Alternative paths:**
  - WF-03-A1: A tester claims an unassigned task of their department instead of waiting to be assigned.
  - WF-03-A2: A booking reserves its tester and required rooms, plus a machine only if needed. Bookings whose ways use the same method share a machine for exactly the same interval, within the capacity of the machine-and-method link. A no-machine way supplies its own duration and capacity, default capacity 1.
  - WF-03-A3: The head records planned OverTime for a tester and an outside-hours interval with a reason, without a prerequisite HR overtime shift; the tester can then be booked in that interval.
- **Exceptions:**
  - WF-03-E1: The assigned tester cannot do the work; the head moves the task to another person of the department with a reason; the plan reserves the new tester's slot, and the new tester is notified. A testing task stays in the department of its way of testing.
  - WF-03-E2: No feasible slot for the agreed way meets the due date; the head reviews viable resources and date options, which the planning board lists beside the test: another machine or tester, planned OverTime, marking it urgent, a changed internal due date or outsourcing.
  - WF-03-E3: Urgent work finds no earlier slot; the head pushes back the rest of a machine's day by some minutes, and the head of each department whose bookings move allows it. SF-07 handles the expected return date, and WF-05 handles outsourcing to a subcontractor with the same method.
  - WF-03-E4: A test's parameter has no way of testing in any department for its sample's type, so no department queues it; the Lab Head routes it to an in-house way on the planning board.
- **Acceptance criteria:** See [Tester](laboratory_module/features/tester.md), [Head of department](laboratory_module/features/head-of-department.md) and [SH-10](shared.md#sh-10-tasks-and-to-do-list). A second tester claiming the same task is told it is already claimed. Claiming another department's task or a parameter the tester is not authorized for is refused. Moving a task without a reason is refused. A schedule never silently changes the accepted way. Bookings share a machine only for the same method and interval, within its capacity. A sample test whose sample its department has not received cannot be booked.
- **Paths in other flows:** WF-05 for outsourcing; SF-05 for machine disruption; SF-07 for result dates and internal due-date changes; SF-10 for urgency, moving or cancelling bookings, reminders and plan revisions.

```mermaid
flowchart TD
    subgraph lane8 ["Head of department"]
        h1[Assign an authorized person]
        h4[Allow the push-back of the day]
        h2[Review risk and feasible alternatives]
        h3[Record planned OverTime with a reason]
    end
    subgraph lane9 ["Tester"]
        t1[Claim an authorized department task]
        t2[View the proposed booking for the agreed way]
        t4[Receive booking notification]
    end
    queue([Department queue]) --> h1 --> notify[Notify the assigned tester] --> t2
    queue --> t1 --> t2
    t2 --> feasible{Feasible booking before the due date?}
    feasible -->|yes| reserve[Reserve tester, required locations and machine if needed together] --> t4
    feasible -->|no| h2
    h2 --> h3 --> t2
    h2 -->|urgent| h4 --> reserve
    h2 --> dates([SF-07 agrees a feasible customer date])
    h2 --> outsource([WF-05 outsources to a subcontractor with the same method])
    t4 --> remind[Remind the tester before the booking starts] --> wf04([WF-04 Result entry and approval])
```

## WF-04 Result entry and approval

- **Trigger:** a booked test starts.
- **Result:** The Head of Department approves the measured result, with assessment only for requested regulation comparisons, and the sample completes once every remaining test is approved; cancelled tests do not count. Laboratory files retain their versions and the result-file version relied on is signed.
- **Stories:** US-T05, US-T06, US-T07, US-T08, US-T17, US-T22, US-T23, US-T24, US-T25, US-T26, US-T27, US-HD08, US-HD09, US-HD16, US-LH05.
- **Features:** [F-30](../reports/feature-list/readme.md#f-30-testing-method-steps), [F-32](../reports/feature-list/readme.md#f-32-regulations-and-limits), [F-34](../reports/feature-list/readme.md#f-34-result-entry-and-approval), [F-35](../reports/feature-list/readme.md#f-35-unusual-result-warning), [F-36](../reports/feature-list/readme.md#f-36-sample-test-cancellation), [F-53](../reports/feature-list/readme.md#f-53-laboratory-folders-and-sync), [F-54](../reports/feature-list/readme.md#f-54-file-versions-conflicts-and-restore), [F-55](../reports/feature-list/readme.md#f-55-online-editing), [F-56](../reports/feature-list/readme.md#f-56-file-locks), [F-57](../reports/feature-list/readme.md#f-57-sample-folders-and-signing-file-versions).
- **States:** sample test testing → result entered → approved (→ testing when rejected); sample testing → awaiting approval → completed; result file version current or conflict, then signed; machine available → busy → available.
- **Starts from:** sample tests in testing with their bookings, on samples with and without a regulation; when files are produced, sample folders have members and are bound in Medilab Sync or opened through the back office.
- **Main path:** When a booked test starts, the system marks its machine busy. The tester follows the agreed method. When testing produces files, the tester saves them in the sample's folder before recording the result; Medilab Sync uploads new versions and the head signs the result-file version with its hash. The tester records the result of the booking with the snapshotted unit and LOD/LOQ, assesses any requested comparison against the regulation limit the system shows, then sends and signs the result for Head of Department approval, and the head is notified; submitting it completes the testing task and marks the machine available.
- **Alternative paths:**
  - WF-04-A1: A value below the LOQ or LOD is reported below LOQ or not detected, as the system suggests and the tester confirms; the report prints the text the system writes from the snapshot threshold and unit, such as "< 0.015 mg/L" or "KPH (LOD = 0.005 mg/L)", keeps the number typed and never substitutes zero.
  - WF-04-A2: The tester withdraws a result they sent before the head acts.
  - WF-04-A3: The Head of Department may enter and approve their own result once its testing task is assigned to them; the Lab Head reviews it when signing the report before issue.
  - WF-04-A4: Without requested QCVN comparison, return measurements with no pass/fail conclusion. For requested scope, any assessed failure fails that scope; all required comparisons must pass to conclude pass; otherwise record insufficient basis.
  - WF-04-A5: Changing a sample's regulation refreshes applicable limits only after confirmation and clears old comparison conversions and conclusions; signed results first require withdrawal where permitted, or change requests and new versions. Raw measurement, way and LOD/LOQ snapshots stay, and retesting requires professional assessment.
  - WF-04-A6: A colleague's new version downloads to a two-way folder on another computer.
  - WF-04-A7: A tester restores an earlier version in Medilab Sync, which becomes the new current version.
  - WF-04-A8: Two testers edit a result spreadsheet together in the browser; saving adds a version.
  - WF-04-A9: A tester locks a working file in Medilab Sync, edits it and unlocks it.
  - WF-04-A10: A tester browses and downloads a sample's files in the back office.
- **Exceptions:**
  - WF-04-E1: The head rejects the result with a reason; a new testing task opens for the same tester, who retests with a new booking, the rejected result stays on record and the new one is approved.
  - WF-04-E2: An unusual result warns before sending; the tester sends it anyway and the head sees the warning.
  - WF-04-E3: The head cancels a test that cannot be done, with a reason; the sample completes with its other tests approved.
  - WF-04-E4: Two testers change the same file from one version; the second upload is kept as a conflict, and the tester takes the server's version with a backup of their own and saves their changes again.
  - WF-04-E5: The head rejects a result-file version with a reason; the tester saves a corrected version, which is reviewed and signed.
  - WF-04-E6: With the editing service down, testers work in their desktop programs and Medilab Sync uploads their versions; syncing, history and restore keep working, the Files list still opens each file's form with its versions and editing sessions, and a file opened for viewing on a result's form is shown or downloaded by the browser instead.
- **Acceptance criteria:** See [Tester](laboratory_module/features/tester.md), [Head of department](laboratory_module/features/head-of-department.md) and [Laboratory files](../specs/laboratory-files.md). An entrant other than the Head of Department cannot approve their own result. A missing applicable limit or unresolved text assessment cannot be treated as a pass. Requested comparisons explicitly state insufficient basis when appropriate. Cancelling a test without a reason, or a test with an approved result, is refused. A file outside the folder's sync rules is not uploaded. Rejecting a file version without a reason is refused. Every file version is kept and traceable, including both versions of a conflict. Samples await approval after results are submitted for approval, not merely entered; cancelled tests are excluded under the sample lifecycle rules.
- **Paths in other flows:** SF-03 for changing a result whose process is completed; WF-06 for results the Lab Head sends back; SF-11 for folders, membership, devices and abandoned locks.

```mermaid
flowchart TD
    subgraph lane10 ["Tester"]
        files{Testing produces files?}
        t2[Enter result with snapshot unit and LOD/LOQ]
        t2 --> q{Regulation comparison requested?}
        t3[Assess the result]
        q -->|no| t4[Check measurement and any sanity warning]
        t3 --> t4 --> t5[Send and sign]
        t6[Retest as a new result with a new booking]
        f1[Save the result file in the sample folder]
        f2[Keep both conflict versions and take the server version with a local backup]
    end
    subgraph lane11 ["Head of department"]
        h1{Approve the result, including own entry?}
        h2{Sign the result-file version?}
    end
    start[Start booking; mark machine busy] --> files
    files -->|yes| f1 --> current{Based on current file version?}
    files -->|no| t2
    current -->|yes| version[New current version]
    current -->|no| f2 --> f1
    version --> t2
    version --> others[Download to colleagues' two-way folders]
    version --> h2
    h2 -->|reject with reason| f1
    h2 -->|sign| signedfile([File version signed with its hash])
    q -->|yes| limit[Show related regulation limit] --> t3
    t5 --> free[Close the testing task; free the machine once no booking still uses it] --> notify[Notify the head] --> h1
    h1 -->|reject with reason| t6 --> start
    h1 -->|approve| done([Reported result approved])
    done --> every{Every remaining test of the sample approved?}
    every -->|yes| wf06([Sample completed: WF-06 Report signing, release and delivery])
    every -->|no| wait([Wait for other tests])
```

## WF-05 Outsourced testing

- **Trigger:** a subcontracted way with the test's parameter and method is proposed because in-house resources cannot meet the due date, or the head outsources a test urgently with a reason.
- **Result:** the subcontractor's result is approved like any other result.
- **Stories:** US-HD05, US-HD10, US-HD11, US-HD13, US-SD13, US-SUB01, US-SUB02, US-SUB03, US-SUB04, US-T09, US-HD08.
- **Features:** [F-38](../reports/feature-list/readme.md#f-38-outsourcing-suggestions-urgent-outsourcing-and-dispatches), [F-39](../reports/feature-list/readme.md#f-39-direct-outsourcing), [F-40](../reports/feature-list/readme.md#f-40-subcontractor-results).
- **States:** sample test waiting, assigned or testing without a result → outsourced → result entered → approved (→ outsourced when rejected); dispatch draft → sent → received, or draft or sent → cancelled before any result.
- **Starts from:** sample tests in WF-03 Testing assignment and scheduling that no in-house resource can finish before their due date, or that the head outsources urgently, and accredited subcontractors.
- **Main path:** The system suggests a subcontracted way with the test's parameter and method; the head accepts it and puts the sample tests in a dispatch. When sample delivery staff take the dispatch to carry it, the system marks it sent, records the date sent, who took it and the expected date, which is the date sent plus the way's turnaround, and notifies the subcontractor's people. The subcontractor confirms receipt of the samples on the portal, which marks the dispatch received, and enters the results; the head of the department the test belongs to is notified and approves them like any other result; the task to review them goes to the person who outsourced the test when they may approve it. A test outsourced before a department received its sample belongs to the department of the way the customer accepted, else of the default in-house way, else of the way the Lab Head routed it to; with none, the Lab Head approves its result. When every remaining test of the sample is approved, the sample completes and goes to WF-06 Report signing, release and delivery. Outsourcing is internal: the subcontractor tests the parameter with the method the customer agreed, so the customer is neither told nor asked.
- **Alternative paths:**
  - WF-05-A1: A dispatch goes by a delivery service; the sample delivery staff who hand it over record the service and its tracking number.
  - WF-05-A2: A lab QA enters the results the subcontractor sent back; for a subcontractor that does not use the portal, the head marks the dispatch received.
  - WF-05-A3: The head or the Lab Head outsources a waiting, assigned or in-testing test without a result straight away with a reason, to a subcontractor with the same method, without waiting for a suggestion, also before a department received its sample.
- **Exceptions:**
  - WF-05-E1: The head rejects the subcontractor's result; the test goes back to outsourced and a new result is entered.
  - WF-05-E2: A dispatch cannot proceed; it is cancelled before any result and its tests stay outsourced for another dispatch.
  - WF-05-E3: Delivery to the subcontractor fails; the carrier records why, the sent dispatch is cancelled and its tests stay outsourced. The same sample is requested again through WF-02 Sample reception and handover, and once it is received the head puts its tests in a new dispatch.
- **Acceptance criteria:** See [Head of department](laboratory_module/features/head-of-department.md) and [Subcontractor](laboratory_module/features/subcontractor.md). A dispatch whose tests have results cannot be cancelled. A subcontractor user sees only its own dispatches and never a sample's customer. An emergency proposal needs a reason; a test already running cannot be outsourced directly. Only a subcontracted way with the test's parameter and method can be chosen. The customer never sees that a test is outsourced or which subcontractor tests it. Results are entered only once the dispatch is received. A test of a customer's own test request is never outsourced to that customer as a subcontractor. A test is outsourced only once the laboratory holds its sample, not while it is expected, being collected or on hold. Cancelling a test request cancels its outsourced tests without an approved result: a draft dispatch drops them, and a sent dispatch shows them as cancelled and takes no more results for them.
- **Paths in other flows:** WF-02 for requesting a sample again after a failed delivery; SF-02 for cancelling a test request; WF-06 once the sample completes.

```mermaid
flowchart TD
    suggest[Suggest outsourcing]
    subgraph lane12 ["Head of department"]
        h1[Accept the suggestion] --> h2[Put the sample tests in a dispatch]
        h0[Request outsourcing with a reason] --> h2
        h4{Approve the result?}
    end
    subgraph lane13 ["Sample delivery staff"]
        d1[Carry the dispatch to the subcontractor]
        delivered{Delivered?}
    end
    subgraph lane14 ["Subcontractor"]
        s1[Receive the samples of the dispatch]
        s2[Enter the results]
    end
    wf03([WF-03: no machine meets the due date]) --> suggest --> h1
    urgent([WF-03: emergency, no suggestion yet]) --> h0
    h2 --> d1 --> sent[Mark it sent; record when, who took it and the expected date] --> notifySub[Notify the subcontractor] --> delivered
    delivered -->|yes| s1
    delivered -->|no| cancel[Cancel the dispatch; its tests stay outsourced] --> wf02([Delivery failed: WF-02 requests the same sample again])
    s1 --> received[Mark the dispatch received] --> s2
    s2 --> notify[Notify the head] --> h4
    h4 -->|reject| s2
    h4 -->|approve| done([Outsourced test approved])
    done --> every{Every remaining test of the sample approved?}
    every -->|yes| wf06([Sample completed: WF-06 Report signing, release and delivery])
    every -->|no| wait([Wait for other tests])
```

## WF-06 Report signing, release and delivery

- **Trigger:** every sample test of a test request is approved or cancelled, and the system creates the draft report and a signing task for the lab head.
- **Result:** the signed report is issued, downloadable on the portal, and sent to the customer once its delivery, which Sales starts, is recorded.
- **Stories:** US-LH01, US-LH02, US-S28, US-SD14, US-SD15, US-SD20, US-C07, US-C18, US-C19.
- **Features:** [F-43](../reports/feature-list/readme.md#f-43-report-signing-and-digital-signature), [F-45](../reports/feature-list/readme.md#f-45-report-delivery-and-download), [F-47](../reports/feature-list/readme.md#f-47-notifications-and-preferences), [F-49](../reports/feature-list/readme.md#f-49-languages-and-bilingual-reports).
- **States:** test report draft → signing → issued → sent to customer (→ replaced), where signing retains final internal approval while required digital signing is pending; delivery of an issued report waiting for Sales → waiting for pickup or posting → sent; test request completed → reported → sent to customer, and order completed only on issue.
- **Starts from:** test requests whose sample tests are all approved or cancelled, with their draft reports.
- **Main path:** MediLab fills the draft from an available template version and approved business data, validates it and prepares the read-only PDF with its reserved number and the QR code of its verification address, and the Lab Head is notified. Nobody edits the draft. The Lab Head reviews that PDF, its approved results and any requested regulation basis, then gives final internal approval. With digital signing enabled, MediLab digitally signs that same PDF and stores it before issuing the report. Issue makes the reserved number official, updates the request and order, notifies the customer, and gives the order's salesperson, or the Sales queue when the order has none, a task to start its delivery. The laboratory only tests, issues and notifies Sales. Sales starts the delivery by e-mail to the recipient Sales chooses: MediLab e-mails the PDF, records Sales as who delivered it and marks the report and its request sent to the customer. Sales sees every issued report until it is sent, with how long it has waited, and a report waiting past the configured number of days is flagged.
- **Alternative paths:**
  - WF-06-A1: Sales starts an in-person delivery: the customer collects the report at the laboratory, and no task is created. Sales may set a pickup appointment, which only drives the notices to the customer and the laboratory and their reminders the day before; without one, nobody is reminded. Sample delivery staff confirm the handover with who collected the report and when, which sends no e-mail and marks the report sent to the customer. The person who recorded it can revoke it until a change request is raised on the report.
  - WF-06-A8: Sales starts a postal delivery to the recipient and address Sales gives: it creates a posting task in the queue of sample delivery staff. The staff member who claims it posts the report and confirms who it was addressed to and when it was sent, which sends no e-mail and marks the report sent to the customer.
  - WF-06-A2: The request asks for an English, a Vietnamese or a bilingual report.
  - WF-06-A3: A request with a cancelled test issues a report without it.
  - WF-06-A4: With digital signing disabled, MediLab stores the reviewed PDF without a digital signature and issues it after final internal approval.
  - WF-06-A5: The Lab Head chooses a different available template; MediLab prepares a new PDF, which needs fresh review. A draft with signatures must first follow the permitted withdrawal order.
  - WF-06-A7: Anyone holding the report scans its QR code and opens its verification page, which shows the issued PDF as stored, with a warning naming the approved change request that is correcting it, or that the report was replaced and by which number.
  - WF-06-A6: A customer collecting the report in person asks for the extra samples back; sample delivery staff return them and record what, when, by whom and to whom, without changing the sample's state.
- **Exceptions:**
  - WF-06-E1: VNPT SmartCA is unavailable or cannot complete signing: keep the internal approvals and the reviewed PDF, leave the report unissued and retry that same PDF; a signing the certificate holder refused in the VNPT SmartCA app is retried only when a person asks for it. Issue and notify only after the signed PDF is stored; a replacement leaves the previous report current until then. When VNPT SmartCA fails as the Lab Head signs, or a report already waits pending digital signing and its signing was not refused in the VNPT SmartCA app, the Lab Head may confirm with a code of their signing authenticator, and MediLab issues the reviewed PDF at once with their signature in MediLab and no digital signature, as in WF-06-A4, never signs it digitally later, and records VNPT SmartCA's error in the audit trail.
  - WF-06-E2: The lab head rejects the report naming results and a reason; the head of department approves the named results again, or rejects them to the tester for a corrected result, and the lab head reviews the new PDF in the same signing task.
  - WF-06-E3: A regulation expires during testing: testing continues, but before issue the Lab Head confirms the comparison basis. Sales obtains customer agreement for a changed scope; no regulation is switched or dropped automatically.
  - WF-06-E4: A business-data mismatch or conversion outage blocks preparation. Once it is resolved, MediLab prepares a new PDF and the Lab Head reviews it again. An outage does not block delivery of an already issued PDF.
- **Acceptance criteria:** See [Lab head](laboratory_module/features/lab-head.md), [Sales](ecommerce_module/features/sales.md#8-report-delivery-us-s28), [Sample delivery staff](laboratory_module/features/sample-delivery-staff.md#4-delivering-reports-us-sd14-us-sd20), [Test reports](../specs/test-reports.md) and [Digital signing](../specs/digital-signing.md). Rejecting a report without a reason or without naming a result is refused. Issuing a report notifies Sales once, and the laboratory cannot start its delivery. Only a postal delivery creates a task for sample delivery staff. An unissued report cannot be delivered, and a customer downloads only their own reports. Final internal approval does not issue a report whose required digital signature is pending or failed. No customer notification, download, delivery or replacement of an earlier report occurs before issue. Only a recorded delivery marks a report sent to the customer; a portal download does not. Only the person who recorded a delivery revokes it, and not once a change request builds on it. The full order lifecycle runs from the portal through reception, testing and approval to the issued report.
- **Paths in other flows:** SF-03 for correcting results in an initial or replacement report and for a change request on an issued report; SF-04 for samples after issue; SF-08 for report template versions.

```mermaid
flowchart TD
    subgraph lane15 ["Lab head"]
        l1[Review the PDF, approved results and regulation basis] --> l2{Approve the report?}
    end
    subgraph lane16 ["Head of department"]
        h1[Re-approve the named results]
    end
    subgraph lane19 ["Sales"]
        s1{Delivery method?}
        s2[Start the e-mail delivery to the recipient]
        s3[Start the in-person pickup, with or without an appointment]
        s4[Start the postal delivery to the recipient and address]
    end
    subgraph lane17 ["Sample delivery staff"]
        d1[Record the handover: who collected it and when]
        d2[Claim the posting task, post the report and record when it was sent]
    end
    subgraph lane18 ["Customer"]
        c2[Download the issued PDF]
    end
    draft[Create the draft report] --> prepare[Validate data, reserve number and prepare PDF] --> notifyLab[Notify the lab head] --> l1
    l2 -->|reject naming the results and the reason| h1 --> prepare
    l2 -->|approve| approved[Keep final internal approval bound to reviewed PDF]
    approved --> enabled{Digital signing enabled?}
    enabled -->|yes| digital[Digitally sign the reviewed PDF]
    digital --> success{Signing succeeded?}
    success -->|no| retry[Keep approval and PDF; stay unissued and retry] --> digital
    success -->|yes| stored[Store signed PDF]
    enabled -->|no| plain[Store reviewed PDF without digital signature]
    stored --> issued[Issue report and make reserved number official]
    plain --> issued
    issued --> notifyCustomer[Notify the customer]
    notifyCustomer --> c2
    issued --> notifySales[Notify the order's salesperson or the Sales queue] --> s1
    s1 -->|e-mail| s2 --> send[E-mail the report PDF] --> sentReport[Mark the report and request sent to the customer]
    s1 -->|in person| s3 --> pickup[Notify the customer and the laboratory; remind them before an appointment] --> d1 --> sentReport
    s1 -->|post| s4 --> task[Posting task in the queue of sample delivery staff] --> d2 --> sentReport
```

## SF-01 Invoicing and payment collection

- **Trigger:** an order needs its final invoice, or a payment arrives.
- **Result:** every payment request is funded and every invoice is paid, and each day's online payments match the PayOS transactions and are locked.
- **Stories:** US-A01, US-A02, US-A04, US-A05, US-A07, US-A08, US-A09, US-A10, US-A11, US-A12, US-A13, US-C16, US-C17, US-S11.
- **Features:** [F-12](../reports/feature-list/readme.md#f-12-invoices-and-adjustment-invoices), [F-13](../reports/feature-list/readme.md#f-13-payment-confirmation-and-reconciliation), [F-14](../reports/feature-list/readme.md#f-14-finance-reports-and-sales-analytics).
- **States:** payment request open → funded, or → expired or superseded; invoice posted → partially paid → paid; payment pending → confirmed or rejected; reconciliation day open → locked.
- **Starts from:** confirmed orders: those of customers who may not order on credit, once confirmed, and those of customers on credit whose testing is completed.
- **Main path:** When sales confirms an order, MediLab sends the balance payment request; the customer pays it, at once or in installments, while sample collection and testing go ahead without waiting for it, and each verified payment posts its invoice and issues a receipt. The issued report reaches the customer only once the order is paid in full. For a customer allowed to order on credit, the accountant creates and e-mails the final invoice once testing is completed.
- **Alternative paths:**
  - SF-01-A1: The customer agrees with Sales to pay in installments; Sales records a part and the customer pays the rest online; each verified part posts its invoice, and the request is funded when the parts reach its amount.
  - SF-01-A2: Sales records a cash payment; the accountant confirms it.
  - SF-01-A3: An adjustment invoice lowers or raises what is owed; the original invoice is unchanged.
- **Exceptions:**
  - SF-01-E1: The accountant rejects a payment sales recorded; the salesperson gets a Payment follow-up task with the reason and the invoice returns to its previous status.
  - SF-01-E2: A posted invoice unpaid after its due date, such as the final invoice of a customer on credit, reminds the customer at each interval. An expired payment request sends no reminder.
  - SF-01-E3: A PayOS transaction with no payment is flagged; the accountant creates its payment, the flag clears and the day is locked.
- **Acceptance criteria:** See [Accountant](ecommerce_module/features/accountant.md) and [Customer](ecommerce_module/features/customer.md). A payment above the amount still owed is refused. A posted invoice cannot be edited. An online payment of a locked day cannot be changed. A repeated PayOS notification records no second payment.

```mermaid
flowchart TD
    subgraph lane19 ["Accountant"]
        a1["Create the final invoice of a customer on credit: total minus the advances"] --> a2[E-mail the invoice]
        a3{Confirm the payment?}
        a4[Reconcile the day's PayOS transactions] --> a5{All matched?}
        a5 -->|yes| a6[Lock the day]
        a5 -->|no| a7[Create the payment of a flagged transaction]
        a8[Correct with an adjustment invoice]
    end
    subgraph lane20 ["Sales"]
        s1[Record a cash or transfer payment]
    end
    subgraph lane21 ["Customer"]
        c1[Pay online, in full or in part]
        c2[Download the invoice and the receipt]
    end
    a2 --> c1
    a2 --> s1 --> a3
    a3 -->|reject with a reason| s1
    a3 -->|confirm| r["Receipt issued; payment status updated"] --> c2
    c1 --> r
    a7 --> a5
    r -.->|unpaid after the due date| reminder[Customer reminded at each interval]
```

## SF-02 Order cancellation

- **Trigger:** a customer wants to cancel an order.
- **Result:** the accepted cancellation scope is cancelled, or Sales declines with a reply. Cancelling an unfulfillable part preserves other work and completed results.
- **Stories:** US-C11, US-C12, US-S16, US-S17.
- **Features:** [F-11](../reports/feature-list/readme.md#f-11-order-cancellation).
- **States:** cancellation request open → accepted or declined; whole-order cancellation → order cancelled, while partial cancellation leaves the remaining work active.
- **Starts from:** orders in each status, some with completed tests.
- **Main path:** A customer requests the cancellation of a confirmed order with a reason; sales accepts; the order and its test request are cancelled.
- **Alternative paths:**
  - SF-02-A1: The customer cancels an order that is not confirmed yet, without asking.
  - SF-02-A2: Sales declines the request with a reply the customer sees on the order.
  - SF-02-A3: Sales cancels an order on their own while no testing is completed.
  - SF-02-A4: Once the order's samples are collected, cancellation goes through a change request the Head of Sales approves; before that, Sales decides alone.
  - SF-02-A5: The customer refuses a proposed later return date. Sales handles a request to cancel the unfulfillable part, keeps unaffected work and completed results, and tells the customer the decision.
- **Acceptance criteria:** See [Customer](ecommerce_module/features/customer.md), [Sales](ecommerce_module/features/sales.md) and [Head of department](laboratory_module/features/head-of-department.md). A request without a reason is refused. Whole-order cancellation with a completed test is blocked. Cancelling an unfulfillable part must preserve completed results and follow the affected sample-test rules. Cancelling an order whose samples are collected needs the Head of Sales's approval.

```mermaid
flowchart TD
    subgraph lane22 ["Customer"]
        c1{Order confirmed?}
        c1 -->|no| c2[Cancel the order]
        c1 -->|yes| c3[Request cancellation with a reason]
        c4[Read the reply on the order]
    end
    subgraph lane23 ["Sales"]
        scope{Cancellation scope?}
        scope -->|whole order| s1{Whole-order cancellation affects completed testing?}
        scope -->|unfulfillable part| partial{Affected sample tests may be cancelled under their current rules?}
        partial -->|no| s2
        partial -->|yes| preserve[Preserve unaffected work and completed results] --> s3
        s1 -->|yes| s2[Decline with a reply]
        s1 -->|no| s3{Accept?}
        s3 -->|no| s2
    end
    c3 --> scope
    s2 --> c4
    s3 -->|yes| collected{Samples collected?}
    collected -->|yes| approval[Request the Head of Sales approval through a change request]
    approval --> decision{Change request approved?}
    decision -->|no| s2
    decision -->|yes| cancel
    collected -->|no| cancel(["Cancel accepted scope and preserve other work; a paid advance is settled outside the system"])
    c2 --> cancel
```

## SF-03 Change request on a signed document

- **Trigger:** a person who can edit a type of document, or deliver reports, finds a mistake in one whose process is completed, such as a result or a report.
- **Result:** a new version replaces the signed one, which is kept unchanged, or the request is rejected and the document stays as it is.
- **Stories:** US-T11, US-LH03, SH-07.
- **Features:** [F-46](../reports/feature-list/readme.md#f-46-change-requests).
- **States:** change request requested → approved → applied, or → rejected; document version → replaced.
- **Starts from:** completed results and issued reports, and signed documents still in process.
- **Main path:** A tester raises a change request on a completed result; the change-request chain signs it, each level from the task that waits in the to-do list or queue of its role; a new version replaces the old one, which stays readable.
- **Alternative paths:**
  - SF-03-A1: A change request on an issued report is approved by the lab head and creates a new report version; until the replacement is issued, the report's verification page warns that it is being corrected under that change request.
  - SF-03-A2: On a change request for a report, a person who may edit results ticks the results to correct in a table, with select all, and may say what to change in each and who corrects it, by default the tester who held it; each becomes a change request of its own that joins the report's, and Raise stays unavailable until one is ticked. Other people ask for a change of the report itself. The request names the document it is about.
  - SF-03-A2: Before the process is completed, signers withdraw in the reverse order they signed and the document can be edited again.
  - SF-03-A3: Correcting a result in an issued report automatically creates or links that report's open change request. Wait for its required approvals and all corrected results to be approved, then prepare a replacement draft and fresh signing task. Complete WF-06, including required digital signing and PDF storage, before issuing the replacement, marking the previous report replaced and notifying the customer.
  - SF-03-A4: A result correction may be proposed while an initial or replacement report awaits internal or digital signing. Proposing it stops pending signing and returns the report to draft through the permitted signature withdrawals; the report is not signed or issued until the correction is decided, and a rejected correction gives it a fresh signing task. Completed results retain their own change requests. After correction approval, create a fresh report signing task even if the request is already reported; old tasks cannot sign stale content.
  - SF-03-A5: Quotations and orders use change requests once their process is completed.
- **Exceptions:**
  - SF-03-E1: The chain rejects a change request; the signed document stays unchanged and the reason is kept.
- **Acceptance criteria:** See [SH-07](shared.md#sh-07-signed-documents-are-locked), [Reports and change requests](laboratory_module/overview.md#reports-and-change-requests) and [Test reports](../specs/test-reports.md). A change request without what to change or why is refused. Withdrawing a signature while a signature given after it stands, or after the process is completed, is refused. A failed digital signature preserves the replacement's internal approval but leaves it unissued; the earlier issued report stays current.
- **Paths in other flows:** WF-06 owns final report approval, required digital signing, PDF storage and issue for initial and replacement reports.

```mermaid
flowchart TD
    subgraph lane24 ["Tester"]
        r1[Raise correction with changes and reason]
    end
    subgraph lane25 ["Head of department"]
        sr{"[result] Approve the change request?"}
        s2[Approve corrected results]
    end
    subgraph lane73 ["Lab head"]
        sp{"[report] Approve the change request?"}
    end
    r1 -->|result| sr
    r1 -->|report| sp
    r1 -->|result in an issued report| link[Create or link the report change request]
    sr -->|reject an unlinked correction| kept([Signed version unchanged])
    sr -->|reject a linked correction| ready
    sp -->|reject| kept
    sr -->|approve| stop[If a report awaits signing, stop it and withdraw its signatures] --> result[Create unsigned corrected result version] --> s2
    s2 --> ready{All corrected results and report correction approved?}
    link --> sp
    ready -->|yes| draft[Prepare replacement draft and fresh signing task]
    sp -->|approve| ready
    draft --> release[WF-06: review, approve, digitally sign when enabled, store PDF and issue]
    release -.->|digital signing fails| pending[Approval stands; replacement unissued; earlier report stays current]
    pending -->|retry same reviewed PDF| release
    release -->|issued| issued[Mark earlier report replaced and retain its file]
    issued --> notice[Notify customer and offer replacement PDF]
```

## SF-04 Sample retention, return and disposal

- **Trigger:** the report of a sample's test request is issued.
- **Result:** every sample that is not kept, or whose retention period is over, is disposed of with a record of when, by whom and how, unless the customer asked for a retained sample back after its retention period.
- **Stories:** US-T10, US-SD15.
- **Features:** [F-50](../reports/feature-list/readme.md#f-50-sample-retention-and-disposal).
- **States:** sample reported → retained → disposed or returned, or reported → disposed.
- **Starts from:** reported samples, kept and not kept, and samples of cancelled requests.
- **Main path:** A kept sample's retention period ends; it appears on the tester's daily to-do and the tester records its disposal.
- **Alternative paths:**
  - SF-04-A1: A sample that is not kept is disposed of right after its report; it appears on the tester's daily to-do until then.
  - SF-04-A2: A sample of a cancelled request is disposed of; one that reached the laboratory appears on the tester's daily to-do until then.
  - SF-04-A3: The customer asks for a retained sample after its retention period; sample delivery staff return it and record what, when, by whom and to whom, and the sample ends as returned.
- **Acceptance criteria:** See [Tester](laboratory_module/features/tester.md) and [Sample delivery staff](laboratory_module/features/sample-delivery-staff.md). Disposing of a sample with no method on it or its sample type is refused. A disposed sample cannot be disposed of again or changed back. A retained sample cannot be returned before its retention period ends.

```mermaid
flowchart TD
    subgraph lane26 ["Tester"]
        t1["Daily to-do: samples whose retention ends soon or has ended"]
        t2[Dispose of the sample by its method]
        t3[Record when, by whom and how]
    end
    subgraph lane66 ["Sample delivery staff"]
        d1[Return the sample and record what, when, by whom and to whom]
    end
    start([Report issued]) --> keep{Kept after testing?}
    keep -->|yes| retained[Retained until report date plus retention days] --> t1 --> t2
    t1 -->|customer asks for it back| d1 --> returned(["Sample returned"])
    keep -->|no| t2
    cancelled([Test request cancelled: SF-02 Order cancellation]) --> t2
    t2 --> t3 --> done(["Sample disposed; cannot be undone"])
```

## SF-05 Machine calibration and unavailability

- **Trigger:** calibration is absent or expired, maintenance is planned or overdue, or a machine breaks or enters repair.
- **Result:** new bookings use fit machines; affected not-started work is replanned on another machine linked to the same method, interrupted measurements are retained for assessment, and unserviceable work remains visible in the queue.
- **Stories:** US-AD09, US-AD10, US-T21, US-HD03, US-HD05.
- **Features:** [F-20](../reports/feature-list/readme.md#f-20-machines-calibration-and-maintenance).
- **States:** machine in use → under repair → in use; booking scheduled → proposed again → scheduled on another machine.
- **Starts from:** machines with scheduled bookings, calibration dates and service records.
- **Main path:** The administrator records downtime; not-started bookings return to the plan and move to another machine linked to the same method if available, with notices to the tester and head. Returning to use requires all calibration, maintenance and availability conditions to be satisfied, and after a repair a calibration or maintenance record dated after it.
- **Alternative paths:**
  - SF-05-A1: A machine with no currently valid calibration, including a never-calibrated machine, gets no new booking until valid calibration is recorded, and no booking ends after its calibration validity.
  - SF-05-A2: Separate windows warn 7 days before calibration, 7 days before maintenance and 7 days after repair by default; warnings do not override a block.
  - SF-05-A3: Planned maintenance reserves downtime; overdue maintenance blocks new bookings until recorded completion.
- **Exceptions:**
  - SF-05-E1: Without another machine linked to the same method, keep the work unplaced and notify its tester and head. Sales informs the customer if the expected return date is affected. The head may outsource the work to a subcontractor with the same method (WF-05); a different method needs an agreed revised quotation.
  - SF-05-E2: A breakdown or lost calibration interrupts a booking: the booking ends, its recorded data is kept as an interrupted result, and the head assesses it as usable, needing a retest or needing more sample. A retest is a new result with a new booking.
- **Acceptance criteria:** See [Administrator](laboratory_module/features/admin.md) and [Head of department](laboratory_module/features/head-of-department.md). A machine with proposed, scheduled or running bookings cannot be archived.
- **Paths in other flows:** SF-10 owns queue order and rescheduling; WF-05 owns outsourcing to a subcontractor with the same method.

```mermaid
flowchart TD
    subgraph lane29 ["Administrator"]
        a1[Record calibration, maintenance or repair availability]
        a2[Record service completion and valid calibration]
    end
    subgraph lane28 ["Head of department"]
        h1[Assess the interrupted result: usable, retest or more sample]
        h2[Review unplaced work and deadline risk]
    end
    subgraph lane27 ["Tester"]
        t1[Receive revised schedule or risk notice]
        t2[Retest as a new result with a new booking when required]
    end
    a1 --> q[Return affected not-started bookings to the plan]
    a1 -->|booking interrupted by a fault| h1 -->|retest| t2
    q --> other{Machine linked to the same method?}
    other -->|yes| t1
    other -->|no| h2 --> wait[Stay unplaced; Sales handles customer impact]
    serviced([Repair, maintenance or calibration done]) --> a2
    a2 --> fit{All booking conditions satisfied?}
    fit -->|yes| available[Machine can be booked]
    fit -->|no| blocked[No new booking until every condition is satisfied] --> a2
```

## SF-06 Accreditation and registration renewal

- **Trigger:** the laboratory receives an accreditation, a registration or a designation, or one of them nears its expiry.
- **Result:** reports carry the accredited and registered marks only while they are valid, and renewed dates restore them.
- **Stories:** US-AD08, US-AD28, US-LH18, US-LH19.
- **Features:** [F-41](../reports/feature-list/readme.md#f-41-accreditations-registrations-and-designations), [F-42](../reports/feature-list/readme.md#f-42-report-marks-and-expiry-warning).
- **States:** accreditation, registration or designation valid → expired → valid again when renewed.
- **Starts from:** accreditations, registrations and designations near and past their expiry.
- **Main path:** The administrator records each accreditation, registration or designation with its kind in one list and imports its scope lines identifying methods, parameters and sample types. An in-house sample test is accredited only when a valid line of an accreditation covers all three, allowing an ancestor sample type. An in-house sample test that no valid line of an accreditation, a testing activity registration or an environmental monitoring eligibility covers is locked until the Lab Head unlocks it with a reason; a designation never locks.
- **Alternative paths:**
  - SF-06-A1: A registration or designation warns before and on its expiry day; after it, its mark is no longer printed on the parameters its scope lines cover; renewing it prints the mark again.
  - SF-06-A3: Archiving or restoring a certificate recomputes accreditation for matching sample tests; validity dates still apply.
  - SF-06-A4: An open test that no valid line of any accreditation, testing activity registration or environmental monitoring eligibility covers any more is locked and its bookings that have not started go back to the plan; once the Lab Head unlocks it, it is planned again and reported without the accreditation mark. A test that loses its accreditation while a valid registration or eligibility still covers it is not locked; it is reported without the accreditation mark.
  - SF-06-A5: While an expired certificate's renewal is pending, the administrator marks it Renewal Pending: its tests go on unlocked, and the reports of results entered during the lapse are held from the customer until quality assurance approves a risk assessment naming the renewed, valid certificate.
- **Acceptance criteria:** See [Administrator](laboratory_module/features/admin.md). Importing a row without a code is refused; an omitted title defaults to its code. A subcontracted sample test is not within the laboratory's own accreditation scope. A method match alone is insufficient for an in-house sample test.

```mermaid
flowchart TD
    subgraph lane30 ["Administrator"]
        a1[Import scope lines of an accreditation, registration or eligibility]
        a2[Record registration or designation with its report mark]
        r1[Renew certificate dates]
        r2[Renew registration dates]
    end
    a1 --> c{A valid line of any accreditation, registration or eligibility covers the test?}
    c -->|yes| acc[Not locked; accredited only when the line is an accreditation's]
    c -->|no| noacc[In-house test locked until the Lab Head unlocks it]
    noacc --> r1 --> c
    a2 --> d{Registration valid?}
    d -->|yes| mark[Mark printed on the parameters its lines cover]
    d -->|no| nomark[Registration mark not printed]
    nomark --> r2 --> d
```

## SF-07 Result dates and priority orders

- **Trigger:** Sales prepares a quotation or changes its scope, a customer asks for earlier results, or a committed or internal result date needs review.
- **Result:** The customer has a feasible expected return date beside their requested date, internal due dates are derived or explicitly overridden, and accepted priority marks the tests urgent.
- **Stories:** US-C22, US-S21, US-S22, US-AD39, US-HD04, US-HD13, US-HD14.
- **Features:** [F-08](../reports/feature-list/readme.md#f-08-estimated-result-date-and-priority-check), [F-59](../reports/feature-list/readme.md#f-59-order-feasibility-answers).
- **States:** proposed return date → expected return date; automatic internal due dates recalculated, manual overrides retained; accepted priority → urgent tests.
- **Starts from:** quotations in preparation, authorized people and required resource schedules, and outsourced ways with transport and processing turnaround.
- **Main path:** The quotation shows the standard turnaround of its ways of testing, in working days from sample receipt, and the date results would be returned for samples picked up on the day Sales agrees with the customer when sending, later when the laboratory's load, including confirmed orders whose samples have not arrived, leaves the order's tests to finish later. Sales records the customer's requested date; when that estimate meets it, it becomes the expected return date, otherwise receiving the first sample fixes the expected return date at the receipt day plus the turnaround, or later under the same load. Automatic internal due dates follow the expected return date.
- **Alternative paths:**
  - SF-07-A1: A requested date earlier than the standard return date, and no earlier than the shortest priority turnaround the administrator allows, makes the order a priority request; the cart shows the priority surcharge. Sales accepts or declines it on the quotation after checking feasibility. Accepted priority adds the surcharge line and makes its tests urgent.
  - SF-07-A2: Adding a parameter updates the estimated return date.
  - SF-07-A3: The head changes an internal due date with a reason. Preserve it when the expected return date changes; recalculate only automatic dates. The feasibility check only reads: it uses company working days, holidays and leave, proposes the earliest feasible date and reserves or moves no bookings. An infeasible date may be kept with a reason and risk flag.
- **Exceptions:**
  - SF-07-E1: An expected return date becomes infeasible: Sales offers the earliest feasible replacement and records old date, new date and customer confirmation before changing it. If refused, Sales handles a cancellation request for the unfulfillable part; no automatic cancellation or way change.
  - SF-07-E2: The requested priority date is infeasible; Sales offers the earliest feasible date the check gives instead. A way of testing without a standard turnaround keeps the quotation from being sent until the administrator sets it.
- **Acceptance criteria:** See [Sales](ecommerce_module/features/sales.md), [Head of department](laboratory_module/features/head-of-department.md) and [SH-11](shared.md#sh-11-schedules-and-reminders). A date the laboratory cannot meet is not accepted as an expected return date; show the earliest feasible date. Missing outsourced turnaround means no complete estimate is available. An internal due-date override does not change the expected return date. A feasibility check reserves and moves no bookings. The customer sees the requested and committed dates, never an internal due date.
- **Paths in other flows:** SF-10 owns priority order and plan revisions; WF-05 owns outsourcing; SF-02 owns cancellation of an unfulfillable part.

```mermaid
flowchart TD
    subgraph lane31 ["Customer"]
        c1[Request a return date or priority]
        c2{Accept the proposed feasible date?}
    end
    subgraph lane32 ["Sales"]
        s1[Show the standard turnaround; check a priority date without reserving]
        s2{Requested date feasible?}
        s3[Offer earliest feasible date]
        s4[Record the requested date, the expected return date and any accepted priority]
    end
    subgraph lane33 ["Head of department"]
        h1[Review internal due dates and feasibility]
        h2[Keep a manual override with reason and risk flag when infeasible]
    end
    c1 --> s1 --> s2
    s2 -->|yes| s4
    s2 -->|no| s3 --> c2
    c2 -->|yes| s4
    c2 -->|no, the expected return date cannot be met| cancel([SF-02 cancellation request for unfulfillable part])
    s4 --> dates[Recalculate automatic dates and preserve overrides] --> h1
    h1 -->|override needed| h2
    s4 -->|priority accepted| urgent([SF-10 schedules urgent tests])
```

## SF-08 Laboratory setup

- **Trigger:** a laboratory starts using MediLab, or its catalog, people or rules change.
- **Result:** everything an order and its report need exists: the catalog with its ways of testing, prices and taxes, people and roles, approval chains, available report templates and settings.
- **Stories:** US-AD01, US-AD02, US-AD03, US-AD04, US-AD05, US-AD06, US-AD07, US-AD09, US-AD10, US-AD11, US-AD13, US-AD14, US-AD15, US-AD16, US-AD17, US-AD18, US-AD19, US-AD20, US-AD26, US-AD27, US-AD36, US-LH04, SH-03.
- **Features:** [F-01](../reports/feature-list/readme.md#f-01-catalog-structure-codes-and-archiving), [F-02](../reports/feature-list/readme.md#f-02-prices-taxes-and-service-packages), [F-19](../reports/feature-list/readme.md#f-19-people-roles-and-permissions), [F-21](../reports/feature-list/readme.md#f-21-locations-and-rooms), [F-22](../reports/feature-list/readme.md#f-22-settings-and-thresholds), [F-29](../reports/feature-list/readme.md#f-29-test-parameters-and-ways-of-testing), [F-31](../reports/feature-list/readme.md#f-31-chemicals), [F-33](../reports/feature-list/readme.md#f-33-approval-chains-and-signing).
- **States:** report template version draft → available → archived.
- **Starts from:** an empty laboratory with the modules installed.
- **Main path:** The administrator configures parameters, ways, explicit sample-type applicability, sampling requirements and prices. The Lab Head authorizes testers per parameter without validity dates. Regulation comparison limits are optional; the measurement-to-report flow works without them.
- **Alternative paths:**
  - SF-08-A1: The administrator creates a service package that follows a regulation; the customer orders it on a sample type of that regulation, unticking parameters, at the sum of the prices of the parameters kept.
  - SF-08-A2: The administrator gives a person a role; the person sees the menus of that role and no others.
  - SF-08-A3: A VAT rate changes from a date; quotations dated after it use the new rate.
  - SF-08-A4: The administrator sets the approval chain of a document type; its documents are signed level by level.
  - SF-08-A5: The administrator edits a report template version in ONLYOFFICE, previews it with its data bindings and makes it available for its language. Editing an available version creates a new draft, and archiving a version stops new drafts from using it; reports already made keep their exact version.
- **Acceptance criteria:** See [Administrator](laboratory_module/features/admin.md) and [Test reports](../specs/test-reports.md). A parameter without a price and tax cannot be added to a cart. Archiving a record still in use is refused with the list of what uses it. A code that already exists is refused. A template version missing required data bindings cannot be made available.

```mermaid
flowchart TD
    subgraph lane35 ["Administrator"]
        a1[Units, sample types and parameter groups] --> a2[Test parameters]
        a2 --> a3[Ways and explicit type applicability: unit, LOD, LOQ and default]
        a3 --> a4[Sampling requirements and required resources]
        a2 --> a5[Prices, taxes and service packages]
        a3 -.-> optional[Optional regulations and limits per parameter and sample type]
        a6[People, roles and approval chains]
        a9[Settings: deadlines, travel buffer and warning windows]
        a10[Report templates: edit, preview and make versions available]
    end
    subgraph lane45 ["Lab Head"]
        l1[Authorize each tester's parameters without expiry]
    end
    a6 --> l1
    a4 --> ready([Ready for testing and reports])
    a5 --> ready
    l1 --> ready
    a9 --> ready
    a10 --> ready
```

## SF-09 Customer support and feedback

- **Trigger:** a customer registers, contacts the laboratory through the portal, or a mandatory e-mail to them bounces.
- **Result:** the customer's account and contacts are kept, their questions are answered, a completed order can be rated, and a customer whose mandatory e-mail bounced still gets the notice.
- **Stories:** US-C01, US-C02, US-C03, US-C04, US-C05, US-C06, US-C20, US-C21, US-S03, US-S04, US-S20, US-S24.
- **Features:** [F-03](../reports/feature-list/readme.md#f-03-customer-accounts-and-profiles), [F-48](../reports/feature-list/readme.md#f-48-order-tracking-support-and-feedback).
- **States:** support request open → answered → closed; order completed → rated; e-mail address bounced → corrected → confirmed.
- **Starts from:** registered customers with completed and open orders, one of them with an e-mail address that bounces.
- **Main path:** A customer opens a support request about an order; the order's salesperson answers; the request is answered and the customer notified.
- **Alternative paths:**
  - SF-09-A1: A support request about no order is visible to every salesperson, and a task in the Sales queue, until one takes it.
  - SF-09-A2: A customer registers, keeps their profile and contacts, and uploads a logo.
  - SF-09-A3: Sales invites a customer to the portal and merges a duplicate profile.
  - SF-09-A4: The customer rates a completed order.
- **Exceptions:**
  - SF-09-E1: A mandatory e-mail bounces for good. The notice stays in the portal, and the salesperson of the order it is about, or the Sales queue, gets a task to contact the customer. The salesperson corrects the address; e-mails resume once the customer opens the confirmation link sent to it. The task is done when the customer sees the notice or the salesperson records how they reached the customer.
- **Acceptance criteria:** See [Customer](ecommerce_module/features/customer.md), [Sales](ecommerce_module/features/sales.md) and [SH-11](shared.md#sh-11-schedules-and-reminders). Rating an order that is not completed, or rating it twice, is refused. Another customer never sees the customer's support requests or feedback. No automatic e-mail goes to a bounced or corrected address before the customer opens its confirmation link.

```mermaid
flowchart TD
    subgraph lane36 ["Customer"]
        c1[Register, or accept the invitation from sales] --> c2[Keep the profile and contacts]
        c3[Open a support request, optionally about an order]
        c4[Read the answer]
        c5[Rate a completed order once]
        c6[Open the confirmation link sent to the corrected address]
    end
    subgraph lane37 ["Sales"]
        s1[Invite the customer and merge duplicate profiles]
        s2["Take the request: the order's salesperson, or anyone for no order"]
        s3[Answer]
        s4["Contact task: the order's salesperson, or the Sales queue"] --> s5[Reach the customer and correct the address]
    end
    s1 --> c1
    c3 --> s2 --> s3 --> c4
    c4 --> closed([Request closed])
    c5 --> rated([Feedback visible to sales and management])
    bounce(["Mandatory e-mail bounces; the notice stays in the portal"]) --> s4
    s5 --> c6 --> resumed([E-mails resume to the confirmed address])
```

## SF-10 Scheduling plan and revisions

- **Trigger:** testing work arrives, or urgency, a booking change, a result, a cancellation, resource availability or a customer date changes the plan.
- **Result:** Bookings of the agreed way reserve available testers and required locations, plus fit machines when needed; work is planned by priority, deadline risks remain visible until resolved, and no expected return date is passed without the customer's agreement.
- **Stories:** US-T03, US-T19, US-T20, US-T34, US-HD04, US-HD09, US-HD12, US-HD14, US-LH14, SH-11.
- **Features:** [F-27](../reports/feature-list/readme.md#f-27-urgent-tests-and-bumping), [F-28](../reports/feature-list/readme.md#f-28-deadline-and-machine-warnings), [F-61](../reports/feature-list/readme.md#f-61-combined-machine-runs).
- **States:** booking proposed → scheduled → in progress → done, or cancelled; plan revision proposed → approved by each affected department → applied, with moves that would miss an expected return date held back.
- **Starts from:** proposed and scheduled bookings, including bookings sharing a machine interval and ways without machines, with authorized testers and required resources.
- **Main path:** The plan places received, not-started work one at a time by priority class, urgent, due soon, then normal, then by expected return date and arrival, each in the earliest interval where its tester, machine when needed and required locations are free. An approved booking keeps those reservations together, then progresses through testing and result entry.
- **Alternative paths:**
  - SF-10-A1: A tester or head marks an eligible test urgent with a reason, or removes the mark; accepted priority also makes tests urgent.
  - SF-10-A2: The tester cancels their not-started booking, or the head moves or cancels it for the department, which pins it. Update all required reservations together; cancelling returns the sample test to the plan without cancelling it.
  - SF-10-A6: The tester asks the Lab Head, with a reason, to move their reserved booking to another free slot or machine, and keeps its slot until the Lab Head decides or the tester takes the request back. Only the Lab Head approves it, which moves and pins the booking even past its internal due date, flagging it at risk, or refuses it with a reason; the tester is told either way.
  - SF-10-A3: The head cancels a sample test with no approved result and a reason. Cancel its testing task and end only its own booking; bookings sharing its machine interval continue.
  - SF-10-A4: Moving a booking cancels its unsent old reminder and schedules the new one; send immediately inside the warning window and deduplicate the update.
  - SF-10-A5: Submitting the result or marking the measurement finished frees the machine before the booking's end.
- **Exceptions:**
  - SF-10-E1: Urgent work needs a slot that scheduled bookings hold: the recalculation becomes a plan revision listing every moved booking with its new slot, internal due date and expected return date. The head of each affected department approves the moves in their department, and their people are notified once applied; running bookings are never moved. A head who rejects the moves leaves the department's bookings in their slots; the urgent work stays unplaced with its deadline risk shown, and the head may free capacity with planned OverTime or another machine linked to the same method, or outsource the test (WF-05 Outsourced testing).
  - SF-10-E2: A move would pass its internal due date and so miss an expected return date: it is held back and its booking keeps its slot until Sales records the customer's agreement to a new date (SF-07); the other moves are recalculated without it. The head may instead free capacity with planned OverTime or another machine linked to the same method. Outsourcing to a subcontractor with the same method follows WF-05 and needs no customer agreement; a different method needs a revised quotation and customer agreement.
  - SF-10-E3: A sample test whose planned finish is after its internal due date, that no free slot lets finish by then, or whose booking overran sends an initial risk notice and daily consolidated summaries to its tester and head until resolved. Sales notifies the customer only when the expected return date is affected or at risk. An overrunning booking keeps its machine and flags the next bookings on it; sending the result or marking the measurement finished clears it.
  - SF-10-E4: Approved leave or a room-unavailable interval returns overlapping not-started bookings to the plan for head assignment or authorized claiming.
- **Acceptance criteria:** See [Tester](laboratory_module/features/tester.md), [Head of department](laboratory_module/features/head-of-department.md) and [SH-11](shared.md#sh-11-schedules-and-reminders). Marking a test urgent without a reason is refused. A tester cannot mark another person's task urgent. Running bookings, and bookings the head moved by hand, are never moved by a plan revision. Replanning preserves the accepted way and the bookings sharing a machine interval.
- **Paths in other flows:** WF-03 owns initial assignment and approving bookings; SF-05 owns machine faults and service availability; WF-05 owns outsourcing; SF-07 owns changes to the expected return date and internal due dates.

```mermaid
flowchart TD
    subgraph lane64 ["Tester"]
        t1[Start the booking] --> t2[Submit the result and free the machine]
        t3[Move or cancel own not-started booking]
        t4[Mark own test urgent with a reason]
    end
    subgraph lane65 ["Head of department"]
        h1[Move or cancel a department booking, which pins it]
        h2{Approve the moves of the department?}
        h4[Assess risk, leave or unavailable room]
        h5[Free capacity with OverTime or another machine]
    end
    q([Received, not-started work]) --> slot[Place by priority class, expected return date and arrival]
    slot -->|free slot| schedule[On the head's approval: reserve tester, required locations and machine if needed]
    schedule --> t1
    t2 --> done([Booking and result progress under their lifecycles])
    t3 --> sync[Update all reservations and reminders] --> slot
    h1 --> sync
    t4 --> slot
    slot -->|urgent work needs scheduled slots| revision[Plan revision lists every moved booking]
    revision --> h2
    h2 -->|approve| apply[Apply the moves; running bookings never move] --> schedule
    h2 -->|reject: bookings keep their slots| h5
    revision -->|a move would miss an expected return date| held[Hold it back; its booking keeps its slot]
    held --> date([SF-07 Sales asks the customer for a new date])
    held --> h5 --> slot
    schedule -.->|deadline risk or resource disruption| h4
    h4 --> slot
    h4 --> date
    h4 --> outsource([WF-05 handles outsourcing])
```


## SF-11 Laboratory file administration

- **Trigger:** a sample needs its folders, or a folder, membership, device or lock needs administration.
- **Result:** The sample's folders and members support testing, device access is controlled, and abandoned locks or unavailable folders can be addressed while stored versions remain traceable.
- **Stories:** US-HD15, US-T28, US-T29, US-AD29, US-AD30, US-AD31.
- **Features:** [F-58](../reports/feature-list/readme.md#f-58-devices-and-folder-administration).
- **States:** folder in use → turned off → in use, or archived; device signed in → revoked; lock active → released or expired.
- **Starts from:** samples without folders, folders with members and bound computers, and active or abandoned locks.
- **Main path:** The head of department creates a sample's raw-data and result folders and, as their owner, adds testers as members. Testers bind their authorized folders in Medilab Sync.
- **Alternative paths:**
  - SF-11-A1: A folder owner adds or removes members under the folder permissions.
  - SF-11-A2: A tester signs in on another authorized computer and binds their folders.
  - SF-11-A3: An administrator archives a folder and keeps its versions and retention information; archiving does not delete stored content.
  - SF-11-A4: An administrator turns a folder off; it refuses uploads and still allows downloads. Turning it on restores its availability.
- **Exceptions:**
  - SF-11-E1: A working file remains locked by someone who left; uploads stay refused until an administrator releases the abandoned lock.
  - SF-11-E2: A tester loses a computer; the administrator revokes that device, and the tester uses an authorized computer while their other devices keep working.
- **Acceptance criteria:** See [Laboratory files](../specs/laboratory-files.md), [Tester](laboratory_module/features/tester.md) and [Administrator](laboratory_module/features/admin.md). Uploading a file someone else has locked is refused. A revoked device can no longer sync, and the person's other devices keep working. A removed member's pending files are paused and nothing on their computer is deleted. A turned-off folder refuses uploads and still allows downloads.
- **Paths in other flows:** WF-04 owns saving, versioning, online editing and signing result files.

```mermaid
flowchart TD
    subgraph lane70 ["Head of department"]
        h1[Create sample raw-data and result folders] --> h2[Add testers as folder members]
    end
    subgraph lane71 ["Tester"]
        t2[Bind authorized folders in Medilab Sync]
        t3[Browse and download permitted files]
    end
    subgraph lane72 ["Administrator"]
        a1[Release an abandoned lock]
        a2[Revoke a device]
        a3[Turn a folder off or restore its availability]
        a4[Archive a folder]
    end
    h2 --> t2
    t2 --> work([WF-04 saves and versions files])
    work -.->|abandoned lock| a1 --> work
    a2 --> revoked[Revoked computer stops syncing; other devices continue]
    a3 --> downloads[Downloads remain available; uploads require active folder]
    downloads --> t3
    a4 --> retained([Keep stored versions and retention history])
```


## Related documents

- [Overview](index.md)
- [Laboratory overview](laboratory_module/overview.md)
- [E-commerce overview](ecommerce_module/overview.md)
- [Shared technical features](shared.md)
- [Business rules](../business/readme.md)
