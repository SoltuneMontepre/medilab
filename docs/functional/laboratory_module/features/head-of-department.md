# Features of: Head of department

The head of department runs the testing work of one department: they assign its tasks, manage its schedule, decide on outsourcing, approve its results and handle samples that arrive insufficient. A head of department also has every feature of a [tester](tester.md).

## I. User stories

### Work and schedule

- **US-HD01** As a head of department, I want to see my department's queue of testing tasks with their due dates, so that nothing waits unnoticed.
- **US-HD02** As a head of department, I want to assign a sample's testing tasks, or a single task, to a person in my department, and reassign them with a reason, so that every test has someone responsible.
- **US-HD03** As a head of department, I want to see my department's machine schedules and the people's schedules, so that I can balance the work.
- **US-HD04** As a head of department, I want to move or cancel a booking of someone in my department, so that I can handle absences and incidents.
- **US-HD05** As a head of department, I want to see the scheduler's outsourcing suggestions for tests that cannot finish in time in-house, so that they still meet their due date.
- **US-HD12** As a head of department, I want urgent work to get the earliest feasible slot through a plan revision I approve for my department, moving bookings that have not started out of its way, so that a sample needed right away is tested right away.
- **US-HD14** As a head of department, I want to see my department's tests at risk of missing their due date, so that I can move work, free capacity or outsource in time.
- **US-HD19** As a head of department, I want feasible bookings of my department reserved without my approval, and to approve only a slot a tester picked by hand, so that work is booked without waiting for me.
- **US-HD20** As a head of department, I want the plan to measure tests of one method together and to propose combining runs for me to approve, so that machines run fewer times without missing a due date.
- **US-HD21** As a head of department, I want to book a testing task's machine slot for a tester from the department queue or the machine schedule, so that the work is assigned and reserved in one step.
- **US-HD22** As a head of department, I want one live board of my department: the machines, their bookings and state, the tests most at risk and the work waiting for my approval, so that I see where to act.
- **US-HD23** As a head of department, I want my department's workload on one timeline, each plan revision's moves before and after, and to see whether a slot is free while I book it, so that I place and approve work without trial and error.
- **US-HD24** As a head of department, I want to plan my department's queue on a board, in priority order beside the machines' and testers' timelines, booking a test by dragging it to a slot, assigning the suggested testers at once after a preview and seeing the ways out for a test that cannot finish in time, so that I assign and schedule the work in one place.

### Samples and results

- **US-HD06** As a head of department, I want my department to record that it received a sample handed over to it by scanning the sample's label, so that the handover is on record.
- **US-HD07** As a head of department, I want to ask for an insufficient sample to be collected again, so that its tests can go ahead.
- **US-HD08** As a head of department, I want to approve or reject the results of my department with a reason, so that only checked results reach the report.
- **US-HD09** As a head of department, I want to cancel a sample test of my department with a reason, so that a test that cannot be done does not hold up the report.

### Outsourcing

- **US-HD10** As a head of department, I want to accept an outsourcing suggestion and put its sample tests in a dispatch to the subcontractor, so that tests that cannot finish in time in-house still meet their due date.
- **US-HD11** As a head of department, I want to see when a dispatch was sent, who or which delivery service took it, and when its results are expected back, so that the outsourcing schedule shows where every outsourced test is.
- **US-HD13** As a head of department, I want to outsource a test of my department straight away with a reason, without waiting for an outsourcing suggestion, so that an emergency is handled when required in-house resources cannot meet the date.

### Laboratory files

- **US-HD15** As a head of department, I want to create the raw-data and result folders of a sample, so that its testers save their files in the right place.
- **US-HD16** As a head of department, I want to sign or reject a version of a result file with a reason, so that the file a report relies on is approved.

### Mobile

- **US-HD17** As a head of department, I want to assign my department's tasks and sign or reject its results on my phone, so that work and results do not wait while I am away from my desk.

### Testing statistics

- **US-HD18** As a head of department, I want testing statistics for my department over a period, so that I can review turnaround, overdue work, retests and workload.

## II. Feature details

### 1. Work and schedule (US-HD01 to US-HD05, US-HD12, US-HD14, US-HD19, US-HD21)

