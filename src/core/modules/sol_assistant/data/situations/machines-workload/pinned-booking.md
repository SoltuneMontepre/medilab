# A pinned booking needs to move
Keywords: pinned booking, pin, conflict, booking placed by hand, unpin, return to plan, lịch đặt máy, lich dat may, phương án xếp lại lịch, phuong an xep lai lich

## When this applies
A booking is pinned and stands in the way of other work or must take another slot. A booking is pinned when a head places or moves it by hand, when the Lab Head approves its reschedule request or pulls it earlier, or when its tester puts a proposed booking in a slot by hand as a request.

## What MediLab does by itself
The plan places pinned bookings first, where they stand. Plan revisions never move a pinned booking: where one stands in the way, the revision reports a conflict, the move it would make, which is never applied. A run holding a pinned booking is not combined.

## Ways out
1. **Ask the Lab Head to move it.** Who: the booking's tester. Consequence: an approved move pins it in the new slot. Needs first: a reason; the booking reserved and not started.
2. **Return it to the plan.** Who: head of department. Consequence: the plan places it again. Needs first: nothing.
3. **Cancel the booking.** Who: its tester, or the head for the department. Consequence: its sample test returns to the plan without being cancelled. Needs first: the booking not started.
4. **Pull it earlier.** Drag it onto an earlier free slot on a machine linked to its method. Who: Lab Head. Consequence: it stays pinned there. Needs first: the booking scheduled and not started.

## Not allowed
- A plan revision or push-back moving a pinned booking.
- A head of department or tester dragging a scheduled booking.

## Who decides
The head of the booking's department, or the Lab Head in any department. Only the Lab Head decides reschedule requests and pulls bookings earlier.

Source: docs/specs/scheduling.md §Bookings, §Plan, §Combining runs, §Plan revisions, §Pushing back the day, §Planning board, §Pulling a run earlier; docs/functional/business-flows.md §SF-10-A2; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule
