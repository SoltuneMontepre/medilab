# Features of: Lab head

The lab head configures parameter authorizations, reviews laboratory-wide testing statistics, reviews approved results, including a Head of Department's self-approved entries, and signs reports. A lab head also has every feature of a [head of department](head-of-department.md), in every department.

## I. User stories

- **US-LH01** As a lab head, I want to see the test requests whose results are all approved, so that I know which reports wait for my signature.
- **US-LH02** As a lab head, I want to sign a test report, or reject it with a reason and the results to check again, so that only checked reports are issued.
- **US-LH03** As a lab head, I want to approve change requests on issued reports, so that a corrected report is issued as a new version.

- **US-LH04** As a lab head, I want to configure the parameters each tester is authorized to test, so that only competent people are scheduled.
- **US-LH05** As a lab head, I want to review results self-approved by a Head of Department when signing their report, so that those results receive final review before issue.
- **US-LH06** As a lab head, I want testing statistics for every department over a period, so that I can review the laboratory's workload and turnaround.
- **US-LH07** As a lab head, I want to assign the tasks of any department to a person of that department, and reassign them with a reason, so that work is handed down when its head of department is away.
- **US-LH08** As a lab head, I want to claim a waiting sample test of any department that I am authorized to test, and enter its result, so that I can take on testing work myself.
- **US-LH09** As a lab head, I want to book, approve, move and cancel the machine bookings of any department, and approve its plan revisions and the priority requests that move its work, so that testing stays scheduled when its head of department is away and no customer's date is put at risk unseen.
- **US-LH10** As a lab head, I want one live board of the whole laboratory, with each department's load today, so that I see where the laboratory needs help.
- **US-LH11** As a lab head, I want every machine's live status, the laboratory's workload on one timeline and each plan revision's moves before and after, so that I balance the machines and approve moves knowing what they change.
- **US-LH12** As a lab head, I want to plan any department's queue on its planning board, and route a test no department tests, so that its work is assigned and scheduled when its head of department is away and no test waits unseen.
- **US-LH13** As a lab head, I want to drag a later scheduled booking, or a whole shared run, into the time a measurement finished early freed on the planning board, so that the laboratory completes more sample tests the same day.
- **US-LH14** As a lab head, I want to be the only one who approves or refuses the reschedule requests testers send for their reserved bookings, so that resource conflicts and deadline risks are decided in one place.
- **US-LH15** As a lab head, I want to preempt a lower-priority booking that has not started, with a reason, so that urgent work takes its slot at once and Sales follows up the customer whose date it puts at risk.
- **US-LH16** As a lab head, I want to see what keeps an urgent or at-risk test from finishing in time, whether no usable machine, a full machine schedule, an unavailable room or the testers' hours, so that I know which resource to free.
- **US-LH17** As a lab head, I want to plan OverTime, add a machine or preempt a lower-priority booking from a test whose schedule is full, so that urgent work finishes in time.
- **US-LH18** As a lab head, I want an in-house test outside the accreditation scope locked until I unlock it with a reason, so that the laboratory works outside its scope only when someone answerable has decided to.
- **US-LH19** As a lab head, I want testing to go on while an expired certificate's renewal is pending, and its reports held from customers until the renewed certificate is valid and quality assurance approves a risk assessment, so that the laboratory keeps working without releasing results its accreditation did not cover.
- **US-LH20** As a lab head, I want to be the only one who can cancel a test request, as a last resort when nothing else can be done under unexpected circumstances, so that a request is never dropped while staff can still undo or resolve it.

## II. Feature details

### 1. Test reports (US-LH01 to US-LH03)

