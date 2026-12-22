# Features of: Tester

The tester, also called lab QA, runs assigned tests with a machine when the way of testing requires one. Lab QA is an alias for Tester, not a separate quality-assurance role. Testers see samples only by their lab code, never the customer or the customer's name for the sample.

## I. User stories

### Planning

- **US-T01** As a tester, I want to see my testing tasks in my to-do list, soonest deadline first, and claim unassigned testing tasks of my department, so that I work on what is due first.
- **US-T02** As a tester, I want to be notified when a booking of my task is reserved, so that I know when to test.
- **US-T03** As a tester, I want to move or cancel my booking, and to book the next free slot when I miss its start, so that my schedule matches what I can do.
- **US-T04** As a tester, I want to be reminded before a booking starts, so that I am ready to start on time.
- **US-T19** As a tester, I want to mark one of my tests urgent with a reason, so that a sample I know must come first is scheduled first even when its due date is not close.
- **US-T20** As a tester, I want to be warned when one of my tests is at risk of missing its due date, so that I can ask for help in time.
- **US-T21** As a tester, I want to be warned when the machine of my booking is due for calibration or maintenance soon or was repaired recently, so that I check it before I test.
- **US-T31** As a tester, I want to book the slot and machine of my booking myself when they are free, or ask the head when they are not, so that I test when and where suits the work.
- **US-T32** As a tester, I want to see the slot the plan proposes for a testing task I may claim or hold, and to know when it changes, so that I can plan my work before the head approves it.
- **US-T33** As a tester, I want one board of my day: what to do today, the methods to prepare, the bookings on my machines and my most pressing deadlines, so that I see at a glance what to do next.
- **US-T34** As a tester, I want to ask the Lab Head to move my reserved booking with a reason, keeping its slot until they decide, so that my schedule changes only when nobody else's work or due date is put at risk.

### Results

- **US-T05** As a tester, I want to enter a result as the number I read in the unit the way of testing has on the sample's type, reported as a measured value, below LOQ or not detected, or as a description when the way gives descriptive results, so that the measurement is recorded as it was made and printed the same way every time.
- **US-T06** As a tester, I want to assess requested regulation comparisons as pass, fail or insufficient basis, so that the report states only what its evidence supports.
- **US-T07** As a tester, I want to send my result for approval and sign it, so that the head of department can review it.
- **US-T08** As a tester, I want to retest when a result is rejected, so that the reported result is correct, while the rejected one stays on record.
- **US-T09** As a tester, I want to enter the results a subcontractor sends back for an outsourced test, so that they reach the report when the subcontractor does not enter them itself.
- **US-T17** As a tester, I want to see the steps of the testing method of my test, each with how long it takes, what to do and its note, so that I run the test the way the laboratory defines it.
- **US-T18** As a tester, I want to see where my sample was taken from and where each step of my test is done, so that I know where to go to get what I need.
- **US-T22** As a tester, I want to be warned before sending a result that is unusual for its parameter and sample type or close to the regulation limit, so that I check it before it goes for approval.
- **US-T37** As a tester, I want every screen of my test to show its method's standard, the certificate that accredits it or that it is not accredited, and the regulation and limit its result is compared with, so that I work to the right standards without looking them up.
- **US-T38** As a tester, I want to be warned before I test when the method cannot measure down to the limit, when no limit applies to the sample's type or when the regulation is no longer in force, so that I raise it before the work is done.

### Samples

- **US-T10** As a tester, I want to be reminded of samples whose retention ends soon and record their disposal, so that no sample is kept longer than needed.

### Corrections

- **US-T11** As a tester, I want to raise a change request on a result whose process is completed, stating what to change and why, so that a mistake is corrected as a new version.

### Laboratory files

- **US-T23** As a tester, I want a folder on my computer to stay in step with a laboratory folder, so that the files I save reach MediLab without uploading them by hand.
- **US-T24** As a tester, I want to see every version of a file with who saved it, from which computer and when, and restore an earlier one, so that no work is lost.
- **US-T25** As a tester, I want a file someone else changed while I changed it to be kept as a conflict instead of overwritten, so that I can choose which version to keep.
- **US-T26** As a tester, I want to edit a result spreadsheet or document together with colleagues in the browser, so that we do not send copies around.
- **US-T27** As a tester, I want to lock a working or result file that is not an Office document while I edit it, so that nobody changes it meanwhile.
- **US-T28** As a tester, I want to share a folder I own with colleagues, so that we work on the same files.
- **US-T29** As a tester, I want to browse and download the files of my samples in the back office, so that I can reach them from any computer.
- **US-T35** As a tester, I want a result's form to list its sample's raw-data, working and result files, upload one from the browser and link the versions the result rests on, so that a result and its instrument files are kept together.

