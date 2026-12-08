# A room or location I need is unavailable
Keywords: room unavailable, location unavailable, room closed, bookings returned, vị trí, vi tri, thời gian ngưng sử dụng vị trí, thoi gian ngung su dung vi tri, điểm nghẽn lịch, diem nghen lich

## When this applies
A bookable location that a method's steps name has an unavailable interval recorded on it, overlapping scheduled bookings.

## What MediLab does by itself
The scheduled bookings the interval overlaps return to the plan, with those sharing the machine interval of one it overlaps, which use the same room, and the head of each booking's department is notified. A measurement already started stays. MediLab assigns nobody by itself, and no new booking reserves the location in that interval. A test left without a slot by its due date names the bottleneck "room unavailable".

## Ways out
1. **Reassign or claim the work.** Who: head of department, or an authorized tester of the department claiming it. Consequence: the plan reserves the slot it finds by the due date. Needs first: nothing.
2. **Plan OverTime.** Outside-hours time for the tester, when the room is free then. Who: whoever may record OverTime. Consequence: the plan is recalculated and places the test when its machine and rooms have room. Needs first: a reason.
3. **Outsource the test.** Who: head of department. Consequence: needs no customer agreement. Needs first: a subcontracted way with the same method.

## Not allowed
- Approving or moving a booking into an unavailable interval of any required location.
- Moving or cancelling a booking's location reservation on its own.

## Who decides
The head of the booking's department, or the Lab Head in any department.

Source: docs/specs/scheduling.md §Interruptions, §Plan, §Bottlenecks; docs/functional/business-flows.md §SF-10-E4; docs/functional/shared.md §SH-11 Schedules and reminders; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule; docs/functional/laboratory_module/features/lab-head.md §5. Work of every department
