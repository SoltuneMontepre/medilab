# A plan revision moves my department's bookings
Keywords: plan revision, moved bookings, combine runs, push-back, approve moves, reject moves, phương án xếp lại lịch, phuong an xep lai lich, lịch đặt được dời, lich dat duoc doi, lần chạy máy, lan chay may

## When this applies
A recalculation moves scheduled bookings of my department that have not started: urgent work needs their slots, runs of one method are combined, or another head pushes back the rest of a machine's day.

## What MediLab does by itself
The revision lists every moved booking with its new slot, internal due date and expected return date. A move that would pass its internal due date is held back and keeps its slot. A pinned booking is reported as a conflict and never moved; a running booking never moves. A newer recalculation cancels a revision not yet applied.

## Ways out
1. **Approve the moves.** Who: head of department, for their own department. Consequence: once every move is approved, all move together or none, and each tester is told. Needs first: nothing.
2. **Reject the moves.** Who: head of department. Consequence: the bookings keep their slots and the same revision is not proposed again; urgent work stays at risk. Needs first: nothing.
3. **Free capacity and recalculate.** OverTime or another machine linked to the same method. Who: head of department. Consequence: a new revision replaces this one. Needs first: nothing.

## Not allowed
- A head of department approving another department's moves.
- A tester approving or reading a revision; Sales reads none.

## Who decides
The head of each affected department, the person who may edit its bookings, for their own moves; the Lab Head for any. A push-back is allowed the same way, and refusing it leaves every booking where it is.

Source: docs/specs/scheduling.md §Plan revisions, §Combining runs, §Pushing back the day, §Proposed slot for testers; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule, §Combined runs (US-HD20); docs/functional/laboratory_module/features/lab-head.md §5. Work of every department
