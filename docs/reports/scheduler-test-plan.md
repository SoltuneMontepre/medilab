# Scheduler test plan

The test plan of the department plan scheduler: the suspected defects to reproduce, ranked, the defects reproduced and fixed, and the rules no test covers yet. It is checked against [Scheduling](../specs/scheduling.md) and [Testing schedule](../business/testing-schedule.md).

## Context

- **Code:** `main` at 97e34b62, after the proposed plan, combined runs and the answers for Sales were merged. The [WF-03 test plan](wf-03-test-plan.md) describes the machine queue that came before it.
- **Paths:** files under `src/core/modules/sol_laboratory/models/`, named without their folder since each name is unique there; `notifications/` and `system/` are given where two files share a name. Files of E-commerce start with `sol_commerce/`.
- **Evidence:** every suspected defect comes from reading the code against the spec and is not reproduced yet. **Confirmed** means the code path was read end to end; **plausible** means it depends on data or timing not checked. The P0 defects are reproduced and fixed; [Reproduced and fixed](#reproduced-and-fixed) lists them.
- **Spec questions:** rows marked **Q** depend on a rule the owner has not decided. They are in [Laboratory questions](../../questions/laboratory.md) and are tested only once answered.

## Method

1. Reproduce each row as a failing module test in the test file the row names, following [Fixing a bug](../workflows/fixing-bug.md). A row that does not reproduce is closed with the test that shows the rule holds; keep that test.
2. A row that reproduces becomes a bug issue with [Reporting a bug](../workflows/reporting-bug.md). Its failing test lands with the fix, never as an expected failure.
3. Run the P0 rows first, then P1. P2 rows are measured with query counts and are opt-in.
4. Concurrency rows use the race harness of `schedule_race_case.py` and `scheduling_concurrency_case.py` in `sol_laboratory/tests/`, with two real transactions.

| Priority | Meaning |
| --- | --- |
| P0 | A machine, tester or room is used twice, a booking is reserved without approval, or recorded data is lost |
| P1 | A wrong answer, date, risk flag or notification; a recalculation that does not happen |
| P2 | Performance |

## Suspected defects

### A. Running a booking

| ID | Pri | Defect | Scenario | Rule | Where | Conf. |
| --- | --- | --- | --- | --- | --- | --- |
| RUN-06 | P1 | An overrun does not flag the test or the next bookings at risk | A booking overruns by 2 hours with its due date later: `at_risk` stays false for it and for the next interval, and neither is in the daily summary | Dates → At risk; Releasing the machine | `sample_test_priority.py:160-173` | Confirmed |
| RUN-07 | P1 | A scheduled booking never started does not hold its machine | Its end passes: the overrun job says it holds the machine, but the plan and a reschedule book new work there, and the form shows no warning | Releasing the machine | `machine_booking_conditions.py:37-39, 124-138` | Plausible, Q |
| RUN-08 | P1 | A shared run that overruns notifies once per booking | 20 bookings share an overrunning interval: the testers and heads of the next interval get 20 notifications | Overrun notified once for each end | `machine_booking_scheduled_job.py:91-135` | Plausible |
| RUN-09 | P1 | A maintenance window of 0 days still warns | Window 0, booking ends after the maintenance due day: it warns | A window of 0 days turns its warning off | `machine_booking_conditions.py:57` | Confirmed |
| RUN-10 | P1 | The repair window warns at 0 days and for bookings before the repair | Window 0 still warns on the repair day; a booking that started before the repair also warns | Warnings | `machine_booking_conditions.py:65-66` | Confirmed |
| RUN-11 | P1 | Leave over only a room step does not return the booking | A 2-hour room step ends after the machine interval; leave covering only the step leaves the booking scheduled | Interruptions → People and rooms | `resource_calendar_leaves.py:49-56` | Plausible |
| RUN-12 | P1 | A refused reschedule does not ask the head | No slot within 30 days: the tester gets an error, the head is told nothing | Missing the start | `machine_booking_missed.py:67-74` | Plausible |
| RUN-13 | P1 | One overrun on a machine blocks its reschedules for 30 days | Another measurement overran by 5 minutes: `_free_slot` finds nothing in 30 days and the reschedule is refused | Missing the start | `machine_booking_conditions.py:165`, `machine_booking_missed.py:57-74` | Plausible |
| RUN-14 | P1 | A booking starts at any time and in any state of its sample | A booking for next Monday is started today, or on a held machine, or after its sample went on hold | Eligibility; Releasing the machine | `machine_booking.py:531-536` | Plausible |
| RUN-15 | P1 | A repair recorded as downtime does not end the running booking | Repair service with downtime from now, machine left in use: only scheduled bookings return; the running one goes on | Interruptions → Machines | `machine_booking_conditions.py:179-189` | Plausible |
| RUN-16 | P1 | A sample put on hold keeps its scheduled booking | The sample goes on hold after approval: the booking stays and can be started | Eligibility | `sample_test_eligibility.py:25-43` | Plausible |
| RUN-17 | P1 | A missed or overrun booking is notified again after 90 days | The cleanup removes the job item and the read notification; the next run notifies again | Notified once for each start or end | `machine_booking_scheduled_job.py:57-58, 93-94` | Plausible |

### B. The plan and runs

| ID | Pri | Defect | Scenario | Rule | Where | Conf. |
| --- | --- | --- | --- | --- | --- | --- |
| PLN-02 | P1 | `proposal_moved` is not sent when a slot returns to an earlier start | A→B (sent), B→A (sent), A→B: the key for B exists, nothing is sent | One notification for each change | `machine_booking_placement.py:199`, `notifications/mail_message.py:80-82` | Confirmed |
| PLN-03 | P1 | The previous start is wrong after a slot is lost and regained | Mon 8→Mon 10, then no slot, then Tue 9: no notification and the previous start still shows Mon 8 | A changed slot | `machine_booking_plan.py:74-76` | Confirmed |
| PLN-04 | P1 | The hourly combination never sees a run entering the 14-day window | The state hash covers every future booking and ignores the window; an unchanged state gives the same key, so the hourly queue does nothing | Combining runs, hourly queue | `machine_booking_scheduled_job.py:33-44`, `system/scheduled_job.py:188-195` | Confirmed |
| PLN-05 | P1 | A state that returns to an earlier value is not recalculated | State S→T→S: key S already exists, so the revision of T, or none, stays | Once for each state | Same as PLN-04 | Confirmed |
| PLN-06 | P1 | No combination after an urgent revision closes | The job skips state S while an urgent revision is open; rejecting it queues nothing and key S is used | Combining runs → With urgent work | `machine_booking_combine.py:91-95` | Confirmed |
| PLN-07 | P1 | A run is combined away after one of its bookings started early | One booking of a run is started before its start time; the rest is still moved | Runs it moves have not started | `machine_booking_combine.py:116-137` | Plausible |
| PLN-08 | P1 | Slot ties go to the machine first by code, not first created | Machine B created before A, both finish at once: A wins | Placement → Slot | `machine_method.py:28`, `machine_booking.py:727-734` | Confirmed |
| PLN-09 | P1 | The slot is chosen by its machine end, not its planned finish | Way X ends 10:00 with a room step to 12:00, way Y ends 11:00 without rooms: X is chosen | Placement → Slot, Planned finish | `machine_booking_placement.py:60, 81` | Plausible, Q |
| PLN-10 | P1 | Leave or a room closure over proposals only does not recalculate | Leave overlaps only proposed slots or held testers: the proposals stay inside the leave; a company holiday never recalculates | Recalculated when a resource becomes unavailable | `resource_calendar_leaves.py:40-66`, `machine_booking_interruptions.py` `_return_to_plan` | Confirmed |
| PLN-11 | P1 | Changing a machine-and-method link does not recalculate | Unlinking a machine or changing the duration: proposals keep the old machine or length, and approval does not check the link | Recalculated when a resource changes | `machine_method.py` | Plausible |
| PLN-12 | P1 | Becoming a priority order does not recalculate | `priority` is a stored computed field, recomputed outside `write()` | Recalculated when a customer date changes | `test_request_plan.py:24-26` | Plausible |
| PLN-13 | P1 | A test whose first handover is not received goes last | Arrival is taken from the first handover only; without `received_at` it is the maximum date | Order by arrival | `sample_test_priority.py:99-115` | Plausible |
| PLN-14 | P1 | Archived people or people without a calendar are held | A former tester with an authorization left in place is held; a person with no employee gets the full company calendar | Tentative hold | `machine_booking_plan.py:153-168` | Plausible |
| PLN-15 | P2 | Combining runs grows about cubically | `_rejected_combinations` searches once per move of every rejected revision; `_combine_target` re-runs `_fits` per member, candidate and restart | — | `machine_booking_combine.py:197-228, 255-262` | Confirmed |
| PLN-16 | P2 | The tester's task list runs about 6 queries per task | 80 queued tasks give about 500 queries | — | `task_proposed_slot.py:35-45` | Confirmed |
| PLN-17 | P2 | Each recalculation refreshes the risk of every active booking | `_planned_finish` may search per booking, outside what `test_plan_query_counts` measures | — | `machine_booking_plan.py:81-86` | Plausible |

### C. Approval, pins and plan revisions

| ID | Pri | Defect | Scenario | Rule | Where | Conf. |
| --- | --- | --- | --- | --- | --- | --- |
| APR-08 | P1 | A head of another department is pinned as head | The head of chemistry is the tester of a microbiology booking and moves it: it is pinned | The head may edit the bookings of the department | `machine_booking.py:519` | Confirmed |
| APR-09 | P1 | Approving urgent work directly leaves its revision open | Revision R moves Z for urgent X; the head approves X's own slot; R stays open and can still move Z | Recalculated when a booking changes; a newer recalculation cancels a revision | `machine_booking_approval.py:92`, `sample_test.py:441-447` | Confirmed |
| APR-10 | P1 | A stale revision stays open for ever | Another department takes a destination slot, or a moved booking's start passes: every approval fails and nothing recalculates; combining runs is blocked | One open revision | `plan_revision.py:163-178`, `plan_revision_move.py:136-172` | Plausible |
| APR-11 | P1 | A revision rejected before the last is proposed again | Reject A, reject B, recalculate A: A is proposed again | Rejection not proposed again | `plan_revision.py:137-143` | Confirmed |
| APR-12 | P1 | Urgent work never moves another department's booking | Urgent work in A needs a slot B holds: no revision, A's test is placed late | The head of each affected department approves | `machine_booking_revision.py:41-48` | Confirmed, Q |
| APR-13 | P1 | Urgent unassigned work moves bookings for a slot no tester can take | The revision recommends with an empty person | Tentative hold | `machine_booking_revision.py:109-117` | Plausible |
| APR-14 | P1 | A revision of held or conflicting moves only never closes | Nothing to approve and nothing closes it when the customer refuses; it blocks combining runs | Plan revisions | `plan_revision.py:156-178` | Plausible |
| APR-15 | P1 | OverTime is booked over approved leave | OverTime is added after leave is taken out | Outside working hours | `machine_booking_overtime.py:19-38` | Plausible, Q |
| APR-16 | P1 | A head moves OverTime to another department's tester | Editing their own tester's OverTime and changing the person | OverTime in the head's department | `overtime.py:60-63` | Plausible |
| APR-17 | P1 | A head who is also a moved tester is not told of the move | The approver is skipped | Testers notified with `machine_booking.moved` | `plan_revision_move.py:222` | Confirmed, Q |
| APR-18 | P1 | Approving or applying several bookings can deadlock | Locks are taken per booking, so two transactions cross machine and tester locks; Odoo retries | Locks its machine and then its tester | `machine_booking.py:259-280` | Plausible |

### D. Due dates and answers for Sales

| ID | Pri | Defect | Scenario | Rule | Where | Conf. |
| --- | --- | --- | --- | --- | --- | --- |
| FEA-01 | P1 | An order with one way without a slot gets no earliest date | One way finds no slot in 30 days: In time is no and Sales reads "Ask the head of department" with no date | A way without a slot counts by its turnaround | `test_request_feasibility.py:101, 143-144` | Confirmed |
| FEA-02 | P1 | The earliest date offered is before the standard turnaround | Turnaround 5 days, idle laboratory: the date offered is tomorrow plus the margin, and sending the quotation then refuses it | The standard turnaround is the least it gives | `test_request_feasibility.py:146-152` | Confirmed |
| FEA-03 | P1 | Can be performed is yes for a machine that is not fit to use | Calibrated but overdue for maintenance, or held: yes, then In time no without a date | Can be performed | `parameter_method.py:184-197` | Confirmed |
| FEA-04 | P1 | A subcontractor with an expired accreditation can take a test | `accreditation_expiry` is never read | The subcontractor cannot take a test | `parameter_method.py:184-197` | Confirmed |
| FEA-05 | P1 | A draft joins a run up to 30 days away | A draft has no due date, so every joined placement is in time | Joining a run | `test_request_simulation.py:89, 428, 456` | Confirmed |
| FEA-06 | P1 | A draft is placed after all held normal work | The draft's key is (normal, latest date) and never due soon | Placement → Order | `test_request_simulation.py:147` | Confirmed |
| FEA-07 | P1 | Held expected tests ignore the priority class | They are sorted by expected return date only | Placement → Order | `test_request_simulation.py:210` | Confirmed |
| FEA-08 | P1 | Expected samples of a partly received request hold no place | A request in testing still expects samples: they are left out | Feasibility check | `test_request_simulation.py:43, 177` | Plausible |
| FEA-09 | P1 | Accepting a priority request counts each parameter as a sample | Pb, Cd and As of one sample take three places, and acceptance is refused | Several parameters of one sample take one place | `test_request_estimate.py:124`, `sol_commerce/sale_order_priority.py:267` | Confirmed |
| FEA-10 | P1 | Accepting a priority request and its In time answer disagree | Acceptance runs behind all urgent work, the answer on the expected date; acceptance never checks Can be performed; a Sunday requested date passes one and fails the other | One run of the feasibility check | `test_request_estimate.py:111-135`, `test_request_feasibility.py:161` | Confirmed |
| FEA-11 | P1 | The earliest date offered fails its own In time | Margin 2, finish on Saturday OverTime: earliest Tuesday, but 2 working days before Tuesday is Friday | Answers for Sales | `test_request_feasibility.py:152, 161` | Confirmed |
| FEA-12 | P1 | One missing turnaround hides a missing machine | A way without a turnaround forces Can be performed to yes | One reason group, first of the table | `sol_commerce/sale_order_feasibility.py:155-160` | Confirmed |
| FEA-13 | P1 | The date check counts the machine end, not the room step | The test's own booking ends 10:00, due 11:00, room step to 12:00: feasible | Planned finish | `sample_test_due_date_check.py:86` | Confirmed |
| FEA-14 | P1 | The date check lands lifted bookings on bookings it did not lift | Lifted bookings ignore every movable booking, so the moves cannot be applied | Simulated moves | `sample_test_due_date_check.py:110-111` | Confirmed |
| FEA-15 | P1 | The date check moves pinned bookings | Pinned bookings count as movable: feasible, but no revision moves them | Pinned bookings never move | `sample_test_due_date_check.py:120-135` | Confirmed |
| FEA-16 | P1 | The date check of an unassigned test checks no tester | Feasible while every authorized tester is booked; a test asserts this today | Free slot with its tester | `sample_test_due_date_check.py:77, 92` | Confirmed |
| FEA-17 | P1 | The date check tries one slot only | A later slot that needs fewer moves is never found | Lift the fewest | `sample_test_due_date_check.py:103, 173-177` | Confirmed |
| FEA-18 | P1 | A held move with no slot is not counted for Sales | Sales sees 0 waiting and the customer is never asked | Plan revisions → held moves | `machine_booking_revision.py:84` | Confirmed |
| FEA-19 | P1 | The waiting count drops once the revision is applied or rejected | Only moves of proposed revisions count | Held until the customer agrees | `test_request_agreement.py:31` | Plausible |
| FEA-20 | P1 | An earlier internal date alerts Sales | The head overrides the due date earlier; the salesperson is told the expected return date is at risk | Only a risk to the expected return date starts the Sales workflow | `sol_commerce/sample_test_risk.py:20-36` | Plausible |
| FEA-21 | P1 | "Date passed" follows the user's time zone | Near midnight, a user in another time zone than the company flips the answer | Company-local day | `test_request_feasibility.py:65, 102` | Plausible |

## Reproduced and fixed

Each test failed on the code before its fix. Tests are in `sol_laboratory/tests/`.

| ID | Defect | Fix | Test |
| --- | --- | --- | --- |
| RUN-01 | Opening a draft result freed the machine | A draft result starts the measurement; sending it ends the measurement | `test_machine_conditions.py`: `test_sending_the_result_frees_the_machine_before_the_booking_ends`, `test_a_draft_result_starts_a_booking_that_was_not_started` |
| RUN-02 | A breakdown after a draft result created no interrupted result | The draft becomes the interrupted result and the booking ends | `test_interruptions.py`: `test_a_failure_after_a_draft_result_keeps_the_draft_as_the_interrupted_result` |
| RUN-03, RUN-04 | A draft result booked a machine a done or overrunning measurement held | Done bookings in the interval and measurements running past their end make the machine busy | `test_result_machine_booking.py`: `test_a_machine_a_done_or_overrunning_measurement_held_is_not_offered` |
| RUN-05 | Cancelling a running test freed its machine at once | The measurement keeps its place until its end, when the overrun job ends it without a notice | `test_interruptions.py`: `test_a_cancelled_measurement_keeps_its_machine_until_its_end` |
| PLN-01 | A head-pinned unassigned task held no tester | A slot is chosen by hand only once the task has a tester | `test_booking_approval.py`: `test_a_proposal_of_a_task_nobody_holds_is_not_put_in_a_slot_by_hand` |
| APR-01 | Approving from the sample test approved a slot the head never saw | A slot taken meanwhile is not approved; the plan proposes a new one and the head is warned | `test_booking_approval.py`: `test_approving_from_the_test_a_slot_taken_meanwhile_proposes_a_new_one_without_approving_it` |
| APR-02 | A pinned slot past the due date was approved | Approval checks the planned finish against the internal due date | `test_booking_approval.py`: `test_a_slot_pinned_past_the_due_date_is_not_approved` |
| APR-03 | A tester moving a head-pinned booking unpinned it | Its own tester rescheduling a missed start keeps the pin; only an editor of the booking's department pins | `test_pinned_bookings.py`: `test_its_tester_rescheduling_a_missed_booking_the_head_pinned_keeps_the_pin` |
| APR-04 | A scheduled booking's tester, pin or method could be written over RPC | Only the scheduler writes the sample test, method, task, tester and pin | `test_booking_approval.py`: `test_the_tester_and_pin_of_a_booking_are_not_written_directly` |
| APR-05, APR-07 | A proposal created over RPC was approved on any length or a second reservation, and a missing way cleared the test's way | Approval checks the method's length on the machine, the test's other reservations and the way | `test_booking_approval.py`: `test_a_proposal_made_outside_the_plan_is_approved_only_as_its_method_runs` |
| PLN-18 | A run longer than the tester's working day, such as a 48-hour Coliforms incubation, never got a slot, so its order was never in time and gave no earliest date | An unattended run starts in the tester's working time and the machine runs on after it | `test_machine_conditions.py`: `test_a_run_longer_than_the_working_day_starts_in_working_time_and_runs_past_it` |
| APR-06 | Two recalculations at once opened two revisions | A recalculation that changes the department's revisions locks the department first | `test_plan_revision_renew_races.py`: `test_two_recalculations_at_once_leave_one_open_revision` |

## Rules no test covers

These are not defects; each needs a test that asserts the rule.

| Area | Rule to assert |
| --- | --- |
| Running | Marking the measurement finished frees the machine for the plan; a shared interval stays busy while one sharer runs past its end; a late start of a missed booking; a booking rescheduled and missed again is notified again |
| Running | A reschedule respects rooms, location closures, the tester's other bookings, OverTime and the calibration limit |
| Running | Leave edited after approval; a lost calibration in a shared interval of several samples; a retired or archived machine; the maintenance due day at the end of the company-local day |
| Running | The at-risk flag clears when the risk is resolved; one daily summary per company-local day across UTC midnight |
| Plan | Choosing the authorized person who finishes earliest, the fixed person tie-break, leave of the held person |
| Plan | A test no authorized tester can take has no slot; a slot is reserved once the task is assigned or claimed; approving a tester's slot unpins |
| Plan | Recording, changing and deleting OverTime moves a proposal; a changed expected return date recalculates |
| Plan | Joining for a due-soon test; joining a proposed interval; a join refused because a room step ends after the due date |
| Runs | The 1-hour and 14-day window; another department's booking and a run without a machine stay; the tester, room and machine are checked at the destination; one sample's bookings move together; the order of runs; `machine_booking.moved` sent once per tester |
| Revisions | Two concurrent approvals of one tester on two machines; apply racing a recalculation; a machine losing calibration or a tester on leave before apply; a booking started before apply; a tester reading or deciding a revision |
| Due dates | A public holiday inside the margin; an override refused once the result is entered; the "tester not free" reason; no feasible day within 30 days |
| Sales | Sample type not applicable; expired registration or designation; a line without a sample type or way; a draft answers for its requested date or else its expected return date; refusal under Refuse names no machine, tester or time, also through the API |

## Related documents

- [Scheduling](../specs/scheduling.md)
- [Testing schedule](../business/testing-schedule.md)
- [WF-03 test plan](wf-03-test-plan.md)
- [Testing conventions](../conventions/testing.md)
- [Reports](readme.md)
