# I need to move my reserved booking
Keywords: move my booking, change booking time, reschedule request, another slot, another machine, Book Machine, yêu cầu dời lịch, yeu cau doi lich, lịch đặt máy, lich dat may, khung giờ, khung gio

## When this applies
A tester needs another slot or machine for their reserved booking that has not started.

## What MediLab does by itself
Nothing: **Book Machine**, the booking's form and the tester's calendar refuse a new start from the tester. The booking keeps its slot.

## Ways out
1. **Ask the Lab Head to move it.** With **Book Machine**, ask for another free slot, or a machine linked to its method. Who: the booking's tester. Consequence: the booking keeps its slot, calendar event and rooms until the Lab Head decides; a new request replaces the waiting one, and the tester may take it back until then. Needs first: a reason, and a slot where the tester, the machine and the rooms are free.
2. **Cancel the booking.** Who: the booking's tester. Consequence: its sample test returns to the plan without being cancelled. Needs first: nothing.

## Not allowed
- A tester moving a reserved booking themselves.
- A head of department approving or refusing the request.
- A request without a reason, to a taken slot or to a machine not linked to the method.

## Who decides
Only the Lab Head, who is notified of the request. Approving moves and pins the booking with its calendar event, rooms and reminder, and recalculates the plan; a slot ending after the internal due date is approved too and flags the test at risk. A slot taken meanwhile is refused, naming what is taken. Refusing needs a reason, which the booking shows until the next request. The tester is told either decision. The request is dropped when the booking leaves its slot first.

Source: docs/specs/scheduling.md §Bookings; docs/functional/laboratory_module/features/tester.md §1. Planning; docs/functional/laboratory_module/features/lab-head.md §10. Reschedule requests (US-LH14); docs/functional/business-flows.md §SF-10-A6
