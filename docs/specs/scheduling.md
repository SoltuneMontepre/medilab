# Scheduling

Stories: US-T01, US-T02, US-T03, US-T19, US-T20, US-T21, US-T31, US-T32, US-T33, US-T34, US-HD03, US-HD04, US-HD05, US-HD09, US-HD12, US-HD14, US-HD19, US-HD20, US-HD21, US-HD22, US-HD23, US-HD24, US-LH04, US-LH10, US-LH11, US-LH12, US-LH13, US-LH14, US-LH15, US-LH16, US-LH17, US-AD42, US-S26

## Goal

Plan every received sample test of a department on the people, machines and rooms it needs, so that it finishes before its internal due date; give urgent work room without silently breaking a date promised to another customer; and keep the plan explainable, so that anyone can see why a booking sits where it does.

## Design

### Bookings

| Rule | Description |
| --- | --- |
| Booking | A booking schedules one sample test, its sample, parameter and agreed way of testing, for one authorized tester and one interval. It uses a machine only when the way needs one, and reserves every bookable location the method's steps name, each for its step interval in step order. |
| Needing a machine | A way needs a machine when its testing method is linked to at least one machine. A way whose method has no machine link needs none. |
| Duration | The machine-and-method link gives the booking duration on that machine. It covers preparation, measurement and the time to repeat a failed measurement, set by the laboratory from experience. A way that needs no machine has its own duration and capacity, capacity 1 by default. Durations round up to 15-minute slots. |
| Unattended run | A run longer than its tester's working day, such as an incubation over days, needs the tester's working time only at its start; the machine runs on after the working time. The tester stays reserved for the whole run. |
| No attempt counting | The system does not count or limit measurement attempts. A retest is a new result of the same sample test with a new booking. |
| Linked records | A testing task shows its sample test, test request and latest report, every booking of its test, cancelled ones included, with the results measured in each, and the test's results. A booking shows the results measured in it. The sample test's log records each booking and result. |
| States | A booking is proposed, scheduled, in progress, done or cancelled. A proposed booking is a slot of the plan and reserves nothing; reserving it makes it scheduled, which reserves its tester, machine and locations. |
| Reserving | The plan reserves a slot it found by the due date as soon as its task has a tester, and sends the `machine_booking.approved` notification to the tester. A tester or head who books a free slot reserves it at once. A head approves only a slot a tester asked for and could not reserve. |
| Booked by | A booking records who reserved it and when; a slot the plan reserved names nobody. Everyone who sees a booking sees who booked it and the places left in its run. |
| Approving | The head approves a proposed booking once it has a tester. Approving it reserves its tester, machine and locations together, or nothing when any of them is taken meanwhile, and sends the `machine_booking.approved` notification to the tester, unless the tester approved it. Approving checks again that the slot finishes by the internal due date, that its length is the duration of its method on that machine and that the sample test holds no other reservation. Approving from the sample test a slot that was taken meanwhile approves nothing: the plan proposes a new slot for the head to check. Only a person who may edit the bookings of the department approves. |
| One tester at a time | A tester is never reserved for two bookings whose intervals overlap, except bookings sharing one machine interval. Reserving a booking, by an approval, a plan revision or a reschedule, locks its machine and then its tester before checking, so two reservations of one tester at the same time cannot both succeed, whichever machines they use. |
| Booking for a tester | The head books a proposed booking in one step: they choose an authorized tester of the department, a machine linked to its testing method and a start. The task is assigned to that tester, with a reason when it moves from another assignee, the booking is put in that slot and approved, all together or nothing. |
| Booking by the tester | The tester of a booking that has not started puts it in a slot and on a machine of their choice with Book Machine. A free slot that finishes by the due date is reserved at once. Otherwise the booking stays proposed and pinned as a request: it sends the `machine_booking.proposed` notification to the head of the department, and its task waits in the department queue of whoever may approve it until the booking is approved or returned to the plan. Book Machine warns the tester before they confirm a slot only the head may reserve. A slot ending after the due date is approved only once the head has moved the due date. |
| Reschedule request | A tester never moves a reserved booking that has not started themselves: Book Machine, its form and their calendar refuse it. With Book Machine they ask the Lab Head to move it to another free slot or machine linked to its method, with a reason; a slot where the tester, the machine or a room of its steps is taken, or a machine not linked to its method, is refused. The booking keeps its slot, calendar event and rooms until the Lab Head decides, and the Lab Head is told with `machine_booking.proposed` and given a Reschedule request task, due 24 hours later by default, which the decision marks done. A new request replaces the waiting one and keeps its task, and the tester may take it back until the Lab Head decides. The request is dropped, and its task cancelled, when the tester takes it back or the booking leaves its slot before the Lab Head decides: it goes back to the plan, starts, is cancelled, or takes another start, machine or tester. Book Machine tells the tester which slot they keep. |
| Deciding a reschedule | Only the Lab Head, a person who may edit the bookings of every department, approves or refuses a reschedule request; a head of department sees it but decides nothing. The booking's form and the planning board show the current and requested slot and machine, the tester, the reason and whether the requested slot ends after the internal due date. Approving checks again that the booking has not started, that its test can still be booked and its tester is still authorized for its parameter, and that its tester, the machine, fit to use, and the rooms of its steps are free there, then moves and pins the booking with its calendar event, rooms and reminder, and recalculates the plan. A slot ending after the internal due date is approved too, and flags the test at risk. A slot taken meanwhile is refused, naming what is taken, and the booking keeps its slot. Refusing needs a reason, keeps the slot and shows the reason on the booking until the next request. The tester is told either decision with `machine_booking.move_decided`, with the reason of a refusal. |
| Feasible booking | A proposed booking is feasible when its slot and the steps in its locations finish by the sample test's internal due date. Its planned finish is the later of the end of its slot and the end of its last step in a location. An infeasible booking, one the plan found no such slot for, cannot be approved and goes to the head's review: it stays proposed and the plan flags its sample test at risk and suggests outsourcing it. When only the task's assignee has no free time before the due date and another authorized person of the department has a slot, the plan flags the assignee as not free instead of suggesting outsourcing, for the head to assign another tester or plan OverTime. |
| Eligibility | A sample test can be booked only once its sample is received by its department, is not held for the customer's agreement, is not cancelled and is not [locked outside accreditation](../functional/laboratory_module/features/lab-head.md#13-tests-outside-accreditation-us-lh18). The tester must be on the Lab Head's authorization list for its parameter. |
| Machine conditions | A machine booking needs valid calibration and cannot end after the machine's calibration validity. Planned maintenance reserves machine time; overdue maintenance blocks new bookings until completion. A machine under repair or retired gets no booking. |

### Sharing a machine

Bookings may share a machine for exactly the same interval when their ways use the same testing method on that machine. The machine-and-method link gives a capacity in samples, 1 by default. Several parameters of one sample measured together take one place. Nothing joins a machine once its interval has started: a sample test that misses the start waits for a later interval.

Reducing a machine-and-method link's capacity is refused when any scheduled or in-progress interval holds more distinct samples than the new capacity. Adjust those bookings before reducing the capacity. Each interval is checked separately, counting the samples still occupying places. A capacity change and a concurrent booking cannot together exceed the new capacity.

