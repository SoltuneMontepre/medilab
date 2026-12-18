# My booking missed its start
Keywords: missed start, missed booking, late start, did not start, reschedule, lịch đặt máy, lich dat may, lịch cá nhân, lich ca nhan

## When this applies
A scheduled booking's start has passed and its tester has not started it.

## What MediLab does by itself
The booking is missed. It keeps its tester, machine and locations until someone acts, and nothing moves by itself. Every 15 minutes MediLab checks and notifies the tester and the head of the department once for each start. The booking's form and list show it as missed, and the planning board lists it among the tests needing attention and in the Late column of its machine on the timeline.

## Ways out
1. **Reschedule.** The booking takes the earliest slot after now where its tester, machine and locations are free, within 30 days, with the same length. Who: the booking's tester, or the head for the department; the Lab Head also by dragging it from the Late column onto its machine. Consequence: the head's reschedule pins the booking; the tester's does not, and keeps a pin the head gave. Needs first: a free slot within 30 days; otherwise it is refused and the head is asked to act.
2. **Start it late.** Who: the booking's tester. Consequence: the booking starts. Needs first: nothing.
3. **Cancel the booking.** Who: the booking's tester. Consequence: its sample test returns to the plan without being cancelled. Needs first: nothing.

## Not allowed
- Rescheduling a booking that is not missed.

## Who decides
The booking's tester, or the head of its department for the department.

Source: docs/specs/scheduling.md §Missing the start, §Plan revisions, §Planning board; docs/functional/laboratory_module/features/tester.md §1. Planning; docs/business/testing-schedule.md
