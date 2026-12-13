# My measurement runs past the end of its booking
Keywords: overrun, past its end, more time, expected end, next booking at risk, lịch đặt máy, lich dat may, lịch máy, lich may

## When this applies
A booking's end has passed while its measurement still runs: its result is not submitted and the measurement is not marked finished.

## What MediLab does by itself
MediLab notifies, once for each end, the testers and heads of the booking and of the next bookings on its machine, which it names at risk. The booking's form says its end has passed. Its test is at risk. Scheduled bookings on the machine never move by themselves.

## Ways out
1. **Finish the measurement.** Submit the result or mark the measurement finished. Who: the booking's tester. Consequence: the machine is free at once, whatever the overrun state. Needs first: nothing.
2. **Report the expected end.** An end, or that it cannot be told, with an optional note. Who: the booking's tester. Consequence: the head is notified and the machine is held until that end, or with no end until the head decides; no booking changes. Needs first: an end later than now.
3. **Accept or set an end.** Who: head of department. Consequence: the machine is held until that end, the plan places work on it from then and is recalculated at once; if the end passes, the booking is overdue and notified again. Needs first: an end later than now.
4. **Mark the end unknown.** Who: head of department. Consequence: the machine is held until the measurement is finished, and orders that need it are not yet assessable. Needs first: nothing.

## Not allowed
- Moving a scheduled booking on the held machine by itself; only proposed bookings and an approved plan revision take the new end into account.

## Who decides
The head of the booking's department, who may edit the booking, accepts, sets or marks the end after the tester reports.

Source: docs/specs/scheduling.md §Releasing the machine; docs/functional/laboratory_module/features/tester.md §1. Planning; docs/functional/laboratory_module/features/head-of-department.md §1. Work and schedule; docs/functional/business-flows.md §SF-10-E3