A machine that takes several samples in one load, such as an ICP-MS with an autosampler or an incubator, is shared this way. For example, ICP-MS-01 is linked to a metals method by ICP-MS with a duration of 4 hours and a capacity of 20 samples. Pb, Cd and As are three ways of testing that use this method. Measuring Pb, Cd and As on 20 samples in one load gives 60 bookings with the same machine and interval, and they take 20 places. A 21st sample waits for the next interval, and so does a sample test of another method, even if the machine has places left.

### Releasing the machine

A booking holds its machine until the tester submits its result or marks the measurement finished, whichever comes first, which frees the machine early; the booking records when it finished. Entering a draft result starts the measurement of a booking not started yet; a result entered before the booking's slot begins takes its entry as its start. Bookings sharing the interval free their places one by one. Once none of them is running, the rooms of their steps are free from the moment the last one finished: a step reserved across it ends then, and a step reserved after it is dropped, so other work can take that time. A finished booking stays on its tester's calendar as the time it ran, unless it finished before its slot began: its event is then dropped, as the measurement never used that slot. A machine is busy from the start of a booking on it until every booking sharing that interval has its result submitted, its measurement marked finished or is cancelled, and available otherwise. Busy is not unavailability: it returns no booking to the plan. A way that needs no machine has no machine to mark. When a booking's end passes without either, the machine is free again at the end of the slot unless its tester or head asks for more time, and the tester and the head of department are notified; nothing moves by itself.

A measurement in progress past its end keeps its machine from taking a new booking only while its tester or head asked for more time, as the overrun states below say. The scheduled job `machine_bookings.overrun` checks every 15 minutes for scheduled and in-progress bookings past their end and sends the mandatory `machine_booking.overrun` notification once for each end: to the testers and heads of the booking and of the next bookings on its machine, the bookings of the earliest later interval, which the notification names as at risk. The booking's form says its end has passed, and the form of each scheduled booking on a held machine says it is at risk.

A measurement past its end is managed as an overrun, so that the plan and the answers for Sales hold its machine only as long as the laboratory expects it to run:

| Overrun state | Description |
| --- | --- |
| Overdue | The overrun job found the measurement in progress past its end, or past the end the head approved. Nobody asked for more time, so the machine is free. |
| Awaiting review | The tester reported when the measurement is expected to end, or that they cannot tell, with an optional note. The head of department is notified with `machine_booking.overrun` and given an Overrun review task, due 2 hours later by default, which accepting the estimate, setting one or marking the end unknown marks done and the measurement ending first cancels. The machine is held until the reported end, or with no end when the tester gave none, until the head decides. |
| Extended | The head accepted the tester's estimate or set one, later than now. The plan and the feasibility check hold the machine until that end and place work on it from then; the department's plan is recalculated at once. When that end passes and the measurement still runs, it is overdue again and notified again. |
| Unknown | The head found no reliable estimate. The machine is held with no end until the measurement is finished. |

Quick picks in the estimate dialog fill an end 1 hour, 2 hours, 4 hours or 1 day from now, on a slot boundary. The tester of the booking reports; the head of department, who may edit the booking, accepts, sets an estimate or marks the end unknown, and an estimate the head enters is approved at once. Entering the result or marking the measurement finished frees the machine whatever the state. A scheduled booking on the held machine never moves by itself: only the plan's proposed bookings, and a plan revision the head approves, take the new end into account. Whether the tester is held with the machine is an [open question](../../questions/laboratory.md#scheduler).

### Missing the start

A scheduled booking whose start has passed without the tester starting it is missed. It keeps its tester, machine and locations until someone acts, and nothing moves by itself. The scheduled job `machine_bookings.missed` checks every 15 minutes and sends the mandatory `machine_booking.missed` notification once for each start, to the booking's tester and the head of its department; the booking's form and list show it as missed.

The tester reschedules a missed booking, or the head does for the department: the booking takes the earliest slot after now where its tester, machine and locations are free, within 30 days, with the same length, and the head's reschedule pins it as any move by hand. Rescheduling is refused when the booking is not missed or no slot is free in that time, and the head is then asked to act. The tester may instead start the booking late or cancel it, which returns its sample test to the plan.

### Plan