Follows [Testing work and scheduling](../overview.md#testing-work-and-scheduling), [Scheduling](../../../specs/scheduling.md) and [SH-11](../../shared.md#sh-11-schedules-and-reminders).

| Rule                | Description                                                                                                             |
| ------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Queue | Testing tasks queue by department. The head assigns them or an authorized tester claims them; team membership does not create a separate testing queue. A testing task whose tester proposed a slot waits in the queue of the head and the Lab Head until one of them books it or returns it to the plan. |
| Assignment | The head assigns a sample's department tasks or one task to a person authorized by the Lab Head for each parameter, from the tasks or from a test on the sample's Tests tab. When assigning a sample, each of its tasks can go to a different person, and each is offered only the people authorized for its own parameter. A testing task of a split sample shows the code of the portion its test uses, in the task list, on the task and in the assign dialog. The department's plan proposes a booking for the agreed way. Reassignment to another person requires a reason, which the new tester's notice gives and the sample test's form shows. A testing task stays in the department of its way of testing and goes only to a person of that department, or to the Lab Head; the assign dialog shows only that department. Another task moved to another department also requires a reason, and a head who moves one still reads it, but no longer changes it, so its form stays open, read-only. |
| Adjusting | The head moves or cancels not-started bookings of the department. Changes synchronize its tester, machine when needed and required location reservations; cancelling asks for confirmation first and returns its sample test to the plan without cancelling it. A booking the head places or moves by hand is pinned: plan revisions do not move it and report a conflict instead. |
| Booking approval | The department's plan places a booking for each assigned or claimed task. When it is feasible before the due date, it is reserved at once: its tester, machine when needed and required locations together, and the tester is notified. A slot its tester proposed by hand stays pinned for the head's approval, or the Lab Head's; the head may instead return it to the plan, which places it again. A tester's proposed slot sends the head the `machine_booking.proposed` notification. |
| Booking for a tester | Book Machine, on a testing task in the department queue, on the task's form and on a proposed booking in the machine schedule, opens a dialog with the plan's tester, machine and start. The head chooses an authorized tester of the department, a machine linked to the booking's testing method and a start; a tester other than the task's assignee needs a reason. Booking assigns the task to the tester, places the booking there and approves it, or does nothing when the slot is not free. It is offered once the department has received the sample. |
| Marking urgent      | The head can mark any test of the department urgent, stating why, or remove the mark, as the tester does ([US-T19](tester.md#1-planning-us-t01-to-us-t04-us-t19-to-us-t21-us-t31)). |
| Outsourcing | The scheduler suggests viable subcontracted ways with the same parameter and method when in-house resources cannot meet the due date. When only the assigned tester is not free before it, the test says so instead, for the head to assign another tester or plan OverTime. The head reviews them; outsourcing is internal and needs no customer agreement. |
| Plan revisions | A recalculation that moves scheduled bookings, such as when urgent work needs a slot others hold, is a plan revision. It lists every moved booking with its new slot, internal due date and expected return date, and the head approves the moves in the department. A head who rejects them leaves the department's bookings in their slots; the urgent work stays unplaced with its deadline risk shown until the head frees capacity or outsources it. A move whose planned finish passes its internal due date would miss an expected return date: it is held back, and its booking keeps its slot, until Sales records the customer's agreement to a new date; the other moves are recalculated without it and can be applied. A running booking is never moved. Recording OverTime recalculates the plan, and the head approves the new revision. |
| Deadline risk | Notify the head initially and in a daily consolidated summary while a risk remains. The queue and schedules show affected tests. Sales informs the customer when the expected return date is affected or at risk. |
| Freeing capacity | Instead of waiting for a customer's agreement, the head may free capacity, such as with planned OverTime or another machine linked to the same method, and recalculate, or outsource the test to a subcontractor with the same method. A different method still needs a revised quotation and customer agreement. |
| Due date override | The head may change an internal due date with a reason. Preserve the override when the expected return date changes, recalculate only automatic dates and report conflicts. The open testing task of the test is always due at the test's internal due date, whichever changed it. Feasibility checks only read: they use the company calendar and holidays, give reasons and the earliest feasible date, and reserve or move no bookings. An infeasible internal date is refused unless the head keeps it at risk with a reason and risk flag; it implies no reserved resources. |
| Outside working hours | The head records planned OverTime for a tester, an outside-hours interval and a reason, without an HR overtime shift; the tester can then be booked in that interval. The scheduler never creates, moves or recalculates OverTime: moving or cancelling a booking leaves it for the head to change. OverTime extends only the tester's availability; machines and locations keep their own. Actual overtime and payroll are outside scope. |
| Overrun | For a measurement in progress past its end, the head accepts the end its tester expects, sets another, or marks the end unknown. The tester's report puts an Overrun review task (Xem xét quá giờ) in the department's queue, due 2 hours later by default, and gives it straight to the department's head; the decision marks it done, and the measurement ending first cancels it. An approved end holds the machine until then and recalculates the department's plan; an unknown end holds it until the measurement is finished, and orders that need the machine are not yet assessable. Scheduled bookings never move by themselves. |
| Disruption | Downtime, an unavailable room or approved leave returns affected not-started bookings to the plan and notifies the head for reassignment or authorized claiming. Replan only on another machine linked to the same method. A machine that breaks down or loses calibration during a booking ends it; the head assesses the interrupted result as usable, needing a retest or needing more sample. The interruption puts an Interrupted result assessment task (Đánh giá kết quả bị gián đoạn) in the department's queue, due 24 hours later by default, and gives it straight to the department's head; the assessment marks it done, and cancelling the test cancels it. A retest is a new result with a new booking. |

Acceptance criteria:

- A testing task in the department queue disappears from the queue once assigned, and appears in the assignee's to-do list.
- Assigning a sample assigns all of its testing tasks in the department to the chosen person, who is notified.
- Assigning a sample split into two portions, whose tests nobody is authorized for together, gives each task to a person authorized for its own parameter; each task shows its portion's code.
- Assigning a test whose plan slot is free by its due date reserves it at once and notifies its tester.
- Book Machine on a queued testing task assigns it to the chosen tester and schedules its booking on the chosen machine and start, notifying the tester; a taken slot or a machine not linked to the method is refused and changes nothing.
- Booking a task for a tester other than its assignee without a reason is refused.
- A tester proposing a slot notifies the head of the department.
- A testing task whose tester proposed a slot shows in the department queue of the head and the Lab Head, and leaves it once the booking is approved or returned to the plan; other testers do not see it there.
- An infeasible proposed booking cannot be approved: it stays proposed for the head's review, with its sample test flagged at risk.
- Approving the expected end of a measurement past its end lets the plan place work on its machine from that end; marking it unknown keeps the machine held, and an order that needs it answers In time as not yet assessable.
- A tester cannot approve a slot they picked by hand; only the head or the Lab Head does.
- Reassigning a task to another person or department without a reason is refused; the reason is kept on the task.
- Moving a testing task out of the department of its way of testing is refused, in the assign dialog, on the phone and by any other write.
- Giving a testing task to a person of another department is refused the same way.
- A head of department sees the bookings of their department's people and machines, not those of other departments.
- A test whose required in-house resources cannot meet its due date shows viable outsourcing alternatives; a way that needs no machine is checked against its tester and required locations.
- A plan revision for urgent work proposes it in the earliest feasible slot and lists the bookings it moves with their new slots; their people are notified once it is applied.
- A head approves only the moves of their own department in a plan revision.
- Rejecting a plan revision leaves the department's bookings in their slots and keeps the urgent work flagged at risk.
- A running booking is not moved by a plan revision.
- A move whose planned finish passes its internal due date is held back, and its booking keeps its slot, until Sales records the customer's agreement to a new date.
- A booking the head moved by hand stays where it is when the plan is recalculated, and the conflict is reported.
- A missed booking its own tester rescheduled is not pinned, and a revision may move it.
- GC-01: urgent X displaces Z and Y; Y's move is held back and so is Z's; X is flagged at risk until the head records OverTime, after which the revision puts X, Z and Y before the end of Wednesday and the head approves it without asking any customer.
- A risk sends an initial notice and remains in daily consolidated summaries until resolved.
- A manual due-date override survives a customer-date change; automatic dates are recalculated.
- A tester can be booked outside normal hours only within planned OverTime the head recorded; moving that booking leaves the OverTime unchanged.
- Approving leave returns overlapping not-started bookings to the plan without assigning another tester.
- A non-working day is reported according to the company calendar; a public holiday the administrator marked as a working day is accepted.
- A feasible date is accepted when a free slot exists, or simulated moves can make room without missing other tests' due dates; checking the date moves no bookings.
- A date with no feasible slot is reported with reasons and the earliest feasible date. Keeping it requires the head's reason and a visible risk flag.

#### Combined runs (US-HD20)

Follows [Combining runs](../../../specs/scheduling.md#combining-runs).

| Rule | Description |
| --- | --- |
| Joining | The plan puts a normal or due-soon test in a not-started interval of the same machine and method with places left, when it still finishes by its internal due date and no other test is put at risk by it. |
| Combining | A recalculation may propose a plan revision that moves the scheduled, not-started bookings of whole runs into other runs of their method, with the number of runs it saves. Pinned bookings, runs without a machine and runs holding another department's bookings stay. |
| Approving | The head approves or rejects it, as any plan revision; the Lab Head may too. Approving recalculates first and opens the new revision when the result changed. Applying moves every booking or none, and tells each tester once. |
| Rejecting | A rejected combination is not proposed again while its runs stand where they are. |

Acceptance criteria:

- Two runs of one method that fit in one are proposed as one, with one run saved; applying it leaves one run.
- A combination never moves a pinned booking, never fills a run beyond its capacity and never moves a test past its internal due date, counting its steps in a location.
- A booking that moved, a tester no longer authorized or a destination no longer free refuses the whole revision.
- After a combination is applied, the next recalculation proposes none.
- Urgent work replaces an open combination with its own revision.
- Sales does not see a combination.

### 2. Samples and results (US-HD06 to US-HD09)

Follows [Reception](../overview.md#reception), [Results](../overview.md#results) and the [approval and signing chain](../../../business/approval-and-signing-chain.md).

| Rule          | Description                                                                                                  |
| ------------- | ------------------------------------------------------------------------------------------------------------ |
| Handover | Handing a sample over to the department puts a Department receipt task (phòng ban tiếp nhận mẫu) in the department's queue, due 4 hours later by default, and notifies its people. A person of the department records when and by whom it received the sample by scanning its label, or the label of the department's own portion of a split sample, through the web interface, or with **Receive** on the handover, which the task opens and the list of handovers and the sample's handovers offer to the department's people; either ends the task. Cancelling the sample, or every test of it the department does, cancels the task. Scanning the label of a sample the department already received keeps the first receipt and warns when and by whom it was received. |
| Collect again | Asking for an insufficient sample, or for a sample whose delivery to a subcontractor failed, to be collected again, on the web or from the sample whose label they scan in Medilab Mobile, schedules a sample collection task for sample delivery staff. The sample waits on hold with its lab code, sample tests and testing tasks. A sample put on hold insufficient puts a Recollection request task (Yêu cầu lấy lại mẫu) in the queue of each department that tests it, and a failed delivery in that of each department of its dispatched tests, due 24 hours later by default, and gives it straight to the department's head. Asking marks the sample's tasks done; the sample being cancelled, more of it arriving, or its tests going in another dispatch or being cancelled cancels them. |
| Approval | The head signs or rejects results at the result approval level, recording a rejection reason. They may approve a result they entered, including when they are the department's only result signer. On the result's form they open the Word, Excel, PowerPoint and PDF files of the sample's folders they are a member of read-only in the browser viewer, without downloading them. The Lab Head reviews the approved results and signs the report before issue. |
| Approval task | Sending a result tested in the laboratory puts a Result approval task (Phê duyệt kết quả) in the queue of the department that tested it, due 24 hours later, and gives it straight to the department's head when they may approve the result, or else to the only person of the department who may, so it does not wait for the testers, who cannot. It is done when the result is approved or rejected and cancelled when the tester withdraws the result. The Lab Head's report rejection gives the head a new one for each result it sends back. |
| Cancelling    | The head cancels a sample test of the department that has no approved result, with a reason. Cancelling is offered only on a test the head's department is testing. Its testing task and its own booking end, and the report leaves it out. Bookings sharing its machine interval continue unchanged. |

Acceptance criteria:

- Scanning a sample's label, or the label of the department's own portion of it, records the handover for the scanner's department and puts the department's testing tasks for the sample in its queue; scanning it again adds none and warns that the department already received it. A person outside the department is refused, and so is the label of another department's portion.
- Handing a sample over to the department queues a receipt task for it and notifies the department's people; **Receive** on the handover records the receipt like scanning the label, and either ends the task. **Receive** is offered and allowed only to the department's people.
- Asking for a sample to be collected again creates a sample collection task and records who asked and when.
- A sample put on hold insufficient, or whose delivery failed, gives the head of the department a recollection request task; asking for the sample marks it done, and more sample arriving or the sample being cancelled cancels it.
- The head of the department that tested a result is notified when its tester submits it for approval, and finds its approval task in their to-do list without claiming it.
- Approving or rejecting a result marks its approval task done; withdrawing the sent result cancels it, and sending it again opens a new one.
- Rejecting a result sends its sample test back to testing, opens a new testing task for it assigned to the same tester, or in the department's queue when that tester left the department or is no longer authorized for its parameter, tells them the reason and proposes a new booking for the retest in the department's plan.
- Once every result of a sample is approved, the sample is completed.
- A head can explicitly approve a result they entered; it still needs the Lab Head's report signature before issue.
- A result sent with a sanity warning shows the warning to the head who approves it.
- A head who opens a Word, Excel, PowerPoint or PDF file of the sample's folders from the result's form sees it in the browser viewer and cannot change it there.
- Cancelling a sample test without a reason is refused; a cancelled test does not appear on the report.
- A sample whose remaining tests are all approved is completed even if others were cancelled.

### 3. Outsourcing (US-HD10, US-HD11, US-HD13)

Follows [Testing work and scheduling](../overview.md#testing-work-and-scheduling) and the [subcontractor rules](admin.md#3-subcontractors-us-ad12).

| Rule        | Description                                                                                                                 |
| ----------- | --------------------------------------------------------------------------------------------------------------------------- |
| Accept | Accept an outsourcing suggestion for a subcontracted way with the test's parameter and method; the customer is neither told nor asked. The head then puts its sample tests in the subcontractor's draft dispatch. |
| Dispatch | A dispatch holds one subcontractor, sending and due dates, the sample tests sent, the subcontractor's report, and sample delivery staff or a delivery service and tracking number. The way's turnaround includes transport and processing. When the dispatch is carried, the system records the date sent, who took it and the expected date, the date sent plus the way's turnaround, and notifies the subcontractor's people ([Subcontractor](subcontractor.md#2-notifications-us-sub03)). Sample delivery staff who hand it to a delivery service record the service and its tracking number. A printed dispatch shows its code, the subcontractor, the sending and expected dates and the carrier, and for each sample test the lab code, sample type, parameter, method and due date, never the customer, the order or prices. The head attaches the subcontractor's report to the sent or received dispatch; only people who edit dispatches read it. |
| Subcontractor | The head outsources to a subcontractor in use under its contract; its accreditation is not checked. A sent dispatch is received and its results approved. |
| Receipt | The subcontractor confirms receipt of a sent dispatch on the portal, which marks it received and notifies the head; for a subcontractor that does not use the portal, the head marks it received. Results are entered only once the dispatch is received. |
| Failed delivery | A dispatch is sent once its carrier takes it. A delivery that fails cancels the sent dispatch with the carrier's reason, before any result, and its tests stay outsourced. Once the same sample is received again through WF-02 Sample reception and handover, the head puts them in a new dispatch. |
| Emergency | The head may initiate outsourcing for a waiting, assigned or in-testing test with a reason, without waiting for a scheduler suggestion. Only the department testing a test with no suggestion, and the [Lab Head](lab-head.md), who belongs to every department, see the emergency action, and its reason is shown on the test. Before a department received the sample, the department testing it is the one whose head approves its result, below. The head chooses a subcontracted way with the test's parameter and method; the customer is neither told nor asked. Its not-started bookings are cancelled and its sample tests go in a draft dispatch. |
| Where | The head outsources a test from the row of the test on its sample's Tests tab, from the test itself, from the outsourcing suggestions and from the planning board, and a person who reads test requests, such as the Lab Head, also from the row of the test on its test request's Tests tab; each opens the same dialog, which then opens the subcontractor's draft dispatch. |
| No result | A test is outsourced only while it is waiting, assigned or in testing and has no result, also one whose rejected result stays on record; every place hides the Outsource action otherwise. A test in testing without a result, such as one whose machine broke down during the measurement, may still be outsourced: its running booking ends at once, which frees its machine and rooms from then on, its testing task is closed and the started measurement is not recorded. |
| Sample held | A test is outsourced only once the laboratory holds its sample: from its receipt, while it is received, in a department or in testing, also before a department received it. While the sample is expected, being collected or on hold, every place hides the Outsource action and outsourcing is refused, from a suggestion, straight away or from the planning board. |
| Approval task | When the subcontractor enters a result, the system puts an approval task in the queue of the department of the person who outsourced the test, or of the department the test belongs to when the Lab Head outsourced it, and gives it straight to the person who outsourced the test when they may approve the result. It closes the task when the result is approved or rejected, and cancels it when the result is withdrawn or its test cancelled. |
| Approval | The head of the department the test belongs to approves the outsourced result ([Result approval](../overview.md#results)): the department of its testing task, or for a test outsourced before a department received its sample, of the way of testing the customer accepted, else of the default in-house way of its parameter on the sample's type, else of the in-house way the Lab Head routed it to. The head of another department cannot approve it. A test none of these gives a department, such as one the customer accepted on a subcontracted way of a parameter the laboratory never tests in-house, is approved by the Lab Head. The head of that department is also the one notified when the dispatch is received and when the result is sent for approval. |
| Sending | The dispatch shows the Send action only once it can be sent; until then it says what is still missing, such as its sample delivery staff or delivery service. |

Acceptance criteria:

- Accepting an outsourcing suggestion sets its sample tests to outsourced.
- Outsourcing a test, from a suggestion, straight away or by moving it to another subcontractor, cancels its open testing task, which leaves the tester's to-do list; the test stays in the department.
- A sent dispatch appears on the outsourcing schedule with its expected date.
- Sending a dispatch notifies each portal user of its subcontractor once; the notice never names the customer.
- A dispatch records either the sample delivery staff who took it or the delivery service and tracking number.
- Outsourcing a test straight away without a reason is refused; a test that has a result cannot be outsourced.
- Outsourcing a test in testing without a result ends its running booking, closes its testing task and records no result.
- Only subcontracted ways with the test's parameter and method are suggested or can be chosen for outsourcing.
- Outsourcing, from a suggestion or straight away, through a way whose method differs from the one the customer accepted is refused.
- A test of a customer's own test request cannot be outsourced to that customer as a subcontractor.
- A subcontractor cannot enter results for a dispatch that is not received.
- The approval task of a result the subcontractor entered is assigned to the head who outsourced the test, without being claimed; one the Lab Head outsourced waits in the queue of the department that approves it, or is assigned to the Lab Head when no department tests it.
- Withdrawing an outsourced result, or cancelling its test with its sample or request, cancels its approval task.
- A sample test is in one dispatch that is not cancelled.
- A sample's Tests tab and a test request's Tests tab show the Outsource action on a waiting, assigned or in-testing test without a result that has a subcontracted way only to people who create dispatches, and, for a test without a suggestion, only to the department testing it and the Lab Head; testers and Sales never see it.
- A test request's Outsource action, which only people who read test requests see, opens the same dialog as the sample's, and confirming it opens the subcontractor's draft dispatch.
- Outsourcing a test that has a result is refused, and its Outsource action is hidden on the test request, the sample, the test, the outsourcing suggestions and the planning board.
- The Lab Head, even when belonging to no department, outsources a test of any department straight away with a reason, from the test request, the sample, the test and the planning board; a head of another department is refused.
- While a test's sample is expected, being collected or on hold, neither the head nor the Lab Head sees the Outsource action, and outsourcing it from a suggestion, straight away or from the planning board is refused; once the laboratory has received the sample, both may outsource it, also before a department received it.
- A test the Lab Head outsourced before any department received its sample, whose result the subcontractor entered on the portal, is approved by the head of the department of the way the customer accepted, or else of the default in-house way or of the way the Lab Head routed it to; the head of another department cannot approve it, and the result waits on the approving head's dashboard and in Medilab Mobile.
- The result of a test no way gives a department is approved by the Lab Head.
- A draft dispatch without sample tests, a carrier or an expected date, or whose subcontractor or default contact person is archived, does not show Send and says why.
- Only people who edit dispatches, such as the head and the Lab Head, read the subcontractor's report; sample delivery staff, who read the dispatches they carry, never do, and a subcontractor never reads another subcontractor's report or the customer.
- Only people who edit dispatches see the Subcontract Dispatches and Outsourcing Schedule menus; testers and sample delivery staff never do.

### 4. Laboratory files (US-HD15, US-HD16)

Follows [Laboratory files](../overview.md#laboratory-files).

| Rule          | Description |
| ------------- | ----------- |
| Sample folders | Creating a sample's folders adds the raw-data and result folders it does not have yet, owned by the person who creates them, syncing every file upload-only; the owner adds the members. Assigning or claiming a testing task of the head's department creates the folders the sample still lacks, owned by the head, and adds the person as a member; a tester of the department creates them from the sample too, so the head creates folders or adds testers by hand only for anything else. |
| Signing       | A version of a result file is signed through the approval chain of laboratory files; the signature belongs to that version and its hash. |

Acceptance criteria:

- Creating a sample's folders twice adds no second folder of the same category.
- Assigning a testing task to a tester gives the sample its raw-data and result folders, owned by the head of the task's department, with the tester as a member.
- Signing a file version records the signer, the version and its hash; a newer version of the file shows as not signed.
- Rejecting a version without a reason is refused.

### 5. Mobile (US-HD17)

Follows [Medilab Mobile](../applications/medilab-mobile.md#tasks-and-notifications-sh-10-sh-11-us-hd17).

| Rule    | Description |
| ------- | ----------- |
| Tasks   | The head assigns their department's waiting tasks and reassigns them with a reason on the phone, as in the department's queue on the web. |
| Results | The head signs or rejects their department's results on the phone at their level of the approval chain, following [Samples and results](#2-samples-and-results-us-hd06-to-us-hd09). |

Acceptance criteria:

- Rejecting a result on the phone without a reason is refused.
- A head may approve their own result on the phone, as on the web; the Lab Head reviews it when signing the final report.

### 6. Testing statistics (US-HD18)

| Rule | Description |
| --- | --- |
| Department statistics | For the chosen period show completed sample tests, the share completed on time, average receipt-to-approval time, overdue sample tests, retests and workload per person. Without a chosen period they cover the last six months, the current one included. The head sees their department; the Lab Head sees all departments. |
| Dashboard | The [testing dashboard](../../../specs/testing-dashboard.md) shows the same measures for a period on one page, with charts, and opens the tests behind each figure. |
| Trends | The statistics open on their [trends](../../shared.md#sh-15-report-trends), by month of the date each row counts on. More completed tests and a higher on-time share are better; more overdue tests, more retests and a longer receipt-to-approval time are worse; bookings and booked hours are neither. |
| Measures | A sample test belongs to the department of its latest testing task. It is completed in the period it is first approved, which the lab head sending its result back or a correction does not move, and on time when first approved by its internal due date; the receipt-to-approval time runs from its sample's receipt to that approval. It is overdue at the end of each month of the period, and at the end of the period, when its due date is before that moment, it reached its department by then and it was neither approved nor cancelled by then, so a test cancelled after a month still counts in it; for the current month that moment is now. A test overdue at several month ends counts once at each, so a total over months adds them up. A sample test reaches its department when its testing task opens, once the department scans the sample's label; one whose sample the department has not scanned, is on hold or waits for payment has reached none. A retest is a result entered in the period for a sample test that already had one; a correction version is not. Workload per person is the bookings starting in the period, other than cancelled ones, and their booked hours. A share or average without completed tests stays empty. |

Acceptance criteria:

- Department filtering applies to all six measures and the underlying records.
- The Lab Head can compare the same period across departments.
- A test due in March and still open at the end of May counts as overdue in March, April and May.

### 7. Operations board (US-HD22)

Follows [Operations board](../../../specs/scheduling.md#operations-board).

| Rule | Description |
| --- | --- |
| Department board | The Tasks app opens on the department's board: its machines with their bookings, state and maintenance, its tests that are urgent, at risk, due soon or past due, and the results, file versions and bookings waiting for the head's approval. |
| Filters | The head filters the board by tester. |

Acceptance criteria:

- The head's board shows the bookings of every tester of the department with their tester.
- A machine past the end of its booking is free again unless its tester or head asked to keep it.
- Filtering by a tester shows only that tester's bookings and tests.

### 8. Lab workload, schedule diff and booking preview (US-HD23)

Follows [Machine status and lab workload](../../../specs/scheduling.md#machine-status-and-lab-workload).

| Rule | Description |
| --- | --- |
| Lab workload | The head sees the department's machines, testers and bookings on a timeline by machine or tester, idle rows included, with each machine's live state and its shared runs as one bar. |
| Schedule diff | A plan revision of the department shows each move from its old slot to its new one, safe, at risk or in conflict. A booking of another department on the same machine shows only that the machine is taken. |
| Booking preview | Book Machine says whether the chosen slot is free, joins a run, would pass the internal due date or is not free, and offers the earliest free start. |

Acceptance criteria:

- The Lab Workload by tester lists a tester of the department with no booking in the period.
- A booking of another department on a machine of the diff shows no sample, parameter or tester.
- Choosing a machine under repair in Book Machine says the slot is not free.
- Choosing a slot that ends after the internal due date says the test would finish after it.

### 9. Planning board (US-HD24)

Follows [Planning board](../../../specs/scheduling.md#planning-board).

| Rule | Description |
| --- | --- |
| Department plan | The head sees the department's queue in the order the plan places it, beside its machines or testers on a timeline, and plans it there. The timeline lists the machines or testers with work and folds the idle ones into one line; each machine's late bookings head its row. |
| Booking | Dragging a test to a machine or tester and time opens Book Machine on that slot; the head chooses or confirms the tester and books it. |
| Assigning | The head previews the suggested testers with their slots and assigns those they keep at once; nothing is assigned without that confirmation. |
| Requests | The head approves or refuses a slot a tester asked for and could not reserve, changing the due date first when the slot ends after it, and allows or refuses a push-back that moves the department's bookings. A move a tester asks for a reserved booking waits for the Lab Head ([US-LH14](lab-head.md)); the head sees it on the booking but neither approves nor refuses it. |
| Push back | For an urgent test, the head pushes back the rest of a machine's day by some minutes. |
| Ways out | A test at risk or without a slot shows why, its [bottleneck](../../../specs/scheduling.md#bottlenecks) and the ways out the head may take, such as planning OverTime for a full schedule even before the test has a tester. A running measurement past its end without a result also offers outsourcing, which ends it. |

Acceptance criteria:

- Dragging a queued test onto a machine not linked to its method is refused, and onto a linked machine opens Book Machine with that machine and start.
- Assigning the suggested testers assigns only the tests kept in the preview and names each skipped because its suggestion changed or it got a tester meanwhile.
- A test without a slot before its due date shows it, with outsourcing among its ways out when it has a subcontracted way of testing.
- A test whose sample the department has not received shows as waiting for its sample and cannot be dragged.
- A scheduled booking or run cannot be dragged by the head; only the Lab Head [pulls it earlier](lab-head.md#9-pulling-a-run-earlier-us-lh13).

## III. Related documents

- [Laboratory overview](../overview.md)
- [Tester](tester.md)
- [Sample delivery staff](sample-delivery-staff.md)
- [Lab head](lab-head.md)