### Mobile

- **US-T30** As a tester, I want to do my testing tasks on my phone at the bench: claim them by scanning the sample's label, follow the method's steps, and enter, send and sign the result, so that I do not go back to a computer between steps.

## II. Feature details

### 1. Planning (US-T01 to US-T04, US-T19 to US-T21, US-T31, US-T34)

Follows [Testing work and scheduling](../overview.md#testing-work-and-scheduling), [Scheduling](../../../specs/scheduling.md), [SH-10](../../shared.md#sh-10-tasks-and-to-do-list) and [SH-11](../../shared.md#sh-11-schedules-and-reminders).

| Rule           | Description                                                                                                              |
| -------------- | ------------------------------------------------------------------------------------------------------------------------ |
| Claiming | A tester may claim an unassigned testing task of their department only when the Lab Head's authorization list includes its parameter. There are no team queues and no authorization validity dates. A task someone else claimed first cannot be claimed. |
| Worklist | The sample tests list opens on the tester's open tests and those they may claim, soonest due date first, with the way of testing and where the sample is kept. A test is claimed, and its result entered, from its row there and in the sample's tests, where each row also opens the test. |
| Proposed booking | The department's plan proposes a booking of the already agreed way, with its explicit sample-type applicability; it does not select a different method or performing party. Once the task has a tester, the plan reserves it, which notifies the tester and reserves the tester, the required locations and the machine together, or nothing when any is taken. |
| Own booking | The tester of a booking that has not started may put it in another slot, on another machine linked to its testing method, with Book Machine on the testing task's form and row and on the booking. Where they, the machine and the required locations are free and it finishes by the due date, a proposed booking is reserved at once and records them as who booked it. Book Machine warns them first when it is not. Otherwise it stays proposed and pinned as a request: recalculations plan the other bookings around it until the head approves it or returns it to the plan, or its task gets another tester. A request notifies the head of the department and puts the task in the department queue of the head and the Lab Head for approval. |
| Booking | A booking has one sample test, one person, one time interval and a machine only if needed. Bookings whose ways use the same method share a machine only for exactly the same interval, within the capacity of the machine-and-method link. The plan places work by priority class: urgent, due soon, then normal. |
| Marking urgent | The tester marks a test of their own testing task urgent, stating why, or removes the mark. A marked test is urgent whatever its due date. |
| Deadline risk | Notify the tester and Head of Department when risk first appears, then include unresolved risks in a daily summary. Show the flag on tasks and schedules. Sales contacts the customer only when the expected return date is affected or at risk. |
| Machine heads-up | Warn within the separate calibration, maintenance or recent-repair windows, each defaulting to 7 days. Valid warnings allow booking only while calibration, maintenance and availability requirements are satisfied. |
| Releasing the machine | Submitting the result or marking the measurement finished frees the machine before the booking's end. A booking whose end passes without either keeps the machine, flags the next bookings on it at risk and notifies the tester and head. |
| Overrun | The tester of a measurement in progress past its end reports when it is expected to end, or that they cannot tell, with a note; the head reviews it. Without a report the machine is free again at the end of the slot; with one, it is held until the reported end, or with no end until the head decides. |
| Adjusting | Cancel their own not-started booking, which returns its sample test to the plan without cancelling it. A tester never moves a reserved booking themselves: its form and their calendar refuse a new start. |
| Reschedule request | To move a reserved booking that has not started, the tester uses Book Machine on it to ask the Lab Head, with a reason, for another free slot or machine linked to its testing method. A slot where they, the machine or a required location is taken, or a machine not linked to the method, is refused. The booking keeps its slot, calendar event and locations until the Lab Head decides, and the Lab Head is notified. The tester may take the request back until then. They are told the decision, with the Lab Head's reason when it is refused, which the booking shows until their next request; an approved move pins the booking in its new slot, with all required reservations synchronized under SH-11. |
| Missed start | A scheduled booking whose start passed without being started is missed: the tester and the head are notified once, and the tester reschedules it to the earliest free slot of the tester, machine and locations, or starts it late or cancels it. Nothing frees the booking's reservations until then. |
| Assignment | The form of a sample test shows its tester and who assigned its testing task. The reason the task was last moved shows to the people of its department, the previous tester included, and to whoever reads the task, such as the Lab Head. |
| Log | The form of a sample test has an Audit Log panel beside the sheet, below it on narrow screens, for whoever reads sample tests, such as the tester and the head of department. It lists, newest first, when and by whom the test, its bookings, its results and its testing tasks were created or changed, with the fields changed and their old and new values, from the [audit trail](../../../specs/audit-trail.md#log-of-a-form). It does not give access to the Audit Trail app. |

Acceptance criteria:

- Each assigned testing task shows its booking in the tester's to-do list; the booking appears on the tester's schedule and on the schedules of its required resources; a booking of a way that needs no machine has no machine reservation.
- Claiming a task assigns it to the tester; a second tester claiming it at the same time is told it is already claimed.
- Claiming a test from the sample tests list or the sample claims its testing task; the test then shows among the tester's own and offers Enter Result.
- A tester cannot claim a task of another department.
- A reminder arrives before the booking starts.
- Assigning a task to a tester notifies them; claiming a task notifies nobody.
- Approving a booking checks that the tester, every required location and a machine when required are available; an unavailable room blocks a booking without a machine too.
- A tester books a free slot or another linked machine for their proposed booking and it is reserved at once, naming them as who booked it; a slot they cannot reserve stays a request, the head is notified and approves it.
- A tester cannot move a reserved booking with Book Machine, its form or the calendar; asking to move it without a reason, to a slot that is not free or to a machine not linked to its method is refused.
- While a reschedule request waits, the booking keeps its slot, calendar event and room bookings, and the Lab Head is notified; the tester can take the request back before the Lab Head decides.
- A slot that is not free is refused with a message naming the tester, machine or location that is taken and the earliest free time, or that none was found in the next 14 days.
- A tester cannot book a slot for another tester, nor for a booking that is not theirs.
- A slot where the tester, the machine or a required location is taken is refused, and so is a machine not linked to the booking's testing method.
- A sample test whose sample its department has not received, that is held for the customer's agreement or that is cancelled cannot be booked.
- Moving a booking moves the room bookings of its steps with it.
- Marking a test urgent without a reason is refused; once marked, the plan places it before tests of lower priority classes, and the reason shows on the test.
- A tester cannot mark urgent a test of a task assigned to someone else.
- A test whose booking ends after its internal due date is flagged, sends an initial notice and remains in daily risk summaries until resolved.
- A tester not authorized for its parameter cannot claim or be scheduled for the test.
- A booking cannot join a machine interval that has started, that is full, or that holds a booking of another method.
- A scheduled booking whose start passed notifies its tester and head once; its tester can reschedule it to the earliest free slot, and a booking that is not missed cannot be rescheduled.
- Measuring three parameters of one sample with the same method on a shared machine takes one place of its capacity.
- A booking whose end passed without a result or a finished measurement keeps its machine, and the next bookings on the machine are flagged at risk; submitting the result frees the machine.
- Reporting the expected end of a measurement past its end notifies the head and changes no booking; an expected end that is not later than now is refused.
- A machine booking cannot end after the machine's calibration validity.
- A currently valid calibration due within the warning window shows its date; booking proceeds only if all other maintenance and resource conditions hold.
- A machine with a repair recorded within the warning days shows a warning naming the repair.
- A tester sees the lab code of a sample, not its customer or the customer's name for it.
- A person who reads sample tests sees in the Audit Log panel of a test who changed its status, booked it, moved its testing task and entered or signed its results, and when; a person who cannot read sample tests sees no entry.
- After the head moves a testing task to another tester, the sample test shows the new tester, the head and the reason to both testers and the head; a person of another department reads the tester but not the reason.

#### Proposed slot (US-T32)

Follows [Proposed slot for testers](../../../specs/scheduling.md#proposed-slot-for-testers).

| Rule | Description |
| --- | --- |
| Before taking a task | A tester of the department authorized for the parameter sees the slot the plan proposes for a queued testing task: its start, end, machine and how many samples its interval holds, marked as proposed. It is worked out again for whoever takes the task. |
| Assigned by the head | Once the head assigns the task, the plan works the slot out on the tester's working time, OverTime and leave and reserves it when it is free by the due date; the tester is told by the `task.assigned` notification. |
| Claimed | Claiming works the slot out for the claimer and shows it at once; nobody is notified. |
| Not free | When the tester has no free time before the due date, on leave or outside working hours and OverTime, while another authorized tester of the department has a slot, the task shows no slot and the sample test says that its tester is not free and that the head can assign another tester or plan OverTime. Outsourcing is not suggested. |
| Changed slot | When a recalculation moves the proposed slot of the tester's task, the task and the sample test show that it changed and the previous start, and the tester gets one in-app notification for each change. |
| No approval | Seeing a slot or claiming a task does not let the tester approve a booking or read a plan revision. |

Acceptance criteria:

- A tester authorized for the parameter sees the proposed slot of a queued task of their department; a tester who is not, or of another department, sees no slot and cannot claim it.
- After the head assigns the task, the tester sees a slot within their working time.
- After claiming, the tester sees the slot worked out for them.
- A tester with no free time before the due date sees that they are not free, not a suggestion to outsource, while another authorized tester could finish the test in time.
- A moved proposed slot shows as changed with its previous start, and the tester is notified once for each change.
- A tester cannot approve a booking or read a plan revision.
- The slot shows the sample's lab code, never its customer.

### 2. Results (US-T05 to US-T09, US-T17, US-T18, US-T22)

Follows [Results](../overview.md#results) and [Signing](../overview.md#signing).

| Rule        | Description                                                                                          |
| ----------- | ---------------------------------------------------------------------------------------------------- |
| Limit copy | Creating a result copies its way of testing, sample type, unit, LOD and LOQ from its way and sample type. If comparison is requested, copy the exact regulation, parameter and sample-type limit, unit and clause; missing configuration remains visible. Beside the limit, the result shows what sets it: the regulation code and clause, and its card names the regulation, its issuing document and a link to its official text. Comparison is requested for a result when the sample's regulation sets a limit for its parameter on some sample type. Only the system writes the copy, and catalog edits never change it. |
| Measurement | A result measured in the laboratory belongs to exactly one booking. An outsourced result belongs to its sample test, which a subcontract dispatch sends. Its booking supplies the performer, interval and machine when required; a result entered before its booking's slot begins starts at its entry. Entering one result leaves the other bookings sharing its machine interval open. Saving the web form requires a result: a measured value, below LOQ, not detected or a description. |
| Booking a machine | A tester who entered a draft result without a machine books one with **Book Machine**, from the sample test, the testing task or the result. The dialog lists the machines of the testing method that are fit to use and shows the condition of the sample as received and of the chosen machine (status, next calibration, next maintenance). A small calendar of the last seven days shows only the days and half-hour starts at which the machine is free for the method's duration, and an Other time field takes any other start on the chosen day; booking is offered only for a free start. Booking sets the result's start to the chosen one. |
| Conclusion | No conclusion is needed without requested regulation comparison. For a requested comparison the result form keeps three things apart: the measured value the tester enters; the system assessment, calculated and read-only, which is pass or fail for a numeric value against a numeric limit, insufficient basis for a result without an exact-type limit, and needs assessment for a result below LOQ, not detected or described, or a value below the LOD or LOQ, which the system never passes or substitutes with zero; and the laboratory conclusion, pass, fail or insufficient basis, which starts as the system assessment. A conclusion that differs from a pass, fail or insufficient basis the system assessed, such as a pass for a value outside the limit, needs a reason before the result is sent or approved; the system assessment is never overwritten and both stay on the result. The LOD and LOQ only tell whether a value is detected or reliably quantified: below the LOD the form says not detected, below the LOQ detected but not quantified, and the result's kind follows ([Results](../overview.md#results)): the form preselects not detected or below LOQ and shows the text the report prints, such as "< 0.05 mg/L" with the copied LOQ and unit, and the tester may choose another kind; the number typed is kept. Changing the value of a draft result suggests its kind again, and changing its value or its kind removes the conclusion given before, unless it is saved with the change, so it is not sent or printed for a value it was not given for. The comparison with past results is a separate hint and never a conclusion. Under the conclusion, On the report shows the result, its limit and the wording the report prints for the chosen conclusion, such as Meets or Does not meet the regulation, before the result is sent. The system assessment names the regulation and clause as links, and the detection note names the method the LOD and LOQ come from. A result outside the requested comparison takes no conclusion. Reports show the threshold and unit from the result's snapshot. |
| Retest | A retest is a new result with a new booking; the rejected or interrupted result stays on record. Rejecting a result returns its sample test to the department's plan, which proposes the new booking for the head to approve. A booking an earlier result was measured in is never taken by a later one. The system does not count or limit retests. |
| Result links | The result's Booking tab shows the machine booking it was measured in: machine, who ran it, start and end. Once approved, the result links to its test request and the request's latest report. A rejected result shows who its retest is assigned to. |
| Withdrawing a result | While a result awaits approval, its tester withdraws it with **Withdraw**: their signature is withdrawn, the result is a draft again and their testing task reopens. Once approved, the result is changed only through its approvers withdrawing their signatures or a change request. |
| Sanity check | Before a numeric result is sent for approval, it is compared with past approved results and the regulation limit. On the web the result shows its usual range, the mean of approved results of its way of testing on its sample type plus or minus the allowed standard deviations, and its regulation limit. The web and Medilab Mobile explain the warning before the tester confirms sending. The tester may still send the value, and the head of department reads the same warning when reviewing the result. Values are compared with the limit to 12 decimals, so a value exactly on the margin warns. The limit shows green only when the result is known to meet it: a numeric value within a limit it converts to, or a result assessed as a pass. A result below LOQ, not detected or described, or a value in a unit the limit cannot convert to, stays neutral until assessed. |
| Claimed first | Only the person a testing task is assigned to, by claiming it or by the head's assignment, enters the result of its sample test; anyone else, the head of department included, claims or is assigned the task first. The Lab Head enters the result of any in-house sample test without claiming its task. A rejected result's new testing task goes back to the same tester, who does not claim it again. |
| Task done   | The testing task is done when the tester submits the result; approving it is the head's work at the result approval level. A rejected result keeps its record and review, and opens a new testing task for the same sample test, assigned to the same tester, for a correction or a new measurement. |
| Telling the head | Submitting a result tells the head of the department that tested it, unless the head submitted it, through the mandatory `test_result.sent` notification. A result submitted again after its tester withdrew it tells the head again. |
| Outsourced  | The results of an outsourced test are entered by the subcontractor or by a lab QA; each result records who entered it. |
| Raw data | A machine marked as requiring raw data ([Administrator](admin.md#2-machines-and-chemicals-us-ad09-to-us-ad11-us-ad42-us-ad43)) refuses to send its result from the web until a file version is linked to it in the result's Files ([Laboratory files](#5-laboratory-files-us-t23-to-us-t29-us-t35)). A draft saves without one, so the value can be typed before the file is synced. Medilab Mobile links no file, so a result typed and sent on the phone needs none. An outsourced result has none. |
| Method steps | A tester sees the steps of the testing method of their sample test, in step number order, from the testing task, the booking and the sample test the task opens: the method of the way of testing chosen for the test, or, before a way is chosen, the method its booking books, and without a booking the method of its sample type's default way. A booking shows the steps of the method it books and the hours they take in all, also while it is proposed. A method without steps shows that it has none. The administrator maintains the steps ([Administrator](admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45)). |
| Step log | When the tester starts the testing task, or opens the test to enter its result, each step of the method is logged for the sample test. A Steps card on the result, the sample test and the testing task, and the steps of the task's side panel in My Tasks, list them; one click ticks a step as done and another unticks it; the log keeps who ticked it and when, and the changes are audited. Entering a result, or changing its value, ticks every step not ticked yet. The task, the sample test and the result show how many steps are done, such as "3 of 5 steps done". Ticking is never required: sending the result for approval does not wait for unticked steps. |

Acceptance criteria:

- A result measured in the laboratory identifies its booking and an outsourced result has none; a booking of a way that needs no machine has no machine.
- A result below LOQ keeps the number typed and prints "<" with the copied LOQ and unit, such as "< 0.006 mg/g"; a result not detected prints "ND (LOD = 0.002 mg/g)" in English and "KPH (LOD = 0,002 mg/g)" in Vietnamese, or "ND" and "KPH" when the way states no LOD.
- A quantitative way's result is never typed as text, and a descriptive way's result is a description printed as written.
- Catalog changes do not rewrite an existing result's unit, LOD or LOQ.
- A requested comparison shows its exact copied limit or missing basis; insufficient basis does not force pass/fail. A result outside comparison scope is sent without a conclusion.
- A numeric result far from the approved results of the same parameter, way of testing and sample type shows a warning before it is sent; sending it anyway keeps the warning on the result.
- A numeric result within the margin of the regulation limit shows a warning, also one exactly on the margin, such as 0.009 against a maximum of 0.01 with a 10% margin.
- A numeric result outside the regulation limit shows that it is above or below the limit and is assessed as a fail by the system; concluding a pass needs a reason.
- A result whose limit has a clause shows the regulation code and clause beside the limit, such as "Set by QCVN 01-1:2024/BYT, Article 4, item 17".
- A result not detected, or a value in a unit the limit cannot convert to, is not shown in green before it is assessed as a pass.
- The tester who entered a draft result without a machine books one of the free, fit machines linked to its method; a machine another booking holds at the result's start is not offered, and nobody else books one for the result.
- A result saved with its start keeps its booking and machine; a retest takes a new booking, never the one an earlier result was measured in.
- Rejecting a result proposes a new booking for its retest in the department's plan.
- With an LOD of 0.002 mg/g and an LOQ of 0.006 mg/g, typing 0.001 suggests not detected and 0.004 below LOQ; without an LOD, 0.001 suggests below LOQ. The tester may choose another kind, also not detected without a number; below LOQ is refused when the way states no LOQ.
- A draft result reported below LOQ with a pass, whose value is then changed to 0.012, becomes a measured value of 0.012 without the conclusion and is not sent until it is concluded again.
- A new result shows no value and suggests no kind until the tester enters a value; an entered 0 is a number whose kind follows the LOD and LOQ, and a measured 0 shows with the decimals of the way of testing.
- A value typed with more decimals than its way of testing, such as 0.002 for a way with none, shows and prints every decimal typed.
- With fewer approved results than the minimum to compare, only the limit check runs; a result below LOQ, not detected or described is not checked.
- The warning never names a customer or shows another customer's sample.
- A tester opening a testing task, or the sample test it opens, sees the steps of its method with their number, duration, what to do and note, in step number order; a method without steps says it has none.
- A step with a location shows that location's code and name to the tester.
- A testing task whose sample names a location shows that location on the task, the schedule, the to-do list and the timeline, and opening it shows it marked on its parent location's map.
- A tester cannot change a step.
- A rejected result stays on record, the sample test goes back to testing and a new testing task opens for it, assigned to the same tester, or in the department's queue when that tester left the department or is no longer authorized for its parameter.
- Submitting the result closes the tester's testing task and tells the head of the department that tested it.
- Submitting a result again after withdrawing it tells the head again; approving it tells the head nothing more.
- No result is entered for a sample test whose testing task is unassigned or assigned to someone else, and Enter Result is not shown.
- A sample test locked outside accreditation shows the lock and no Enter Result until the Lab Head unlocks it ([Lab head](lab-head.md#13-tests-outside-accreditation-us-lh18)).
- A result measured on a machine requiring raw data is refused when it is sent with no linked file, and sent once a file of its sample's folders is linked; a machine not requiring it sends the result without one.
- A result of a machine requiring raw data is sent from Medilab Mobile with no linked file.

### 3. Samples (US-T10)

Follows [Reception](../overview.md#reception).

| Rule     | Description                                                                                                       |
| -------- | ----------------------------------------------------------------------------------------------------------------- |
| Retention policy | Whether a sample is kept, its retention period and its calculated end date follow its sample type, without request or sample overrides. |
| Disposal | A sample is disposed of once it is not kept, its retention period is over or its request is cancelled. The method is the one entered on the sample, or else its sample type's disposal method. Disposal cannot be undone. |
| Reminder | A daily job gives the testers of the department that keeps a sample a Sample retention task to dispose of it: a kept sample whose retention ends within the reminder days, a system parameter (7 by default), or has ended, due on its last day of retention; a reported sample that is not kept, and a cancelled sample that reached the laboratory, due 24 hours later. A sample no testing department keeps goes to the department of the person who received it. Running it again does not add a second to-do for the same sample; disposing of the sample does the task. |

Acceptance criteria:

- Disposing of a sample with no method on it and none on its sample type is refused.
- A disposed sample cannot be disposed of again or changed back.
- A sample whose retention ends in 3 days appears on the reminder; a disposed one does not.
- A reported sample that is not kept, and a cancelled sample that reached the laboratory, each get one to-do; a sample cancelled before it arrived gets none.
- Changing retention for one request or sample is refused; its retention flag, period and end date follow the sample-type policy.

### 4. Corrections (US-T11)

Follows [Reports and change requests](../overview.md#reports-and-change-requests) and [SH-07](../../shared.md#sh-07-signed-documents-are-locked).

| Rule           | Description                                                                                                       |
| -------------- | ----------------------------------------------------------------------------------------------------------------- |
| Change request | A tester or head who can edit results raises a change request on a completed result with what to change and why. Once its chain approves it, a new unsigned version of the result replaces the old one and is signed again; the old version is kept. |
| Corrector | The person raising a change request on a result, or ticking a result on a report's change request, chooses who corrects it among the people of the department testing it who are authorized to test its parameter, by default the tester who held its last testing task while they still are. The choice lists those people by name to whoever may raise the request, even without the right to read people. Once the request is approved, the testing task of the new version is assigned to that person and shows in their tasks; the head of department may reassign it. Whoever the task goes to, by assignment, claim or reassignment, is recorded as the person who entered the new version until it is sent. Without a corrector, the task waits in the department's queue. |
| Issued report | A correction to a reported result automatically links or creates its report's change request, without duplicating an open request. A replacement report waits for the required approvals and approval of all corrected results, then needs a fresh Lab Head signature before issue. |
| Pending signature | A correction may be proposed while a report waits for signature. Proposing it stops the old signing task and returns the report to draft; the report is not signed until the correction is decided, and a rejected correction gives it a fresh signing task. Approved results retain their own change-request requirement. Rebuild the report and create a fresh task after the corrected results are approved, for initial and replacement reports alike. |

Acceptance criteria:

- A change request without what to change or why is refused.
- Correcting an issued result links one open report correction and never releases an unsigned replacement.
- An old signing task cannot sign a report whose results are being corrected.
- An approved change request on a result creates a new version linked to the old one, which stays readable and is marked as replaced.
- An approved correction's testing task is assigned to the corrector chosen, by default the tester who held the test; a corrector outside the department testing the result, or not authorized to test its parameter, is refused when the request is raised.

### 5. Laboratory files (US-T23 to US-T29, US-T35)

Follows [Laboratory files](../overview.md#laboratory-files) and [Medilab Sync](../applications/medilab-sync.md).

| Rule        | Description |
| ----------- | ----------- |
| Setting up  | The testing task offers to download Medilab Sync and to open it with this MediLab's address, so on each computer the tester only installs it and signs in. |
| Sample folders | A tester given a testing task, by claiming it or by the head's assignment, becomes a member of the raw-data and result folders of its sample. When the sample has no folders yet they are created then, owned by the head of the department, or by the tester when the department has no head who uses laboratory files. A tester also creates the folders of a sample their department tests with **Create Folders** on the sample, before any of its tasks is theirs. Those folders appear by themselves inside Medilab Sync's home folder, `MediLab` in Documents unless the tester chose another. The testing task opens the files of its sample. |
| Syncing     | Medilab Sync uploads every saved file of a bound local folder that matches the folder's sync rules, and in two-way folders downloads the new current versions others saved. |
| History     | Every version stays readable and downloadable; restoring one adds a new current version. |
| Conflicts   | A conflict keeps both versions; the tester keeps their own file or takes the server's in Medilab Sync. |
| Editing     | Office result and working files open in the browser editor; raw-data files never do. |
| Sharing     | The owner of a folder adds and removes its members; a member cannot leave a folder, only stop syncing it on their computer. |
| Result files | A result's form has a Files section that browses its sample's raw-data, working and result folders like a drive: the folders, then the subfolders and files inside, in a grid or a list with the file's type, size, who saved it and when, and a search. A member opens a Word, Excel, PowerPoint or PDF file read-only in the browser viewer, previews an image, downloads a file, opens an Office result file in the browser editor, and uploads files chosen or dropped into the open folder, which adds a version uploaded in the browser. A new subfolder opens empty and exists once a file is uploaded into it. While the result is a draft, whoever may change it links a file's current version to the result and removes a link; a sent result keeps its links. |

Acceptance criteria:

- A tester who claims a testing task is a member of the raw-data and result folders of its sample without anyone adding them.
- A tester of a department that tests a sample creates its raw-data and result folders from the sample and owns them; a tester of another department is refused.
- Saving a file in a bound local folder adds a version on the server with the tester, the computer, the size and the hash.
- A file that does not match the folder's sync rules is not uploaded.
- A file uploaded from version 10 while the server holds version 11 is kept as a conflict version, and version 11 stays current.
- Restoring version 3 of a file with 5 versions adds version 6 with the content of version 3.
- Uploading content the file already has stores no second copy of the bytes.
- No one can change or delete a version, its hash or its size.
- Saving in the online editor adds a version marked as edited online; a second person opening the file joins the same session.
- A raw-data file cannot be opened in the online editor or locked.
- Uploading a file someone else has locked is refused.
- A tester who is not a member of a folder, or cannot see its sample, gets nothing from it.
- Removing a member stops their uploads to the folder at once, and the files on their computer stay.
- A result's form lists the files of its sample's raw-data, working and result folders, and no file of another sample.
- Uploading a file from a result's form adds a version marked as uploaded in the browser, with no computer, whose bytes go straight to the bucket.
- Linking a file on a draft result links its current version; a later version of the file leaves the link on the version linked.
- A file of another sample, or of a folder of no sample, is not linked to a result.
- The links of a result that is not a draft cannot be changed.

### 6. Mobile (US-T30)

Follows [Medilab Mobile](../applications/medilab-mobile.md#testing-at-the-bench-us-t30-us-hd17).

| Rule     | Description |
| -------- | ----------- |
| Claiming | Scanning a sample's label lists the unassigned testing tasks of the tester's department on it; the tester claims one or more. |
| Results  | Entering, sending and signing a result on the phone follow the [Results](#2-results-us-t05-to-us-t09-us-t17-us-t18-us-t22) rules. |

Acceptance criteria:

- Scanning the label of a sample offers none of the testing tasks of another department.
- A result entered and signed on the phone shows on the web waiting for the head of department, with the tester's signature.

### 7. Operations board (US-T33)

Follows [Operations board](../../../specs/scheduling.md#operations-board).

| Rule | Description |
| --- | --- |
| My day | The Tasks app opens on the tester's board: today's work in order of time, the methods to prepare in the next 7 days, the bookings on the machines they use and their tests most pressing first. |
| Other bookings | A booking of another person shows only that the machine is taken, never its sample, parameter or tester. |
| Machine status | A tester sees each machine's [live status](../../../specs/scheduling.md#machine-status-and-lab-workload), and on the Lab Workload only their own machines and self. |

Acceptance criteria:

- The tester's board lists their booking today and their test past due without a booking.
- The tester's Lab Workload lists only the machines of their bookings.
- A booking of another tester on the same machine shows as taken, without its sample, parameter or tester.
- Searching a sample code without accents finds it, and the past-due filter shows only the tests past due.
- Selecting a booking shows its times, machine, method steps and warnings, and opens the booking.

### 8. Standards of a test (US-T37, US-T38)

Follows [Accreditation](admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45), [Regulations](admin.md#1-catalog-us-ad01-to-us-ad08-us-ad26-to-us-ad28-us-ad41-us-ad44-us-ad45) and [Results](#2-results-us-t05-to-us-t09-us-t17-us-t18-us-t22).

| Rule | Description |
| --- | --- |
| Standards panel | The testing task, the booking, the sample test, the result and [Medilab Mobile](../applications/medilab-mobile.md#testing-at-the-bench-us-t30-us-hd17) show one panel with the test's standards: its method's code and title; the certificate number and last valid day of the scope line that accredits it, Subcontracted, Not accredited with who unlocked it and why, or Locked: outside accreditation; the sample's regulation, its code, title and validity, with the limit for the parameter on the sample's own type and its unit, or that the sample asks for no comparison; and the LOD and LOQ of the way on the sample's type, with their unit. The PDFs of the certificate and the regulation open from the panel, and a missing file says so. The head of department and the Lab Head see the same panel when they review the result. |
| Where it comes from | Before a result exists, the panel reads the way of testing chosen for the test, or the method its booking books, or without a booking its sample type's default way, and the limit the sample copied. Its method is the one whose steps the test shows, so it says the method has no steps only when none are shown. Once a result exists, it reads the result's copy, so catalog changes do not change what a result was compared with. |
| LOQ above the limit | When the limit has a maximum and the LOQ, converted to the limit's unit, is above it, the panel warns that a result below the limit cannot be shown with this method. An LOQ in a unit of another category is not compared, and the panel says so. A limit with only a minimum, a text limit or a way without an LOQ gives no warning. |
| No limit | When the sample asks for a comparison of the parameter but its regulation has no limit for the sample's own type, the panel warns that the result can only be assessed as insufficient basis. |
| Regulation not in force | When the sample's regulation has passed its last valid day or is archived, the panel warns from when, and that the Lab Head confirms the basis before the report is issued ([Test reports](lab-head.md#1-test-reports-us-lh01-to-us-lh03)). |
| Warnings only | The warnings stop nothing: the tester tests, enters and sends as usual, and the warnings stay on the result for the head of department and the Lab Head. |

Acceptance criteria:

- A testing task of Pb in drinking water under QCVN 6-1:2010/BYT shows the method's code, the certificate that covers it, the regulation with its maximum for Pb on drinking water and its unit, and the LOD and LOQ.
- A way with an LOQ of 0.02 mg/L against a maximum of 0.01 mg/L warns on the task, the booking, the result and the phone; an LOQ of 5 µg/L against the same maximum does not.
- A sample whose regulation limits the parameter only on another type shows the no-limit warning before a result is entered.
- A sample whose regulation passed its last valid day yesterday shows the warning, with the date, on the task and the result.
- A test whose sample asks for no comparison shows no regulation limit and none of these warnings.
- Changing the regulation limit in the catalog after a result was created leaves the panel of that result unchanged.
- A tester sends a result that carries a warning; the head of department sees the warning when reviewing it.

## III. Related documents

- [Laboratory overview](../overview.md)
- [Head of department](head-of-department.md)
- [Shared technical features](../../shared.md)