Each department has a proposed plan: the system places every received, not-started sample test of the department in a proposed booking with its required resources, and a sample test whose interrupted result the head assessed as needing a retest, by the method of the interrupted measurement. While its testing task is unassigned, a proposed booking has no tester: the plan checks that an authorized tester of the department is free, without naming one. The plan is recalculated when work arrives, a booking changes, a resource becomes unavailable, a machine changes as [Machine changes](#machine-changes) says, the Lab Head changes who may test a parameter or a customer date changes. Assigning a testing task sends the `task.assigned` notification to the tester, which claiming does not. Once the task is assigned or claimed, the plan reserves the slot it found by the due date, and the tester is notified. Scheduled bookings move only through an approved plan revision or push-back, or when the Lab Head [pulls them earlier](#pulling-a-run-earlier).

The plan places sample tests one at a time in priority order, each in the earliest interval where every required resource is free, so the same inputs always give the same plan and each placement can be explained. While a testing task is unassigned, its slot holds one authorized tester of the department tentatively: the plan tries the department's people authorized for the parameter, in a fixed order, and holds the one whose slot finishes earliest for the rest of the calculation, without naming them on the booking. Two unassigned tests therefore never count on one tester at the same time, and a test no authorized tester can take by its internal due date has no slot. Pinned bookings are placed first, where the head put them. A proposed booking its tester or the head put in a slot by hand, which needs its task to have a tester, is pinned as well: it keeps that slot and machine until it is approved, returned to the plan or its task gets another tester. Approving a booking unpins it.

### Placement rule

The plan, the [feasibility check](#feasibility-check), the due date check, approval and plan revisions place work with one rule, so the same data, time, priority and constraints give the same slots.

| Rule | Description |
| --- | --- |
| Order | Pinned bookings first, where they stand; then priority class, expected return date, arrival at the department and the order the work was created in. The feasibility check places the work the laboratory holds and the order's own work in this order too. |
| Slot | Among the ways, machines and, for an unassigned task, authorized people that can take the test, the slot that finishes earliest. A tie goes to the machine, and then the person, created first. |
| Planned finish | The later of the end of the slot and the end of its last step in a location. Every comparison with an internal due date uses it. |
| Samples | Capacity counts samples. A test of a sample that already holds a place in an interval of the same machine and method joins it without taking another place. The feasibility check counts each expected sample of the order the same way. |
| Joining a run | A normal or due-soon test takes a not-started interval of the same machine and method with places left, the one that finishes first, when its planned finish is by its internal due date. Urgent work keeps the slot that finishes earliest. The plan places every test both ways and keeps the joined placement only when no test the earliest slots would finish in time misses its internal due date. |

### Combining runs

A run is the scheduled bookings sharing one machine, method and interval. A recalculation of a department may propose a plan revision that combines runs: it moves the bookings of some runs into other runs of the same method, so that whole runs are emptied and the machine starts fewer times.

| Rule | Description |
| --- | --- |
| Runs it moves | Scheduled runs of the department's own bookings that have not started, from an hour after the calculation to 14 days ahead. A run that holds a pinned booking, a booking of another department or no machine stays where it is. |
| Where they go | Another run of the same method and of the department's own bookings, on the same or another machine linked to it, with places for every sample of the run: the earliest such run. The bookings of one sample move together. Each moved test keeps its tester, who must be free there, its rooms must be free, its machine fit to use, and its planned finish by its internal due date. |
| Order | The run with the fewest samples first, then the later run, then the run created first. A run moves only when all of its bookings can; the calculation then starts again on the result, until no run moves or 200 bookings have moved. |
| Result | The revision lists the moves and the runs it saves. One that stopped at 200 moves says the calculation continues: once it is applied or rejected, the next calculation goes on from there. A calculation on the result of an applied revision proposes nothing more. |
| Approving | The head of the department or the Lab Head approves or rejects it, as the moves of any plan revision. Approving recalculates first: when the result differs, the new revision replaces it and opens for approval instead. Applying checks again that every booking is still in its run, that its tester is still authorized and free, and that every destination has its places, rooms and fit machine, and applies all moves or none. Each tester is told once, with `machine_booking.moved`. |
| With urgent work | A department has one open plan revision. A revision for urgent work replaces an open one that combines runs, and runs are not combined while a revision for urgent work is open. A head who rejects a revision that combines runs is not asked again for the same runs, moved or receiving, while the bookings it would have moved stand where they are. |
| Sales | Sales reads no revision that combines runs, as no other revision. |

The scheduled job `machine_bookings.combine_runs` makes these calculations. Each recalculation of a department's plan, a rejected combination and, every hour, each department with scheduled bookings queue one for the state of the department's scheduled bookings, once for each state, and the job skips one whose state has changed meanwhile.

### Proposed slot for testers

| Rule | Description |
| --- | --- |
| Before the task is taken | A person of the department authorized for the parameter sees, on the queued task and its sample test, the proposed slot's start and end, its machine and how many samples its interval holds, marked as proposed and reserving nothing, to be worked out again for them when they take it. Other testers see no slot. |
| Once the task is assigned or claimed | The plan works the slot out again on the assignee's working time, OverTime and leave. A slot found by the due date is reserved at once, and the assignee sees it as scheduled. When the plan finds no slot for the assignee by the due date, the sample test says whether the assignee is not free or no one can finish it in time, as in [Feasible booking](#bookings). |
| A changed slot | When a recalculation moves the proposed slot of an assigned task, the task and the sample test show that the slot changed, with the previous start, until the booking is approved or moves again, and the assignee gets one in-app notification for each change, `machine_booking.proposal_moved`. A queued task's slot changes without a notification. |
| What it shows | The sample's lab code, the parameter, the machine and the times. Never the customer or the customer's name for the sample. |
| Rights | Seeing a slot or claiming a task gives no right to read other bookings, approve a booking or read a plan revision. |

### Priority

| Class | Sample tests |
| --- | --- |
| Urgent | An accepted priority order, or a test its tester or head marked urgent with a reason |
| Due soon | A test whose internal due date is within the configured threshold, 24 hours by default |
| Normal | Every other test |

Within a class, the earlier expected return date goes first, then the earlier arrival.

### Dates

| Rule | Description |
| --- | --- |
| Expected return date | The test request carries the expected return date Sales promised the customer. Only Sales changes it, with the customer's agreement, recording the old date, the new date and the confirmation. |
| Internal due date | A sample test's internal due date is its expected return date minus the safety margin, 2 working days by default on the company working calendar, at the end of the company-local day. A margin change does not rewrite stored dates. |
| Override | The head of the department testing a sample test may override its internal due date with a reason, until its result is entered. The override stays until the head clears it; a changed expected return date recalculates only automatic dates and reports a conflict for an override later than the automatic date. |
| Working days | The company's working calendar gives the working days: its working hours, minus company-wide time off. The administrator keeps the public holidays as company-wide time off; one counted as working time is a working day. A due date on a non-working day, automatic or overridden, is kept and reported. |
| Planned finish | The plan gives each sample test its planned finish: the end of its booking. A sample test meets its internal due date when its result is submitted by then. The safety margin is kept for result approval and report signing. |
| At risk | A sample test is at risk when its planned finish is after its internal due date, when no free slot lets it finish by then, or when its booking overran. Its tester and head are notified when the risk appears, then in a daily consolidated summary until it is resolved. Overdue approvals are reminded through their signing tasks. Only a risk to the expected return date starts the Sales workflow; internal-only changes do not notify the customer. |

### Plan revisions

A recalculation that moves scheduled bookings becomes a plan revision, such as when urgent work needs a slot that other bookings hold. The revision lists every moved booking with its new slot, its internal due date and its expected return date. The head of each affected department approves the moves in their department.

A move whose planned finish passes its internal due date would miss an expected return date. Such a move is held back, and its booking keeps its slot, until Sales records the customer's agreement to a new date. The other moves are recalculated without it and can be applied. Either way, the held move is then cancelled: when the customer agrees, a new revision proposes the move; when the customer refuses, the booking stays where it is. The head may instead free capacity, such as with planned OverTime or another machine linked to the same method, and recalculate.

A booking the head places or moves by hand is pinned: plan revisions do not move it and report a conflict instead. The head is a person who may edit the bookings of the department, and a reschedule request the Lab Head approves pins the booking too; a missed booking its own tester reschedules is not pinned, and keeps a pin the head gave it. Only the scheduler changes the sample test, method, task, tester and pin of a booking. A booking stays pinned until it is cancelled, done or returned to the plan.

A department's plan has a revision when it holds a proposed booking of urgent work and the recalculation moves a scheduled booking that has not started. The recalculation places the urgent bookings and those scheduled bookings one at a time in priority order, each in the earliest free slot of its own testing method, a scheduled booking staying in its slot while that is free, so urgent work takes only the slots it needs and the bookings it displaces move on in turn. A running or pinned booking stays where it is. A move held back stays where it is too, and the calculation starts again without it, so a revision may hold back several moves. Where a pinned booking stands in the way, the revision reports a conflict: the move the plan would make if the booking were not pinned, which is never applied.

Each head approves the moves of their department, the person who may edit its bookings, as for approving a booking. The revision is applied once every move to approve is approved, exactly once even when the last two heads approve at the same time. Applying checks again that each booking is still scheduled on the machine and in the interval the revision moves it from, that its tester is still authorized and free, and that each new slot is free and fit to use; otherwise nothing is applied, and the plan is recalculated at once: a revision it changes is replaced by the new one for approval. A booking that keeps its start but takes an interval of another length, such as when the length of its machine and method changed, moves too. The bookings then leave their slots and take their new ones together, their testers are notified with `machine_booking.moved`, and the plan is recalculated so that the urgent work takes the slot it needed. The held-back moves and conflicts stay in the revision's record. A head who rejects the revision leaves the bookings in their slots; the same recalculation is not proposed again, any other is. A newer recalculation cancels a revision not yet applied, so each department has one open revision. Sales reads no plan revision: the order and its test request show how many of their tests a revision holds back for the customer's agreement and the day the last would finish, never a machine, tester or time; changing the expected return date of the test request recalculates the plan: the move is proposed in a new revision once it fits. Recording, changing or deleting OverTime recalculates the plans of the testers' departments.

For example, GC-01 has two 4-hour intervals on Wednesday. Z holds the morning and Y the afternoon; both are normal tests with the expected return date Friday, so both have the internal due date Wednesday. On Tuesday at 16:00, urgent sample X arrives with the same dates. The revision proposes X on Wednesday morning, Z on Wednesday afternoon and Y on Thursday morning. Y's move passes its internal due date, so it is held back and Sales asks Y's customer for a new date. Recalculated without moving Y, X could take only Z's morning and Z would have to go to Thursday morning, past its own internal due date, so Z's move is held back too. GC-01 has no Wednesday interval left, so X gets Thursday morning and is flagged at risk. The head of chemistry records OverTime for the tester on Wednesday from 17:00 to 21:00; the recalculated revision puts X in the morning, Z in the afternoon and Y in the evening, all before Wednesday's end, and the head approves it without asking any customer.

### Feasibility check

Ordinary orders are promised by the standard turnaround of their ways of testing, in working days from sample receipt, or later when the laboratory's load leaves their tests to finish later; the feasibility check decides [priority requests](#priority-requests). Both simulate the whole order: one test for each way of testing of each sample, placed one after another on the people authorized for its parameter in its department, the machines of its method and the rooms of its steps, by the [placement rule](#placement-rule), so that several parameters of one sample take one place in a shared interval. The order comes after the work the laboratory holds that the plan would place before it, by priority class, expected return date and arrival: scheduled and running bookings, the plans' proposed bookings and the expected tests of confirmed requests whose samples have not arrived, from their collection appointment. A priority order is urgent work, after urgent work only, from the end of its expected pickup day, or from now once that has passed. They only read: they simulate in-house resources and outsourced turnaround, including transport and processing, and move or reserve nothing. The latest finish plus the safety margin in working days gives the earliest feasible date; for an ordinary order the standard turnaround is the least it gives, and a way no free slot is found for within 30 days counts by its turnaround alone. The plan itself books only received samples; expected ones hold their place only in these simulations. A missing outsourced turnaround means the check cannot be completed. The check explains infeasibility and gives the earliest feasible date. A date the head keeps despite infeasibility stays flagged at risk and implies no reserved resources. While Sales waits for the customer's agreement to a changed date or method, the sample test is flagged at risk and keeps its accepted way; nothing is booked on an unapproved method.

The due date check of one sample test and one date answers in this order, on its department's bookings as they are, and writes nothing:

| Step | Description |
| --- | --- |
| Free slot | The earliest slot of the agreed way, with its tester, machine when needed and every room of its steps, that ends by the date, as the plan would place it. A scheduled booking of the test itself that ends later does not hold its machine. A measurement already running keeps its end: it decides the answer. A measurement past its end holds its machine until the end the head approved; without one, the check finds no slot on that machine. |
| Simulated moves | Without a free slot, the check takes the earliest slot there would be if the department's scheduled bookings that have not started moved, and lifts the fewest of them, in start order, that stand on its tester, machine or rooms. It places the test there and each lifted booking again, in priority order, in its earliest free slot. The date is feasible only when every lifted booking still ends by its own internal due date; it lists them with their new slots. Nothing moves until a plan revision is approved. |
| Reasons | When neither works, the check says what keeps the test from finishing by the date: it has passed, a measurement runs past it, the earliest free slot ends after it, the tester is not free before it, or moving a booking would pass that booking's own due date. |
| Earliest feasible date | The end of the earliest company-local day, within 30 days, by which one of the steps works. |

The head keeps a date that fails the check only by saying so: the date is refused unless the head keeps it at risk with the reason, and the plan then flags the sample test at risk as it does any test without a free slot before its date. The check does not simulate a sample test that is outsourced.

### Answers for Sales

While an order is a draft or its quotation is sent, the order shows Sales two answers from one run of the feasibility check, the same run that gives its timeline.

| Answer | Yes when |
| --- | --- |
| Can be performed | Every way of testing of the order can be done: an in-house way has a person of its department authorized for its parameter, a machine linked to its method that is in use with valid calibration when its method needs one, or a duration when it needs none, and applies to the sample type; a subcontracted way has an active subcontractor; its contract governs the outsourcing, so its accreditation is not checked. |
| In time | The check finishes every test of the order by its internal due date counted back from the date it answers for. A way no free slot is found for within 30 days is not in time. |

Each answer is yes, no or not yet assessable. When it is not yes, the order gives one reason group, the first of the table that applies:

| Answer | Reason group | What Sales does |
| --- | --- | --- |
| Can be performed | No suitable equipment at present: a way's method needs a machine and none is linked, in use and calibrated | Ask the head of department, or revise the quotation |
| Can be performed | A test cannot be performed yet: a way has no authorized person in its department, no duration without a machine, or does not apply to the sample type | Ask the head of department, or revise the quotation |
| Can be performed | The subcontractor cannot take a test at present: its subcontractor is archived | Choose another way of testing |
| In time | The laboratory cannot finish before the promised date, with the earliest date it can | Offer the customer that date |
| In time | The promised date has passed | Agree a new date with the customer |
| Not yet assessable | The order is incomplete: a line without a sample type or a way of testing, or no pickup day | Complete the order |
| Not yet assessable | The laboratory's data is incomplete: a way without a standard turnaround | Ask the administrator |
| Not yet assessable | A machine the order needs, with no free slot elsewhere, is held by a measurement past its end without an end the head approved | Ask the head of department |

| Rule | Description |
| --- | --- |
| Date it answers for | A draft answers for the requested date, or for the expected return date when the customer gave none or its priority request was accepted. A sent quotation answers for its expected return date, which stays as it was sent; when the laboratory's load changes, the answer changes and the date does not. An accepted priority order is simulated as urgent work from the end of its expected pickup day, or from now once that has passed. A confirmed order no longer shows the answers; its tests follow the at-risk rules. Once its expected return date changes after confirmation, it shows In time again: no while one of its tests is at risk, which never refuses anything. |
| Accreditation | A way outside the laboratory's accreditation scope, and a test that only an expired registration or designation covers, leave both answers unchanged; the order says how many tests print without the mark. |
| What Sales sees | The answers, the reason group and the earliest date. Never a machine, a parameter that blocks the order, a tester or a time of day, on the order, in a refusal or through the API. The order lines still name an unavailable way and its alternatives, as [Selected ways](../functional/ecommerce_module/features/sales.md#2-quotation-us-s05-to-us-s10-us-s21-us-s22-us-s27) requires. |
| Timeline | The order's timeline shows days only: the pickup day or the day samples are received from, the day testing finishes, the safety margin, the standard turnaround when it decides the date, the expected return date and whether it meets the requested date. |
| Confirming | Confirming checks both answers again. Under the confirmation setting **Warn**, the default, an order whose answer is not yes is confirmed with a warning naming the reason group, and the order records it. Under **Refuse**, it is not confirmed and the refusal names the reason group and says to revise the quotation. Orders confirmed together are checked one after another in the order of their creation, each after those before it; one refused order refuses them all. Confirming locks each in-house department of the order's ways first, in a fixed order, so two orders confirmed at the same time are checked one after the other and cannot both take the last place; the later one runs again on what the first holds. An accepted priority order is confirmed the same way. Accepting the priority request holds no work, so it locks nothing. A subcontractor that became unavailable after the quotation was sent only warns, under either setting. |
| An order no longer feasible | Sales revises the quotation while the order is claimed. The revision works the expected return date out again, asks only for the advance still needed after the verified money already on the order, and is confirmed once the customer agrees. |

The administrator turns **Refuse** on only once the conditions of the [rollout](../decisions/order-feasibility-and-combined-runs.md#rollout) hold.

### Priority requests

Checking a priority request simulates the whole order three times from the end of its expected pickup day, or from now once that has passed, by the [placement rule](#placement-rule), and writes nothing. Each run gives a return date: the latest finish plus the safety margin in working days.

| Run | How the order is placed |
| --- | --- |
| Behind | As ordinary work, after all the work the laboratory holds: scheduled, running and proposed bookings and the expected tests of confirmed requests. |
| Ahead | As urgent work, after the urgent work the laboratory holds. Scheduled and running bookings keep their slots; the proposed bookings and expected tests it goes ahead of are placed again after it. |
| Lifted | As Ahead, but the scheduled bookings of its departments that have not started, are not pinned and are not of urgent tests are placed again after it too. Running and pinned bookings never move. |

The first run whose date is no later than the requested date decides the impact:

| Impact | When |
| --- | --- |
| Fits the schedule (`no_impact`) | The Behind run meets the date, or the Ahead run meets it and places no other test later. |
| Moves other work (`safe_displacement`) | The Ahead run meets the date and places other tests later, and each still finishes by its internal due date or was already late. |
| Affects other customers (`commitment_or_deadline_risk`) | The Ahead run meets the date and leaves another test without a slot or finishing after its internal due date when it finished in time before, or only the Lifted run meets the date and moves a scheduled booking. |
| Cannot be met (`infeasible`) | No run meets the date. The earliest feasible date is the earliest date a run reaches: the Ahead run's, the Lifted run's when it is earlier, or the Behind run's when neither places every test; the check carries that run's changes. The reason group is that the laboratory cannot finish before the date, or that a measurement past its end holds a machine without an approved end. |

Each check lists the changes: the order's own slots, each test placed later than it would go without the order with its slot before and after, and whether it stays in time, finishes after its due date or is a scheduled booking that moves. Nothing moves when Sales accepts: an accepted priority order's tests are urgent when its request is confirmed, and the plan and its [revisions](#plan-revisions) move the work.

| Rule | Description |
| --- | --- |
| Review | A request that moves other work or affects other customers waits for the Head of Laboratory, who approves it or refuses it with a note to Sales. Sales may also ask for a review of a request that cannot be met: the Head of Laboratory then approves or refuses returning the results on its earliest feasible date with its changes. Approving runs the check again: when its impact or changes differ, or the earliest feasible date of a request that cannot be met differs, the review shows the new ones and stays waiting. |
| Final check | Accepting runs the check again. It accepts directly when the request fits the schedule, and after review when an approval of the same order lines and dates still holds and the impact is no worse. The expected return date becomes the requested date, or for an approved request that cannot be met the approved earliest feasible date, while the new check still cannot meet the requested date and reaches the approved one; a new check that meets the requested date only by moving other work is refused for a new review; the requested date stays as the customer gave it. Otherwise accepting stores the new answer and refuses. Confirming checks the order as any other, after locking its departments. |
| Changes | Changing the order lines, packages, quantities, ways of testing, requested date or expected pickup day clears the check and cancels a waiting review. A check from an earlier day asks Sales to check the schedule again, unless a review of it waits or was approved. |
| What Sales sees | The impact, whether it was accepted directly or after review, the review's status and note, the reason group and the earliest feasible date. Never the changes, a machine, a tester or a time of day. |

### Interruptions

| Rule | Description |
| --- | --- |
| People and rooms | Approved leave or an unavailable required location returns the scheduled bookings it overlaps to the plan, for a location also those sharing the machine interval of one it overlaps, which use the same room, and notifies the head of the booking's department with the mandatory `machine_booking.returned` notification. A measurement already started stays. The system does not assign another person by itself, and a new booking never reserves a location in an interval it cannot be used. Leave is a time-off entry of the person's resource on the working calendar; an unavailable interval is recorded on the location. |
| Machines | A machine that breaks down or loses calibration during a booking ends that booking, which becomes done and frees the machine. The data recorded so far is kept as an interrupted result, and the mandatory `test_result.interrupted` notification tells the tester and the head. The head of the department that tested it assesses it as usable, needing a retest or needing more sample; it is sent for approval only once assessed as usable. The sample test stays in testing. A retest is a new result with a new booking, on another machine only when that machine is linked to the same method: it runs by the testing method of the earlier measurement. |
| Cancelling | Cancelling a sample test ends only its own booking. Bookings sharing its machine interval continue unchanged; a measurement already started keeps its place on the machine until the interval ends, when it ends without an overrun notice, and the cancelled test keeps any recorded data with its cancellation reason. |

### Outside working hours

The head records planned OverTime for a tester, an outside-hours interval and a reason; the tester can then be booked in that interval. The scheduler never creates, moves or recalculates OverTime: moving or cancelling a booking leaves it for the head to change. OverTime extends only the tester's availability; machines and locations keep their own. Only planned OverTime is recorded, not actual hours or payroll.

### Machine changes

| Rule | Description |
| --- | --- |
| Recalculating | Adding a machine in use with testing methods, linking a machine to a method, changing a link's machine, method, duration or capacity, removing a link, changing a machine's status, archiving or restoring it, changing its maintenance interval, and recording, changing or deleting a calibration, a maintenance or a service with downtime recalculate the plans of the departments that have an in-house way of testing by one of the machine's methods or an open booking on the machine or its methods, and of no other department. A machine saved with its links and services recalculates them once. |
| What follows | Scheduled bookings the machine can no longer take return to the plan first, as [Interruptions](#interruptions) says. The plan then places waiting and urgent tests on the machine and reserves the slot of a test that has its tester, and the at-risk, outsourcing and tester-not-free flags and the plan revisions follow, as after any recalculation. |
| Sales | Draft and sent orders answer Can be performed and In time on the changed machines at once, and a draft's expected return date is worked out again when one of its ways uses the methods. A waiting priority review is checked again when the Head of Laboratory approves it. |

### Warnings

The calibration, maintenance and recent-repair warning windows are three independent settings, each 7 days by default. They warn when planning or starting within the window and never allow a blocked booking. A booking warns when it ends within the calibration window before the end of its machine's calibration date or within the maintenance window before the end of its maintenance due date, and when it starts within the recent-repair window after the day of the machine's latest repair; the booking's form shows the warning. A window of 0 days turns its warning off. Returning a machine to in use after a repair requires a calibration or maintenance record dated after the repair.

### Operations board

The Tasks app opens on the operations board, the live view of the testing work. A tester sees their own work, a head of department their department's and the Lab Head the whole laboratory's. Someone with none of these opens on their tasks.

| Rule | Description |
| --- | --- |
| Today | A tester's board lists what they do today in order of time: the bookings to start, to run and to finish, and their tests past due or at risk that have no booking yet. |
| Methods to prepare | A tester sees the testing methods of their bookings in the next 7 days, each with its samples, its first start, its machine and its steps. |
| Machine bookings | A timeline shows the machines over a day, three days or a week, from 7:00 to 19:00, with their bookings, their maintenance and the time they cannot be used. Each machine shows its state: free and until when, running, past its end, in maintenance, calibration overdue or under repair. A tester sees their department's machines and those of their bookings, their own first. A booking outside the person's own scope shows only that the machine is taken, never its sample, parameter or tester. |
| Week | A tester sees their next 7 days day by day: their bookings and the due dates of their tests. |
| Deadlines | The board lists the tests most pressing first: urgent, then at risk, then by due date; or by due date alone. A tester sees their own tests; a head sees the department's tests that are urgent, at risk, due soon or past due. The Lab Head also sees each department's load today: its runs, the hours booked, the testers busy, its pressing tests and its unassigned tests, those whose open testing task nobody holds, as the planning board counts them. |
| Needs handling | A head's board shows four figures, active orders, overdue orders, orders at risk and machines running with those past their end, above one list of what needs handling, in groups most pressing first: scheduling decisions, machines past their end, orders at risk, overdue orders, machines out of use, machines booked near their capacity, tests no department tests and unassigned tests. Each group shows its count and first three items, and opens to show all. A scheduling decision is one line, its kind, order or department and the tests it moves on which machines; reviewing it shows its moves in the details. Selecting a figure shows only its groups, and selecting it again shows all. The department workload, the machine capacity with its timeline and the orders with their tests are tabs beside the list. |
| Filters | A search finds a sample code, parameter, method, machine or tester, with or without Vietnamese accents. Filters show only what is running, past its end, missed its start, past due, at risk or urgent. A head filters by tester, the Lab Head by department too. With a department chosen, the active orders figure counts only that department's open tests and the orders that still have one, as its head's board does. |
| Details | Selecting a booking, a test, a machine or a scheduling decision shows its details beside the board: its times, warnings and method steps, the machine's coming runs and maintenance, or the decision's moves. From there it opens the record or the machine schedule. |
| Work | The board links to the person's open and overdue tasks, the tasks they can claim, and the results, laboratory file versions, bookings and change requests waiting for their approval. |
| Live | The board reads everything at one moment and reads it again every minute. It stores nothing: a machine's state and when it is free are worked out from its bookings and services each time. |

### Machine status and lab workload

The Schedule menu shows **Machine Status** and **Lab Workload** to those who read machine bookings. Testers see a machine's live status on its form and in its list. Sales and anyone else outside testing see the machines without their live status.

| Rule | Description |
| --- | --- |
| Live status | Each machine shows one state, worst first: past its end, running, in maintenance, calibration overdue, under repair, available or retired. It also shows the runs on it now as method and samples of capacity, when it is next free after its runs, the scheduled runs that follow them and its downtime, and its next run. The state can be filtered as available, busy, past its end or out of use. |
| Service warning | A machine whose calibration or maintenance is overdue, or due within 14 days, says so on its card and form. |
| Lab workload | A timeline of the bookings, by machine, by tester or by department, over a day, a week or a month. Every machine, tester or department of the person's scope is a row, idle or not, with its live state. The Lab Head sees the whole laboratory, a head of department the department and a tester only their own machines and self, with no department rows. |
| Shared runs | Bookings of one method that share a machine and an interval show as one run with its samples of capacity. Selecting it lists its bookings, each opening its record. |
| Workload filters | Urgent, at risk, past its end, proposed and pinned bookings. |
| Schedule diff | A plan revision shows its moves on the machines they touch, before and after: each booking's old slot, the slot it takes or would take and an arrow between them. A move is safe, at risk when it is held back or would end past its internal due date, or a conflict when it would move a pinned booking. The diff also shows the other bookings on those machines, their maintenance, the end of their calibration, the laboratory's non-working hours and the testers' OverTime, and counts the urgent bookings, moves, held-back moves, conflicts, deadlines at risk, runs saved and longest shift. A booking the person may not read shows only that its machine is taken. |
| Booking preview | While a head chooses the tester, machine and start of a booking, the Book Machine dialog says whether the slot is free, joins a run of the same method already booked, would end past the test's internal due date or is not free and why. When it is not free, it offers the earliest free start. It shows the machine's and the tester's bookings around the slot and the machine's downtime. It writes nothing. |

### Planning board

The Schedule menu and the Tasks app show the **Planning Board** to those who edit machine bookings: a head of department plans their department, the Lab Head any department they choose. It shows the department's plan as the [placement rule](#placement-rule) worked it out and lets the head assign, book and approve on it. It changes nothing by itself: every change goes through Book Machine, assignment, approval, return to the plan or the test's own dialogs, with their checks.

| Rule | Description |
| --- | --- |
| Queue | The department's open sample tests that await the plan, in the order the plan places them: pinned first, then priority class, expected return date and arrival. Each test is one line: its sample code, marked when urgent, parameter, tester or the tester the plan holds for it, one label of where it stands, and how late it is, or its due time when that is today or tomorrow; a later due date shows in its details. The label and how late it is read in full and line up from line to line: on a narrower queue, as beside the details, the tester gives way, and on a phone the label and how late it is take a second row. The label is its slot as machine and start, why it has none, the move it asks for or since when it runs past its end; the whole stage shows on hover and in its details. The queue is grouped by what the head does, each group with its count and folding away, and an empty group hidden: not booked yet, missed its start, running past its end, to book, booked, running, then waiting for the sample and locked outside accreditation, both folded at first and opened by a search. Within a group the tests keep the plan's order. It can be filtered as unassigned or requests, and searched with or without Vietnamese accents. |
| Timeline | The department's machines, or its testers, over a day, three days or a week, from 60 days back to 14 days ahead; an hour keeps room to read its bookings and the timeline scrolls sideways. Only machines with work, on by default and kept for the browser session, lists the machines with a booking, downtime or late booking in the period and folds the others into one line that counts and names them, with Show; for testers it folds those without a booking or OverTime. While a test or booking is dragged, the rows that take it are listed too. A row shows the machine's or tester's name; a machine's code and bench show on hover. While a machine listed has a late booking, a Late column at the start of each machine's row lists the department's bookings on it that missed their start or run past their end, on any day; selecting one shows its details, and the Lab Head drags a missed one onto its machine to reschedule it, as Reschedule does. Scheduled and running bookings are solid, proposed bookings are dashed and a pinned one shows its pin. The bookings of one run are one bar with its samples of the machine's capacity for the method. A measurement past its end holds its machine until the end its head approved, or with none, beyond the period. A finished booking is shown faded and a cancelled one struck through, apart from the run that took its slot, so past days show what was booked. A booking of another department shows only that the machine is taken. A machine's downtime is hatched; a tester's OverTime is shaded on their row. The legend shows scheduled, running, late and maintenance, or for testers at risk or past its end and OverTime; Legend shows the rest. |
| Booking by dragging | Dragging a queued test or a proposed booking onto a machine row and time opens Book Machine with that machine and start, rounded to the quarter hour; onto a tester row, with that tester. While dragging, the rows that cannot take the test say why: a machine not linked to its method or under repair, or a tester not authorized for its parameter. Over a row, a block as long as the test takes on that machine, in whole quarter hours, shows its start and end and whether it is free, joins a run with a place for its sample, which moves the start to the run's, overlaps a booking, falls in maintenance, is on a machine under repair, is held by a measurement past its end or ends after the due date. Book Machine checks the slot again before booking. A test whose sample its department has not received, or one that is scheduled or running, cannot be dragged; a scheduled booking moves through a plan revision, or the Lab Head [pulls it earlier](#pulling-a-run-earlier). |
| Suggested tester | An unassigned test whose slot the plan found shows the tester the plan holds for it; Book Machine opens with that tester chosen. |
| Assign suggested | The head previews every unassigned test with a suggested tester and its slot, unticks any, and assigns the rest at once. A test whose suggestion changed or that got a tester meanwhile is skipped with why; each assignment reserves its slot when it is free. Nothing is assigned without the head confirming. |
| Requests | A slot a tester asked for and could not reserve is listed as a request, with Approve request in its details. For the Lab Head, a reschedule request of a reserved booking is listed too, with Approve move and Refuse move; a head of department sees the booking still scheduled, with the move it waits for. |
| No department | For the Lab Head, an open test whose parameter has no way of testing in any department for its sample's type is listed apart. The Lab Head routes it by choosing an in-house way, whose department then queues it once it receives the sample. |
| Needs attention | A test at risk, without a slot before its due date, whose tester is not free, whose booking missed its start or ran past its end shows in its details why and its [bottleneck](#bottlenecks), and offers only the ways out the user may take: for urgent work, push back the day; book another machine or tester, plan OverTime for its tester, mark it urgent, change its internal due date, outsource it, or return a pinned booking to the plan; for a full schedule, plan OverTime, add a machine, or for urgent work preempt a lower-priority booking, as [Bottlenecks](#bottlenecks) says; for a missed start, reschedule; for a measurement past its end, keep the machine until a reported end. |
| Details | Selecting a test or a booking shows its sample, parameter, method, machine, tester, slot, due date and priority with its reason, and the actions above that apply to it. |
| Live | The board reads the department's plan at one moment, again every minute and after each change it opens. It stores nothing. |

### Pulling a run earlier

When a measurement finishes early, its machine and rooms are free before the end of its slot. The Lab Head fills that time on the planning board by dragging a later scheduled booking, or a whole run, onto it.

| Rule | Description |
| --- | --- |
| Who | Only the Lab Head, who edits the bookings of every department. A head of department or a tester cannot drag a scheduled booking, and the system refuses their request to pull one. |
| What moves | On a machine row, a bar of scheduled bookings that have not started: one booking, or a run, whose bookings all move together, those of other departments included. A run with a booking that started, finished or was cancelled does not move. |
| Where | An earlier start, on the quarter hour and after now, on any machine linked to the run's method, for the length of the method on that machine. A later start moves through a plan revision. |
| Dragging | Over a machine row, a block as long as the run takes there shows its start and end and whether it is free, joins a run of the same method with places for every sample, which moves the start to that run's, or why it is not free: the machine is not linked, not in use, without valid calibration, overdue for maintenance, in planned maintenance or held by a measurement past its end, the run has no place, a tester of the run is busy or outside working time, or a room of its steps is booked. |
| Moving | Dropping checks the slot again, after locking the machine and then the run's testers in a fixed order. Every booking of the run takes the new slot and machine and is pinned there, or none moves. Their calendar events, room reservations and reminders follow, the plans of their departments are recalculated, and each tester is told with `machine_booking.moved`. Who booked them and when stay as they were. |
| Due date | A slot that ends after a test's internal due date is shown as such and still allowed. |

### Bottlenecks

A test at risk, suggested for outsourcing or whose tester is not free shows what keeps it from a slot that finishes by its internal due date, on its form and on the planning board, in its card and its details. It is worked out when it is read, by the [placement rule](#placement-rule), and is not stored. A running test, one past its due date, one that has such a slot and one nobody of its department may test show none. The first that applies, in this order:

| Bottleneck | When |
| --- | --- |
| No usable machine | No machine linked to the methods of its ways is in use, calibrated and not overdue for maintenance, and none of its ways needs no machine. |
| Machine schedule full | No such machine has a slot that ends by the due date at any hour, around the bookings and the slots the plan gave the department's other tests. |
| Room unavailable | A machine has such a slot, but a bookable location of its steps is taken or unavailable in every one. |
| Testers' hours full | Machines and rooms have such a slot, but the test's tester, or for a test without one every authorized person of the department, has no working time or OverTime free in it. |

| Way out | Who and when |
| --- | --- |
| Plan OverTime | Whoever may record OverTime, for a full schedule: testers' hours, machine schedule or room. It opens OverTime for the test's tester, the tester the plan holds for it, or else the first person of the department authorized for its parameter; saving it recalculates the plan, which places the test when its machine and rooms have room in the OverTime. |
| Add machine | Whoever may create machines, and the Lab Head, when no machine is usable or the machine schedule is full. It opens the machines of the test's methods, where a new machine comes linked to the method for the duration its other machines take; saving one recalculates the plans as [Machine changes](#machine-changes) says. |
| Preempt lower-priority booking | The Lab Head, for urgent work with a full schedule. It opens the dialog that gives the urgent test the slot of a lower-priority booking that has not started on a machine or tester it can use. |

### Pushing back the day

A head fits urgent work in on a machine by pushing back the rest of its day, when the plan finds no earlier slot.

| Rule | Description |
| --- | --- |
| Asking | From an urgent test with a tester, the head chooses the machine, among those in use that run its method, the start and how many minutes to push back, by default just enough to free the urgent slot. The preview says what stands in the way, and the push-back can be asked for only once nothing does. Every scheduled booking on that machine that has not started, from that start to the end of the company day, moves later by that much. |
| Checks | Each moved booking keeps its machine and tester, who must be free at the new time, with its rooms, and must still end by its internal due date; a pinned booking does not move. The urgent test must then fit at its start. Anything that does not fit is named, and nothing is asked. |
| Allowing | The push-back is a plan revision of the kind push-back. The head of each department whose bookings move allows its moves, or the Lab Head any of them; a head allows their own department's moves when asking. Each other head is told with `plan_revision.push_back`. Refusing leaves every booking where it is. |
| Applying | Once every move is allowed, the bookings move together or not at all, as any plan revision, each tester is told with `machine_booking.moved`, and the urgent test is reserved at its start. While a push-back is open, the department's plan proposes no other revision and combines no runs. |

### Preempting a booking

The Lab Head gives the slot of a lower-priority booking to higher-priority work at once, even when the test of that booking then misses its expected return date, and hands the customer's follow-up to Sales. A plan revision instead holds back a move that would pass a due date until the customer agrees.

| Rule | Description |
| --- | --- |
| Who | Only the Lab Head, who edits the bookings of every department, preempts a booking, with **Preempt Booking** on the booking's form or in its details on the planning board. Nobody else sees the action. |
| What | A scheduled booking that has not started. A running, done, proposed or cancelled booking is refused. The Lab Head gives a reason, and may name the test the slot is for: one of a higher priority class than the booking's test, and the booking then uses a machine linked to a method of a way that test can be tested by, a retest only by the method of its earlier measurement, or that test's tester, or before it has one, a person of its department authorized for its parameter. A booking whose test is not of a lower priority class than the named test is refused. |
| Timeline | The dialog shows the machines of the bookings that can be preempted for the named test, from now to a day after its due date, with the test's due date and every open booking on them: those that can be preempted are marked by priority class and chosen with a click; the others are shown only. Choosing one says which machine and tester it frees and when, and warns when it starts after the named test is due. Without a named test, it shows the chosen booking's machine around it. Showing it writes nothing. |
| Freeing | Only the booking is cancelled, recording who preempted it, when, why and for which test. Its machine place, its tester's calendar event and the reservations of its step locations are freed at once; its sample test and order stay open. |
| Plan | The plans of the booking's department and of the named test's department are recalculated at once: waiting urgent work takes the freed slot as it would any free slot, and the named test's own scheduled bookings that start later go back to the plan first so that it can take it, kept only when the plan then books the named test to end sooner; otherwise they stay as they were, so a later slot the Lab Head approved is not lost, and the displaced test is placed again, or stays without a slot and is flagged at risk when none finishes by its internal due date. |
| Tester | The booking's tester is told with the mandatory `machine_booking.preempted` notification, naming the booking, its start and the reason. |
| Sales | The test request and its order show how many of their open tests lost their booking this way, have not been reserved again since, and are at risk of missing their internal due date, and the earliest return date the laboratory can give: the day the last of them finishes, in its slot or in the earliest free slot for its tester with nothing scheduled moved, plus the safety margin. The order's salesperson is told on the order once, when the preemption puts the expected return date at risk, instead of the usual at-risk notice. Never a machine, a tester, a parameter or a time of day. The warning clears once a later expected return date, or new capacity such as OverTime, brings the tests back in time. |

### Data

The tables are drawn in [laboratory.prisma](../infrastructure/database/laboratory/laboratory.prisma). A department's plan is its proposed bookings and has no table of its own. Whether a machine is busy is worked out from its bookings in progress, including one past its end, and is not stored. A sample test's arrival is when its department received the sample, and its planned finish is the end of its booking.

| Table | Holds |
| --- | --- |
| `medilab_machine_method` | A machine linked to a testing method, with the booking duration and the capacity in samples |
| `medilab_parameter_method` | The duration and capacity of a way whose method has no machine |
| `medilab_machine_booking` | A booking: its sample test, method, tester, interval, machine when needed, state and pinned flag, when its measurement finished, the authorized tester a proposed slot of an unassigned task holds, when the plan last moved its proposed slot with the start it had before, for a measurement past its end its overrun state, estimated end and note, who reserved it and when, and the start and machine its tester asks to move it to with their reason, or the Lab Head's reason for refusing the last request, and for a booking the Lab Head preempted, who did it, when, why and for which test |
| `calendar_event` | The tester's event of a scheduled booking, and a reservation of each bookable step location |
| `medilab_plan_revision`, `medilab_plan_revision_move` | A plan revision of a department, whether it makes room for urgent work or combines runs, the runs it saves and whether its calculation continues; each booking it moves, holds back or finds in conflict, with the previous and the new machine and interval, the approving head and the move's state |
| `medilab_parameter_authorization` | The parameters the Lab Head authorized each person to test |
| `medilab_overtime` | Planned OverTime of a tester, with the tester's department for the head's department scope |
| `medilab_location_unavailability` | Intervals a location cannot be used |
| `medilab_machine_service` | Done and planned services, with the downtime a planned maintenance reserves |
| `medilab_test_request`, `medilab_committed_date_change` | The requested and expected return dates, and each change of the expected return date with the customer's confirmation; the order in E-commerce (`sale_order`) carries both dates while it is quoted |
| `medilab_sample_test` | The internal due date and the head's override with its reason, the urgent mark with its reason, the at-risk flag, and whether outsourcing is suggested or its assignee is not free |
| `medilab_test_result` | The booking a result was measured in, and the head's assessment of an interrupted result |

The three warning windows, the due-soon threshold and the safety margin are settings, and so is whether confirming an order no longer feasible warns or refuses.

### Upgrading today's bookings

The upgrade keeps every booking, calendar event and reminder, and creates nothing the laboratory did not record.

| Data | After the upgrade |
| --- | --- |
| Way-and-machine links | One machine-and-method link for each machine and method of the ways linked to it, with capacity 1. Its duration is the run time of those links, or the longest of them when they differ; the upgrade logs each such link. The way-and-machine table is dropped, and the permissions of its links move to the new links, so roles keep them. |
| Ways | Every way of a method linked to a machine can be booked on that machine. An in-house way whose method has no machine keeps capacity 1 and an empty duration, and cannot be booked until it has one; the upgrade logs each. |
| Queued bookings | Proposed, keeping their sample test, task, department and tester. They had no interval, calendar event or location reservation; the first recalculation of the plan places them. Their method is filled from the sample test's way. |
| Scheduled, in-progress, done and cancelled bookings | Unchanged, with their machine, interval, calendar event, location reservations and reminders; reminders follow their calendar event. None is pinned. Their method is filled from the sample test's way. |
| Queue order | The time a booking joined the queue and its copied due date are dropped: the plan orders by priority class, expected return date and arrival. |
| Results | Linked to the booking of their sample test whose machine and start they match, when exactly one does; otherwise left without a booking. None is interrupted. |
| Test requests and orders | The expected date of a test request, copied from its order's date the customer expects the results, becomes both the requested and the expected return date. An order's expected result date becomes both its requested and its expected return date. |
| Machine services | Every existing record is a done service without downtime. |

No authorization, OverTime, location unavailability, plan revision or urgent mark is created. After the upgrade:

- The administrator sets the capacity of each machine-and-method link of a machine that takes several samples in one load, such as an ICP-MS or an incubator, and checks the durations the upgrade logged.
- The administrator enters the duration of each logged in-house way without a machine, and removes a machine-and-method link where a machine must not run every way of that method.
- The Lab Head enters the authorization list. Existing assignments and bookings stay, but nobody is assigned, claims or is booked for a parameter they are not authorized for.

## Related documents

- [Testing schedule](../business/testing-schedule.md)
- [Laboratory overview](../functional/laboratory_module/overview.md#testing-work-and-scheduling)
- [Tester](../functional/laboratory_module/features/tester.md)
- [Head of department](../functional/laboratory_module/features/head-of-department.md)
- [Shared technical features](../functional/shared.md#sh-11-schedules-and-reminders)
- [Specs](readme.md)