Follows [Reports and change requests](../overview.md#reports-and-change-requests) and [SH-07](../../shared.md#sh-07-signed-documents-are-locked).

| Rule           | Description                                                                                                                   |
| -------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| One report     | A test request has one report covering all its samples, in Vietnamese, English or both side by side, as the request asks.    |
| Signing        | Samples have no sign-off of their own; once all results of a request are approved, the next signature is the lab head's on the report. |
| Draft          | When every sample test of a request is approved or cancelled, the system creates the draft report and a Report signing task (Ký phiếu kết quả) for the lab head, due 24 hours later and done once the report is issued. |
| Authoring | ONLYOFFICE is optional. With it, generate the DOCX draft from an available template version and approved business data, then prepare its read-only PDF. Without it, render the read-only PDF with the system's built-in report, as **Print Draft** does, without the draft mark. Nobody edits the draft: its explanatory text comes from the template and the remarks of the approved results. Business values and approvers come from the structured records; their correction follows the result and report change rules. |
| Review and freeze | Review the prepared PDF, its approved results and any requested regulation basis before signing. With ONLYOFFICE, the Lab Head may choose another available template version, which prepares a new PDF for review. A mismatch with approved data blocks signing. Approval binds the prepared PDF and its source versions as specified in [Test reports](../../../specs/test-reports.md). |
| Draft correction | Before any signature, changing the template prepares a new PDF and requires a new review. Once signed at any level, the draft stays locked until signatures are withdrawn in the permitted order. After issue, a change request and replacement report are required. |
| Content | The report identifies the customer, request, receipt and issue dates, report number, samples and lab codes. For each sample, print its sample type, its test type as the groups of its reported parameters, received amount and condition, recorded analysis start and end dates, and report-relevant request or sample notes when provided. The result table prints parameter, measured result, unit and method. Comparison limits and conclusions appear only for the requested regulation scope, with wording limited to that scope and insufficient basis where applicable. Beside a sample's conclusion, print its basis, each compared regulation with the document that issued it and the clauses that set its limits, and the decision rule: a result passes when its measured value is within the limit, without taking measurement uncertainty into account. Below-LOD/LOQ text prints the snapshot threshold and unit. Print the actual result approvers, including a Head of Department who approved their own result, and the report signer; tester signatures stay internal. Cancelled tests are excluded. |
| Rejection      | The lab head can reject a report with a reason, naming the results to check again. Those results go back to their head of department's approval: their approvals are withdrawn while the signatures that sent them stand, the head is told the reason, and their sample tests, samples and request wait for approval again. The head approves each again, or rejects it to the tester, whose retest follows WF-04 Result entry and approval. The report waits until they are approved again; the lab head then reviews its new PDF in the same signing task. |
| Number and QR | The report number and the verification QR follow [Reports and change requests](../overview.md#reports-and-change-requests): the number has the form `00001.2612/KQ-VTT`, and the QR on the first page opens the report's own verification page. |
| Issued | Before PDF review, reserve the report number as specified in [Test reports](../../../specs/test-reports.md#preparing-the-pdf). After the final approval, digitally sign the prepared PDF when signing is on, store it, then issue the report and make its number official. When signing is off, store the approved prepared PDF and issue it without a digital signature. |
| Signing confirmation | With digital signing on, the lab head's signature on a report asks for no authenticator code: it goes straight to VNPT SmartCA, which on the phone opens the VNPT SmartCA app on the signing. Only when VNPT SmartCA fails, being unreachable, slow, in error, refusing the laboratory's credential or without a valid certificate, are they asked for a code of their signing authenticator, unless they gave one in the last minutes; the report is then issued at once with their signature in MediLab and the stamped PDF without a digital signature, which is never added later. The audit trail records the fallback and VNPT SmartCA's error. A refusal in the VNPT SmartCA app, or a signing not confirmed there in time, does not fall back. Every other signature, and every signature while digital signing is off, asks for the code first as usual ([Digital signing](../../../specs/digital-signing.md#signing-code-fallback)). |
| Pending digital signing | A VNPT SmartCA failure preserves the approvals and leaves the report unissued while signing is retried; a signing the certificate holder refused in the VNPT SmartCA app waits until someone retries it. It cannot be delivered or downloaded by the customer, sends no release notification and does not replace an earlier report. On the web, the lab head issues it with **Issue with Signing Code**, beside **Retry Digital Signing**, after a code of their signing authenticator, without trying VNPT SmartCA again and without a digital signature; the button is not shown to others, while a signing waits in the VNPT SmartCA app, after the holder refused it there, or once the prepared PDF is no longer current. The report's signing task stays open in the lab head's to-do list, where they open it to retry or issue it, until the report is issued. |
| Out-of-date signed PDF | A report signed but not issued whose prepared PDF no longer matches its sources, such as after a printed result's text or the customer changed, cannot be issued: MediLab withdraws its signatures, makes that PDF obsolete, returns the report to draft and prepares its PDF again, and the lab head signs the new PDF in a fresh signing task. |
| Change request | An issued report keeps its signed file while a change request is processed, and its results, on the web and on Medilab Mobile, stay the versions that file prints. Result corrections automatically create or link the report correction. After its required approvals and all corrected results are approved, create a replacement draft and a new signing task. Only issuing the signed replacement marks the old report replaced and notifies the customer that the new PDF is ready. Once the Lab Head approves the change request, the report's verification page still shows the report, its status and its PDF, and warns that it is being corrected under that change request, naming its code, and that a replacement will be issued. |
| Approval task | A change request on a result or a report, raised by a person or created by a correction of a printed result, gives the Lab Head a Change request approval task in their to-do list, due 24 hours later. It opens the change request at **Approve**, sits under the test request of the document to change, and is done once the Lab Head approves or rejects the request ([Reports and change requests](../overview.md#reports-and-change-requests)). |
| Regulation basis | Before issue, check regulation validity for every requested comparison. If a regulation expired during testing, the Lab Head confirms the applicable basis; testing may continue, but comparison is never silently dropped or switched. Sales obtains agreement for a changed comparison scope. |
| Pending corrections | Proposing a result correction stops the report's pending signing and returns it to draft; the report, initial or replacement, cannot be signed or issued until the correction is decided. A rejected correction gives it a fresh signing task. Rebuild it and create a fresh signing task once all corrected results are approved, including replacement reports. Old tasks cannot sign obsolete content. |
| Mobile | On [Medilab Mobile](../applications/medilab-mobile.md#signing-reports-and-change-requests-us-lh01-us-lh02-us-lh03), the lab head views a report's PDF, signs a report as on the web, rejects it with a reason and the results to check again, and approves or rejects change requests, also from their approval tasks. |

Acceptance criteria:

- A test request whose results are not all approved has no report waiting for the lab head.
- Approving the last result of a request, with its other tests approved or cancelled, creates the draft report and the lab head's signing task.
- A report prints the actual result approvers and report signer, keeps tester signatures internal and leaves out cancelled tests.
- Each sample's block prints its type, received amount and condition, recorded analysis start and end dates, and report-relevant notes when provided. Two samples with different details keep separate blocks.
- Nobody can edit a report draft; its explanatory text comes from the template and the remarks of the approved results.
- MediLab prepares the PDF of a report once its results are approved, and a new one after a rejection once the results it named are approved again; the Lab Head reviews it in the same signing task.
- Only the Lab Head, who signs the report, can have its PDF prepared again or choose another available template version, and not once any level has signed.
- Without ONLYOFFICE, the built-in PDF is prepared, reviewed, signed and issued like a converted one, and no template version can be chosen.
- A report whose business-data snapshot changed cannot be signed.
- Changing a draft's template invalidates its prepared PDF; the Lab Head reviews the newly prepared PDF before signing.
- Digital signing uses the PDF reviewed for that version, and customer downloads return the issued PDF without exposing the internal DOCX draft.
- A report without requested QCVN comparison contains measured results without a forced compliance conclusion.
- A report with expired regulation basis cannot issue its conclusion until the Lab Head confirms that basis.
- Rejecting a report without a reason or without naming a result is refused; the named results go back to their head of department's approval, and the lab head reviews the report again in the same signing task.
- After the final approval, the report is issued under the number in its reviewed PDF only after that PDF is digitally signed when signing is on and stored, in the request's language.
- The first report prepared in December 2026 by a laboratory whose document code is VTT is numbered `00001.2612/KQ-VTT`, the next `00002.2612/KQ-VTT`, and the first of January 2027 `00001.2701/KQ-VTT`.
- The head of a report prints its number as Số/No and its test request's code as Mã số/Code.
- Scanning the QR on an issued report opens its verification page without signing in and shows the issued PDF; scanning the QR of a replaced report warns that it was replaced and gives the replacement's number.
- An approved change request on a sent report makes its verification page warn that the report is being corrected, naming the request, while still showing the report and its PDF; a change request only requested or rejected gives no warning.
- Raising a change request on a result or a report gives the Lab Head a task in their to-do list that opens the request to sign; signing or rejecting it closes the task.
- A digital-signing outage preserves the approvals; only a successful retry on the still-approved candidate, or the lab head's signing code, permits issue, customer notification and replacement of an earlier report.
- A report pending digital signing keeps its signing task open; issuing it, by a retry or with the signing code, does the task.
- With digital signing on, the lab head signs a report without an authenticator code, and the report is issued once VNPT SmartCA signs its PDF.
- When VNPT SmartCA cannot be reached as the lab head signs, the lab head is asked for their authenticator code; after a good code the report is issued without a digital signature, is not digitally signed later, and the audit trail records VNPT SmartCA's error.
- A signing the certificate holder refused in the VNPT SmartCA app does not ask for a code; the report stays pending digital signing and **Issue with Signing Code** is not shown.
- The lab head issues a report pending digital signing with **Issue with Signing Code** and a good code; nobody else sees the button.
- A report pending digital signing whose prepared PDF went out of date returns to draft with its signatures withdrawn, gets a new PDF and a fresh signing task, and is issued once the lab head signs again.
- A corrected report is issued only after its corrected results and required change requests are approved and the Lab Head signs the replacement. The previous report is kept and marked replaced on issue.
- A report issued with 0.008 still lists 0.008 among its results after that result is corrected and after its replacement is issued with the corrected value.
- Rejecting a replacement report keeps its signing task until its results are approved again, even when the request is already reported or sent.

### 2. Parameter authorization (US-LH04)

| Rule | Description |
| --- | --- |
| Authorization list | The Lab Head maintains which parameters each person may test. Authorization is indefinite, without validity dates, and differs from application access permissions. Scheduling and claiming check this list. |

Acceptance criteria:

- A configured person remains authorized without renewal or an expiry date.
- A person not on the list for the parameter is not offered for assignment or allowed to claim it.

### 3. Final review of self-approved results (US-LH05)

| Rule | Description |
| --- | --- |
| Final review | The Head of Department may approve their own result entries. The Lab Head reviews those approved results when signing the report and may reject the report with a reason and the results to check again. No additional Lab Head result-approval step is required. |

Acceptance criteria:

- A Head of Department's self-approved result can enter a draft report; the report cannot be issued before the Lab Head reviews and signs it.
- Rejecting such a report returns the named results to their head of department's approval under the report-rejection rules.

### 4. Testing statistics (US-LH06)

| Rule | Description |
| --- | --- |
| Laboratory statistics | For a period and across all departments, show completed sample tests, on-time share, average receipt-to-approval time, overdue sample tests, retests and workload per person, using the same measures as [department statistics](head-of-department.md#6-testing-statistics-us-hd18). |
| Dashboard | The [testing dashboard](../../../specs/testing-dashboard.md) compares the departments for the period and narrows to one. |

Acceptance criteria:

- The Lab Head can view all departments together or filter a department for the same period.

### 5. Work of every department (US-LH07 to US-LH09)

| Rule | Description |
| --- | --- |
| Assignment | The Lab Head assigns and reassigns the tasks of every department under the same rules as a [head of department](head-of-department.md#1-work-and-schedule-us-hd01-to-us-hd05-us-hd12-us-hd14-us-hd19-us-hd21): the assignee belongs to the task's department and is authorized for its parameter, and a move needs a reason. |
| Claiming | The Lab Head claims the waiting testing task of any department's sample test whose parameter they are authorized to test, and enters its result as its tester. The Lab Head also enters the result of any department's in-house sample test without claiming its testing task, whoever it is assigned to. The result goes to the department's head for approval as any other. |
| Bookings | The Lab Head books, approves, moves and cancels the bookings of every department, decides the reschedule requests of testers ([US-LH14](#9-reschedule-requests-us-lh14)), and approves or rejects the moves of its plan revisions, those that combine runs included, under the same rules as a head of department. A booking the Lab Head places or moves by hand is pinned. |
| Priority requests | A priority request that moves other work or affects other customers, and one that cannot be met when Sales asks, waits under **Priority Reviews** with a task for the Lab Head. The review shows the impact, the departments it touches and each change: the order's own slots, and each test placed later with its machine and slot before and after, its internal due date and whether it stays in time, finishes late or is a scheduled booking that moves. For a request that cannot be met, the review shows the earliest date the laboratory can return the results and the changes that reach it. The Lab Head approves it, or refuses it with a note to Sales. Approving checks the schedule again: when the impact, the changes or the earliest date of a request that cannot be met differ, the review shows the new ones and waits. Approving moves nothing; Sales takes the final decision. Rules: [Priority requests](../../../specs/scheduling.md#priority-requests). |
| Result files | On a result's form the Lab Head uploads the proofs of a result to the sample's folders, as the tester does. A sample's folders the Lab Head is not a member of are joined from the form with **Join Folders**, and the folders a sample lacks are created with **Create Folders**. |
| Other work | The Lab Head takes every other action of a head of department in any department, under the same rules: approving or rejecting its results, changing a due date or priority, outsourcing a test straight away, as a member of every department, also while it is in testing without a result and before a department received its sample, once the laboratory holds it ([Outsourcing](head-of-department.md#3-outsourcing-us-hd10-us-hd11-us-hd13)), asking for a sample again, creating a sample's folders and assessing an interrupted result. A result the Lab Head entered still goes to the department's head for approval. The Lab Head approves the result of a test that no department tests: one whose accepted way, default in-house way and routed way have no department ([Result approval](../overview.md#results)). |
| Sample tests | On a waiting or assigned sample test's form, the Lab Head changes its way of testing to another in-house way of its parameter that applies to the sample's type, of the department of its testing task when it has one, and its quantity unless the sample's tests were agreed on the order. The method the customer accepted still holds. Bookings not started for the old method go back to the plan. |

Acceptance criteria:

- The Lab Head assigns a waiting task of any department to an authorized person of that department.
- Assigning a person of another department is refused.
- Sample tests of every department that the Lab Head is authorized to test show under To Claim, and the Lab Head claims them for themself.
- A sample test whose parameter the Lab Head is not authorized for is not offered to them.
- The Lab Head enters the result of an in-house sample test of any department that another tester claimed, or that nobody claimed.
- On a result's form the Lab Head joins the sample's folders and uploads a file to them.
- The Lab Head approves a slot a tester of any department picked by hand, which reserves it and notifies its tester, and allows a push-back for any department.
- The Lab Head books a queued testing task of any department for an authorized tester of that department with Book Machine.
- A testing task of any department whose tester proposed a slot waits in the Lab Head's department queue for approval.
- The Lab Head approves every move of a plan revision, whichever departments it affects.
- The Lab Head approves or rejects a result of any department, but not a result they entered.
- The Lab Head changes the due date or priority of a sample test of any department, asks for its sample again, creates its sample's folders and assesses its interrupted result.
- The Lab Head outsources a test whose sample the laboratory received before any department received it; the head of the department of its accepted way approves the subcontractor's result. A test whose sample is expected, being collected or on hold is not offered for outsourcing.
- A priority request that moves other work creates a review task for the Lab Head, which approving or refusing closes.
- Refusing a priority request without a note to Sales is refused.
- Approving a review whose schedule changed since it was checked shows the new changes and leaves it waiting.
- Sales, testers and sample delivery staff cannot open a priority review.

### 6. Operations board (US-LH10)

Follows [Operations board](../../../specs/scheduling.md#operations-board).

| Rule | Description |
| --- | --- |
| Laboratory board | The Tasks app opens on the laboratory's board: its figures and one list of what needs handling, most pressing first, and in tabs each department's load, every machine with its bookings and state, and the orders with their tests. |
| Filters | The Lab Head filters the board by department and by tester, and the list by its figures. |

Acceptance criteria:

- The Lab Head's board shows the machines past their end without scrolling.
- Selecting the overdue orders figure shows only the overdue orders; selecting it again shows the whole list.
- The Lab Head's board shows the machines of every department, a machine under repair hatched as not usable.
- Filtering by a department shows only its machines' bookings and its tests.

### 7. Machine status and lab workload (US-LH11)

Follows [Machine status and lab workload](../../../specs/scheduling.md#machine-status-and-lab-workload).

| Rule | Description |
| --- | --- |
| Machine status | The Lab Head sees every machine's live state, its runs now, when it is next free, its next run and its overdue or coming service, and filters the machines that are available, busy, past their end or out of use. |
| Lab workload | The Lab Head sees the bookings of the whole laboratory on a timeline by machine, tester or department, idle rows included, and filters urgent, at-risk, past-end, proposed and pinned bookings. |
| Schedule diff | Before approving a plan revision, the Lab Head sees each move from its old slot to its new one with its consequence, on the machines it touches. |

Acceptance criteria:

- A machine whose measurement runs past its end shows as past its end on Machine Status and on the Lab Workload.
- The Lab Workload by machine lists a machine with no booking in the period.
- A plan revision whose moves would pass their due date shows them held back and at risk on its diff.

### 8. Planning board (US-LH12)

Follows [Planning board](../../../specs/scheduling.md#planning-board) and the head of department's [Planning board](head-of-department.md#9-planning-board-us-hd24).

| Rule | Description |
| --- | --- |
| Any department | The Lab Head chooses the department to plan and has every action of its head there. |
| No department | Tests whose parameter has no way of testing in any department for the sample's type are listed on the board; the Lab Head routes each by choosing an in-house way. |
| Late bookings | The Lab Head drags a missed booking from the timeline's Late column onto its machine to reschedule it to the earliest free slot. |

Acceptance criteria:

- Choosing another department shows its queue, machines and testers only.
- A routed test goes to the department of the chosen way and is queued there once that department receives the sample; a head of department cannot route a test.

### 9. Pulling a run earlier (US-LH13)

Follows [Pulling a run earlier](../../../specs/scheduling.md#pulling-a-run-earlier).

| Rule | Description |
| --- | --- |
| Freed time | A booking finished before the end of its slot frees its machine, and, once no booking of its run still runs, the rest of its room reservations; the board draws it until it finished. |
| Dragging | The Lab Head drags a scheduled bar that has not started, one booking or a whole run, onto an earlier start on a machine linked to its method; while dragging, the board shows whether the slot is free, joins a run or why it is not. |
| Moving | Dropping moves every booking of the run together, pinned, with its testers' calendar events, room reservations and reminders, recalculates the plan and tells each tester, or moves nothing. |

Acceptance criteria:

- Finishing a booking early records when it finished and frees the rest of its room reservations once no booking sharing its interval still runs.
- The Lab Head drags a not-started scheduled booking or a whole shared run onto an earlier free slot on a linked machine; all its bookings move together and stay pinned.
- A head of department and a tester cannot drag a scheduled booking or run, and their request to pull one is refused.
- Dropping onto a machine that is not linked or out of use, a run without places, a time a tester of the run is busy or not working, or a time a room of its steps is booked is refused and moves nothing.
- A moved run updates each tester's calendar event, room reservations and reminders, recalculates the plan and tells each tester.

### 10. Reschedule requests (US-LH14)

Follows [Scheduling](../../../specs/scheduling.md#bookings).

| Rule | Description |
| --- | --- |
| Only the Lab Head | The Lab Head alone approves or refuses a reschedule request a tester sent for a reserved booking that has not started; a head of department and the tester see it but decide nothing. |
| Notice | Each request notifies the Lab Head with the requested slot and the reason, and lists the booking under **Requests** on the planning board and among the approvals waiting for them. It also puts a Reschedule request task (Yêu cầu dời lịch) in the Lab Head's queue, due 24 hours later, which opens the booking; a new request keeps the same task. Approving or refusing the request marks it done; the tester taking the request back, or the booking leaving its slot or being cancelled, cancels it. |
| Review | The booking's form and its details on the planning board show its current slot, the requested slot and machine, its tester, the reason and a warning when the requested slot ends after the internal due date. |
| Approving | Approving checks again that the booking has not started, that its test can still be booked and its tester is still authorized, and that its tester, the requested machine, calibrated and not in maintenance, and the rooms of its steps are free in the requested slot. It then moves and pins the booking with its calendar event, rooms and reminder, recalculates the plan and tells the tester. A slot ending after the internal due date is approved too and flags the test at risk. A slot taken meanwhile is refused, naming what is taken, and the booking keeps its slot. |
| Refusing | Refusing asks for a reason, keeps the booking in its slot and tells the tester why; the reason shows on the booking until the tester's next request. |

Acceptance criteria:

- Only the Lab Head sees and uses Approve Move and Refuse Move; a head of department and the tester are refused.
- Approving a free slot moves and pins the booking, its calendar event and its rooms, and tells the tester; a slot ending after the due date flags the test at risk.
- Approving a slot that was taken meanwhile is refused with what is taken, and the booking keeps its slot.
- Refusing without a reason is refused; refusing with one keeps the slot, shows the reason on the booking and tells the tester the reason.

### 11. Preempting a booking (US-LH15)

Follows [Preempting a booking](../../../specs/scheduling.md#preempting-a-booking).

| Rule | Description |
| --- | --- |
| Preempt Booking | On a scheduled booking that has not started, from its form or its details on the planning board, the Lab Head gives a reason and may name the higher-priority test the slot is for. The booking is cancelled at once, even when its test then misses its expected return date. |
| Timeline | The dialog shows the machines the named test can use up to a day after its due date, with the bookings that can be preempted marked by priority; the Lab Head chooses one with a click and sees what it frees and whether that is before the test is due. |
| Checks | A running, done, proposed or cancelled booking, a missing reason, or a booking whose test is not of a lower priority class than the named test is refused. |
| What follows | Only the booking is cancelled: its test and order stay open. Its machine, tester and rooms are freed, the plans are recalculated so the waiting urgent work takes the slot, the displaced test is placed again or flagged at risk, and its tester is told. Sales sees on the order how many tests were displaced and the earliest return date, and agrees a later date with the customer. |

Acceptance criteria:

- Only the Lab Head sees and confirms Preempt Booking; a head of department, a tester and Sales are refused.
- The dialog shows the bookings that can be preempted for the named test on their machines' timeline, chooses one with a click, and warns when it starts after the test is due.
- Preempting without a reason, a running booking, or a booking of an equal or higher priority than the named test is refused.
- Preempting cancels only the booking, frees its machine, tester and rooms, lets the urgent test take the slot, even when it already holds a later one, and tells the displaced tester.
- When the displaced test can no longer finish by its internal due date, its order shows how many tests were displaced and the earliest return date, and tells its salesperson, without a machine, tester, parameter or time of day.
- A later expected return date, or new capacity that brings the test back in time, clears the order's warning.

### 12. Full schedule (US-LH16, US-LH17)

Follows [Bottlenecks](../../../specs/scheduling.md#bottlenecks) and [Machine changes](../../../specs/scheduling.md#machine-changes).

| Rule | Description |
| --- | --- |
| Bottleneck | A test at risk, without a slot by its due date or whose tester is not free names what keeps it: no usable machine, the machine schedule full, a room unavailable or the testers' hours full, on its form and on the planning board. |
| Plan OverTime | For a full schedule, OverTime opens for the test's tester, the tester the plan holds for it, or the first person of the department authorized for it; saving it recalculates the plan at once. |
| Add machine | When no machine is usable or the machine schedule is full, the machines of the test's method open, where the Lab Head records a calibration or adds a machine linked to the method. Saving it recalculates the plans that use the method. |
| Preempt | For urgent work with a full schedule, only the Lab Head gives the test the slot of a lower-priority booking that has not started. |

Acceptance criteria:

- An urgent or at-risk test without a slot in time shows its bottleneck on the sample test form and in the planning board's details.
- From a full-schedule urgent test the Lab Head sees and opens Plan OverTime, Add machine and Preempt lower-priority booking; a head of department does not see Preempt, nor Add machine without the right to create machines.
- Saving OverTime from the board recalculates the department's plan and places the urgent test when its machine has room in the OverTime.

### 13. Tests outside accreditation (US-LH18)

Follows [Accreditation](admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45).

| Rule | Description |
| --- | --- |
| Locked | Once the laboratory has recorded an accreditation, a testing activity registration or an environmental monitoring eligibility, archived ones included, an in-house sample test that no valid scope line of those kinds covers and that is not unlocked is locked: it is not planned, booking it is refused and Enter Result is not shown. Its sample test, testing task and planning board line show Locked: outside accreditation, naming the method, parameter and sample type that no valid scope line covers. The test is judged by its chosen way of testing, or by its sample type's default way before one is chosen. The sample test list has Outside Accreditation and Locked filters, and the Lab Head unlocks the selected tests from the list's actions. A subcontracted test is never locked. Until the laboratory records its first record of a kind that locks, no test is locked; a designation never locks. |
| Becoming locked | A test that, while open, no valid line of any accreditation, testing activity registration or environmental monitoring eligibility covers any more, because a record expired, was archived, changed its kind or lost the scope line, or because its way changed to one no line covers, is locked from then; a test that loses only its accreditation while a registration or eligibility still covers it stays unlocked and is reported without the accreditation mark. Its bookings that have not started go back to the plan. A result already sent for approval is approved as usual. A test that only an expired certificate whose renewal is pending covers is not locked ([Accreditation lapse](#14-accreditation-lapse-us-lh19)). |
| Planning inside the scope | When the plan chooses a test's way of testing, it chooses only among ways that keep the test accredited, while one exists. A test the Lab Head unlocked may be planned on any way. |
| Unlock | Only the Lab Head and the administrator, who holds every permission, unlock, from the sample test or several selected in the list, with a reason. The test records who unlocked it, when and why, and its history keeps it. An unlocked test stays unlocked whatever happens to the certificates afterwards. |
| Still not accredited | Unlocking lets the work go ahead; it does not accredit the test. Its report prints no accreditation mark for it, and the customer never sees the lock or the reason. |
| Other ways | Instead of unlocking, the head of department or the Lab Head can choose an accredited or a subcontracted way, by the rules of [Unavailable default](admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45); a way with another method after the quotation was accepted needs a revised quotation. |
| Order | Confirming an order is not held by its Not accredited lines; their sample tests are locked when created. |

Acceptance criteria:

- An in-house sample test whose method a valid certificate lists, but not for its parameter or sample type, is locked: the plan proposes no booking for it, booking it by hand is refused and its tester sees no Enter Result.
- Unlocking without a reason is refused; with one, the test can be planned and booked, and shows who unlocked it, when and why.
- A head of department cannot unlock a test; the administrator can.
- Before the laboratory records any certificate, no test is locked; recording the first one locks the open in-house tests it does not cover.
- An unlocked test prints on its report without the accreditation mark.
- A certificate that expires while its test is booked for tomorrow locks the test and returns the booking to the plan; a test unlocked before stays unlocked.
- A locked test changed to a subcontracted way is no longer locked, without an unlock.

### 14. Accreditation lapse (US-LH19)

Follows [Accreditation certificate](admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45).

| Rule | Description |
| --- | --- |
| Renewal pending | The administrator marks Renewal Pending on an active certificate whose last valid day has passed while its renewal is under way, with the certificate's Mark Renewal Pending button; the certificate then shows the status Renewal Pending. Until then the certificate's lapse locks its open tests as any expiry does. |
| Testing goes on | An open in-house test that no valid certificate covers but an active certificate with Renewal Pending covers is not locked: it is planned, booked and tested as usual. It is not accredited. Its sample test, testing task, booking and result show Accreditation lapsed: renewal pending, naming the certificate. |
| During the lapse | A result entered while its test relies on a certificate with Renewal Pending records that certificate. |
| Held report | A report with such a result is held for accreditation: once issued, its delivery cannot start, it cannot be recorded as delivered, the customer's portal does not offer it and the customer is not told it is ready. The report list shows its delivery as Held for Accreditation. Internal work on the report, its signing and issuing included, goes on as usual. |
| Risk assessment | Quality assurance records a risk assessment for the lapsed certificate: the renewed certificate and how the lapse affects the results entered during it. It lists the reports it holds. Only a person whose role may approve risk assessments approves it, once the renewed certificate is active and valid that day. One approved assessment closes a lapse; an approved one cannot be changed. |
| Release | Approving the assessment releases its reports that nothing else holds: the customer is told each issued one is ready, as on its issue. It also clears Renewal Pending on the lapsed certificate, so its open tests that the renewed certificate does not cover are locked from then. |
| Accreditation mark | Releasing a report does not change whether its tests print as accredited; each test keeps the determination it had when it was approved. |

Acceptance criteria:

- An expired certificate marked Renewal Pending leaves its open tests unlocked and not accredited; without the mark they are locked.
- A report with a result entered during the lapse is issued but cannot be delivered and is not in the customer's portal.
- Approving a risk assessment is refused while its renewed certificate is not valid that day, and to a person whose role may not approve.
- Approving it releases the held report, tells the customer, and clears Renewal Pending on the lapsed certificate.
- A report whose results were all entered before the lapse is not held.

### 15. Cancelling a test request (US-LH20)

| Rule | Description |
| --- | --- |
| Last resort | Only the lab head, who holds the `cancel` permission of test requests, can cancel a test request, in any stage before it is completed, when nothing else can be done: staff do not cancel it from the request. The button is hidden and the action refused while a sample of the request is being collected: undo the start of the collection, or record it as failed, first. |

Acceptance criteria:

- A person without the `cancel` permission does not see Cancel on a test request and is refused when calling it.
- The lab head cancels a confirmed request, and is refused while its samples are being collected.

## III. Related documents

- [Laboratory overview](../overview.md)
- [Head of department](head-of-department.md)
- [Approval and signing chain](../../../business/approval-and-signing-chain.md)
- [Medilab Mobile](../applications/medilab-mobile.md)
- [Test reports](../../../specs/test-reports.md)
