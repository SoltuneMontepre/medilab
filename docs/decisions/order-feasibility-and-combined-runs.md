# Order feasibility and combined runs

Approved by the owner on 2026-11-30.

## Context

Sales promises an expected return date from an estimate, but has no plain answer to whether the laboratory can perform an order at all, or finish it by the date. Testers see the slot the plan proposes only once a testing task is theirs. The plan places each sample test in its own earliest slot and never proposes measuring tests of one method together, so a machine that takes several samples in one load runs more often than it needs to.

The order's simulation and the department's plan also choose slots by different rules, so an estimate could promise what the plan then cannot place.

## Decision: Sales sees two answers with a reason group

An order shows Sales two answers, **Can be performed** and **In time**, each yes, no or not yet assessable, with a short reason group when the answer is not yes. A reason group says what Sales does next, never which machine, parameter, tester or slot is involved. The same limit holds on the order, in the refusal of a confirmation and through the API.

**Rationale.** Sales needs a decision to close with the customer, not the laboratory's schedule. Naming a machine, a tester or a blocked parameter exposes internal resources and invites Sales to negotiate the plan.

**Options not chosen.** A plain yes or no without a reason, which leaves Sales unable to act; the laboratory's full explanation, which shows resources Sales must not see.

## Decision: one placement rule for the simulation and the plan

The order's simulation and the department's plan place work with the same rules: priority order, slot choice, grouping by sample, room steps counted in the planned finish, and a tentative hold on an authorized tester while a testing task is unassigned. An answer the simulation gives is the placement the plan makes from the same data.

**Rationale.** Two rules give two answers. Sales would promise a date the plan cannot keep, or refuse an order the plan could place.

## Decision: confirmation refuses an order that is no longer feasible, behind a setting

Confirming an order checks both answers again. The setting starts at warning: the order can be confirmed with a warning. It moves to refusing only once the conditions of the rollout below hold.

**Rationale.** Refusing on data that is not yet complete, such as a missing authorization, would stop orders the laboratory can do.

## Decision: testers see the proposed slot of work they may take

An authorized tester of the department sees the slot the plan proposes for a testing task they may claim, and the assignee sees it once the task is theirs. Seeing or claiming a task gives no right to approve a booking or a plan revision. Customer information stays hidden from testers.

## Decision: combined runs

The plan prefers an existing not-started run of the same machine and method with places left, when every test it moves still finishes by its internal due date. A recalculation may also propose a plan revision that moves scheduled, not-started bookings into other runs of their method, so that whole runs are emptied, for the head of department or the Lab Head to approve. Pinned bookings never move.

**Rationale.** A machine that takes several samples in one load costs a run each time it starts; measuring tests of the same method together saves runs and tester effort without missing a date.

## Decided points

The owner settled these points with the defaults the plan proposed.

| # | Point | Decision |
| --- | --- | --- |
| 1 | A subcontractor whose accreditation expires or that is archived after the quotation was sent | Confirmation warns and does not refuse; a draft order is still refused when it is sent |
| 2 | A customer who refuses a new date after paying the advance | No change: there is no refund flow, Sales handles it outside the system |
| 3 | A way with no free slot within the 30-day horizon | In time is no, with the reason group that the laboratory cannot finish before the date; the estimate keeps counting the way by its turnaround |
| 4 | Messages that name ways, parameters and subcontractors at the order line | Kept, since Sales needs them to choose another way; messages from the simulation give a reason group |
| 5 | Who Sales contacts when an order cannot be performed | The head of department, outside the system |
| 6 | "Can be met only by outsourcing named parameters" | Shown only to the laboratory; Sales sees that the laboratory cannot finish before the date |
| 7 | Which date the expected return date is | As [Sales](../functional/ecommerce_module/features/sales.md#2-quotation-us-s05-to-us-s10-us-s21-us-s22) states it |
| 8 | How a tester learns a proposed slot changed | A mark on the task and form, and an in-app notification; no push or e-mail |
| 9 | Proposed slots in Medilab Mobile | Not shown; the phone shows approved bookings only |
| 10 | A database constraint against a tester's overlapping bookings | Not now: approvals lock the tester and check at commit |
| 11 | Due soon tests joining a run, and runs moving to another machine of the same method | Both allowed |
| 12 | Combining runs without a machine, or runs holding another department's bookings | Not combined |
| 13 | In time for an order whose expected return date changed after confirmation | Shown, never refusing |
| 14 | Proposed slots on the machine schedule for testers | Not shown |

### Requirements

| ID | Priority | Requirement |
| --- | --- | --- |
| FEA-01 | P1 | An order shows Can be performed and In time as yes, no or not yet assessable, with a reason group when not yes. |
| FEA-02 | P1 | No answer, refusal or API read open to Sales names a machine, a blocked parameter, a tester or a time slot. |
| FEA-03 | P1 | The simulation and the plan place the same work at the same slots from the same data, time, priority and constraints. |
| FEA-04 | P1 | Two orders cannot both be confirmed onto the same last place, in one batch or in two transactions. |
| FEA-05 | P1 | A tester is never booked on two machines at once, by a plan, an approval or a revision. |
| FEA-06 | P2 | An authorized tester sees the proposed slot of a task they may claim; nobody else outside the department's heads sees it. |
| FEA-07 | P2 | Confirmation refuses an order that is no longer feasible only after the rollout conditions hold; until then it warns. |
| FEA-08 | P2 | A combined-run revision never moves a pinned booking, never exceeds a capacity, never moves a test past its internal due date and proposes nothing more once applied. |

### Rollout

Refusing at confirmation is turned on only when all of these hold:

1. The agreement tests of the simulation and the plan pass on `main`.
2. A read-only review of production finds no in-house way offered for ordering without an authorized tester, confirmed by the Lab Head.
3. The same review gives an answer for every claimed order with a sent or accepted quotation, and each order answered no has a follow-up.
4. The path of an order whose advance is paid and that is no longer feasible is verified: revise, keep the money received, agree and confirm again.

## What this decision does not decide

It does not add a refund, a database constraint on a tester's bookings, proposed slots on the phone or the machine schedule, or combining runs without a machine or across departments.

## Related documents

- [Scheduling](../specs/scheduling.md)
- [Testing schedule](../business/testing-schedule.md)
- [Sales](../functional/ecommerce_module/features/sales.md)
- [Tester](../functional/laboratory_module/features/tester.md)
- [Head of department](../functional/laboratory_module/features/head-of-department.md)
